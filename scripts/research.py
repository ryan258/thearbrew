"""Private source inbox and measurements. All writes use the existing archive lock."""
import argparse
import calendar
import csv
import io
import json
import sqlite3
import subprocess
import sys
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

import connectors
import history
import reader

CENTRAL = ZoneInfo("America/Chicago")
PATHS = ("/sources", "/market", "/business", "/permits", "/breweries")
COLUMNS = "start,end,sku,unit,sold,on_hand,packaged,packaging_usd,lead_days"
SERIES = ("national", "state", "tax", "counts", "bls")
FLOW_SERIES = {
    "Arkansas Beer Tax", "Arkansas Beer Enforcement Tax", "Arkansas Liquor-Malt Tax",
    "Arkansas Hard Cider Tax", "Arkansas Total Beer Revenue",
    "Arkansas Production", "Arkansas Taxable Removals", "Arkansas Tax Free Removals",
    "US Production", "US Taxable Removals", "US Bottles & Cans Removals",
    "US Kegs Removals", "US Exports (Tax-Free)",
}
KPI_ORDER = (
    "Arkansas Permitted Breweries",
    "Arkansas Total Beer Revenue",
    "Arkansas Beer Tax",
    "Arkansas Production",
    "Arkansas Taxable Removals",
    "Arkansas Food Services & Drinking Places Employment",
    "US Production",
    "US Taxable Removals",
    "US CPI: Beer at Home",
    "US CPI: Alcohol Away from Home",
    "US PPI: Breweries",
    "US PPI: Metal Can Manufacturing",
)


def load(db, name):
    return json.loads(history.setting(db, "research." + name, "{}"))


def save(db, name, obj):
    history.put(db, "research." + name, history.encode(obj))


def hash_id(obj):
    return history.digest(history.encode(obj).encode())


def active(root):
    if (root / history.PAUSE).exists():
        raise ValueError("History paused. Run arb history-on to resume.")


def substance(row):
    """What makes a record a revision. A new report link or week does not."""
    return {k: v for k, v in row.items() if k not in ("url", "period", "observed", "digest")}


def stage(batch, source, rows, stamp):
    records = batch.setdefault("records", {})
    seen = set()
    for row in rows:
        key = hash_id([source, row["key"]])
        if key in seen:
            raise ValueError("Duplicate source key")
        seen.add(key)
        item = records.setdefault(key, {"versions": []})
        versions = item["versions"]
        digest = hash_id(row)
        if not versions or substance(versions[-1]) != substance(row):
            versions.append(dict(row, observed=stamp, digest=digest))
            item["status"] = "pending"
        item["last"] = stamp
    batch.update(success=stamp, count=len(rows), error="")


def sync(root, source, now):
    with reader.locked(root, readonly=True), history.database(root) as db:
        active(root)
        if load(db, source).get("paused"):
            return "paused"
    stamp = now.isoformat()
    error = ""
    try:
        rows = list(connectors.collect(source, now.astimezone(CENTRAL).year))
        if not rows and source not in ("ktlo", "advocate"):
            raise ValueError("Missing data")
        if len({r["key"] for r in rows}) != len(rows):
            raise ValueError("Duplicate keys")
    except FileNotFoundError:
        error = "Missing curl or pdftotext"
    except subprocess.SubprocessError:
        error = "Download or document conversion failed"
    except Exception:
        error = "Unexpected report format or missing data"
    with reader.locked(root), history.database(root, write=True) as db:
        active(root)
        batch = load(db, source)
        if batch.get("paused") or batch.get("attempt", "") > stamp:
            return "skipped"
        batch.update(attempt=stamp, error=error)
        if not error:
            stage(batch, source, rows, stamp)
        save(db, source, batch)
        return "failed · " + error if error else f"{len(rows)} matched"


def promote(db, source, key, row, now):
    publisher = connectors.SOURCES[source][0] if source != "manual" else row["category"]
    rule = publisher in list(connectors.MANUAL)[:5]
    if not db.execute("SELECT 1 FROM events WHERE id=?", (key,)).fetchone():
        fields = history.initial("")
        fields.update({k: row[k] for k in ("document", "organization", "city", "county", "site", "jurisdiction") if k in row})
        if rule:
            fields.update(kind="Rule", procedure=row["detail"][:120], official=row["url"])
        db.execute("INSERT INTO events(id,title,fields) VALUES(?,?,?)",
                   (key, row["title"], history.encode(history.identities(db, fields))))
        history.log_change(db, key, now, "New report")
    info = dict(headline=row["title"], source=publisher, excerpt=(row["period"] + " " + row["detail"]).strip(),
                published="", status="Source record", section="rules" if rule else "board", url=row["url"],
                digest=row["digest"], captured=row["observed"])
    history.observe(db, key, key, row["url"], publisher, info, now)
    return "/event?id=" + key


def capture(form):
    category = form["category"]
    if category not in connectors.MANUAL:
        raise ValueError("Choose a source type.")
    title, detail, place, ref = (form.get(k, "").strip() for k in ("title", "detail", "jurisdiction", "document"))
    if not title or not detail or max(map(len, (title, place, ref))) > 160 or len(detail) > 600:
        raise ValueError("Enter a title and a short status or observation.")
    if category in list(connectors.MANUAL)[:5] and not (place and ref):
        raise ValueError("Include the jurisdiction and record number or agenda item.")
    url = connectors.checked(form["url"])
    day = date.fromisoformat(form["day"]).isoformat()
    return connectors.lead(hash_id(form), title, detail, url, day, category=category,
                           jurisdiction=place, document=ref)


def act(root, form, now):
    active(root)
    action = form["action"]
    with history.database(root, write=True) as db:
        if action == "capture":
            row = capture(form)
            batch = load(db, "manual")
            stage(batch, "manual", [row], now.isoformat())
            save(db, "manual", batch)
            return "/sources?source=manual"
        source = form["source"]
        if source not in connectors.SOURCES and source != "manual":
            raise ValueError("Unknown source.")
        batch = load(db, source)
        destination = "/sources?" + urlencode(dict(
            source=form.get("filter", ""), status=form.get("status", "pending"),
            q=form.get("q", ""), page=form.get("page", "1")))
        if action in ("pause", "resume") and source != "manual":
            batch["paused"] = action == "pause"
            destination = "/sources#health"
        elif source not in SERIES and action in ("promote", "dismiss", "restore"):
            key = form["key"]
            item = batch["records"][key]
            row = item["versions"][-1]
            if form["digest"] != row["digest"] or form.get("expected", item["status"]) != item["status"]:
                raise ValueError("Evidence changed. Reload the inbox.")
            if action == "promote":
                destination = promote(db, source, key, row, now)
                item["status"] = "accepted"
            else:
                item["status"] = "dismissed" if action == "dismiss" else "pending"
        else:
            raise ValueError("Unknown action.")
        save(db, source, batch)
        return destination


def _fmt(val, unit=""):
    if val is None:
        return "Unavailable"
    n = Decimal(str(val))
    if unit == "USD":
        return f"${n:,.0f}"
    if unit in ("barrels", "breweries"):
        return f"{n:,.0f}" if n == int(n) else f"{n:,.2f}"
    return f"{n:,.1f}" if abs(n) < 10000 else f"{n:,.0f}"


def _pct(delta, prior):
    if delta is None or prior is None:
        return None
    base = Decimal(str(prior))
    if base == 0:
        return None
    p = (Decimal(str(delta)) / abs(base)) * Decimal(100)
    return f"{p:+.1f}%"


def _prev_periods(period, count):
    if "-Q" in period:
        y, q = int(period[:4]), int(period[-1])
        out = []
        for _ in range(count):
            out.append(f"{y}-Q{q}")
            q -= 1
            if q == 0:
                y, q = y - 1, 4
        return out
    if "-" in period:
        y, m = int(period[:4]), int(period[-2:])
        out = []
        for _ in range(count):
            out.append(f"{y}-{m:02}")
            m -= 1
            if m == 0:
                y, m = y - 1, 12
        return out
    return []


def compare(items, today):
    lookup = {(r["title"], r["period"], r["unit"]): r["value"] for r in items}
    for r in items:
        period = r["period"]
        year = int(period[:4])
        if "-Q" in period:
            month = int(period[-1]) * 3
        elif "-" in period:
            month = int(period[-2:])
        else:
            month = 12
        end = date(year, month, calendar.monthrange(year, month)[1])
        prior = lookup.get((r["title"], str(year - 1) + period[4:], r["unit"]))
        delta = None
        if prior is not None and r["value"] is not None and end <= today:
            delta = Decimal(r["value"]) - Decimal(prior)
        r.update(end=end, lag=(today - end).days, prior=prior, delta=delta, pct=_pct(delta, prior))
    return sorted(items, key=lambda r: (r["end"], r["title"]), reverse=True)


def kpis(metrics, today):
    by_title = {}
    by_tp = {}
    for r in metrics:
        by_title.setdefault(r["title"], []).append(r)
        if r["value"] is not None:
            by_tp[(r["title"], r["period"])] = Decimal(r["value"])
    cards = []
    for title in KPI_ORDER:
        rows = [r for r in by_title.get(title, []) if r["value"] is not None and r["end"] <= today]
        if not rows:
            continue
        latest = rows[0]
        ttm_note = ""
        if title in FLOW_SERIES and "-" in latest["period"]:
            win = 4 if "-Q" in latest["period"] else 12
            cur_ps = _prev_periods(latest["period"], win)
            if all((title, p) in by_tp for p in cur_ps):
                cur_sum = sum(by_tp[(title, p)] for p in cur_ps)
                prior_ps = [f"{int(p[:4]) - 1}{p[4:]}" for p in cur_ps]
                ttm_pct = None
                if all((title, p) in by_tp for p in prior_ps):
                    prior_sum = sum(by_tp[(title, p)] for p in prior_ps)
                    ttm_pct = _pct(cur_sum - prior_sum, prior_sum)
                label = "4Q" if win == 4 else "TTM"
                ttm_note = f"{label} {_fmt(cur_sum, latest['unit'])}" + (f" ({ttm_pct} YoY)" if ttm_pct else "")
        cards.append(dict(
            title=title, period=latest["period"], value=_fmt(latest["value"], latest["unit"]),
            unit=latest["unit"], pct=latest["pct"], delta=latest["delta"],
            ttm=ttm_note, lag=latest["lag"], url=latest["url"], formula="",
        ))
    # Derived ratios with documented formulas (strictly exact period matches)
    kegs = [r for r in by_title.get("US Kegs Removals", []) if r["value"] is not None and r["end"] <= today]
    for r in kegs:
        pkg = by_tp.get(("US Bottles & Cans Removals", r["period"]))
        keg = Decimal(r["value"])
        if pkg is not None and (pkg + keg) > 0:
            share = keg * Decimal(100) / (pkg + keg)
            prior_p = f"{int(r['period'][:4]) - 1}{r['period'][4:]}"
            p_keg = by_tp.get(("US Kegs Removals", prior_p))
            p_pkg = by_tp.get(("US Bottles & Cans Removals", prior_p))
            pp = None
            if p_keg is not None and p_pkg is not None and (p_keg + p_pkg) > 0:
                pp = f"{share - (p_keg * Decimal(100) / (p_keg + p_pkg)):+.2f} pp"
            cards.append(dict(
                title="US Draft Share", period=r["period"], value=f"{share:.1f}%", unit="share",
                pct=pp, delta=None, ttm="", lag=r["lag"], url=r["url"],
                formula="US kegs ÷ (bottles & cans + kegs)",
            ))
            break
    ar_prod = [r for r in by_title.get("Arkansas Production", []) if r["value"] is not None and r["end"] <= today]
    for r in ar_prod:
        y, q = int(r["period"][:4]), int(r["period"][-1])
        months = [f"{y}-{m:02}" for m in range((q - 1) * 3 + 1, q * 3 + 1)]
        if all(("US Production", m) in by_tp for m in months):
            us_q = sum(by_tp[("US Production", m)] for m in months)
            if us_q > 0:
                share = Decimal(r["value"]) * Decimal(100) / us_q
                p_months = [f"{y - 1}-{m:02}" for m in range((q - 1) * 3 + 1, q * 3 + 1)]
                p_ar = by_tp.get(("Arkansas Production", f"{y - 1}-Q{q}"))
                pp = None
                if p_ar is not None and all(("US Production", m) in by_tp for m in p_months):
                    p_us = sum(by_tp[("US Production", m)] for m in p_months)
                    if p_us > 0:
                        pp = f"{share - (p_ar * Decimal(100) / p_us):+.3f} pp"
                cards.append(dict(
                    title="Arkansas Share of US Production", period=r["period"], value=f"{share:.3f}%", unit="share",
                    pct=pp, delta=None, ttm="", lag=r["lag"], url=r["url"],
                    formula="AR quarterly production ÷ matching 3-month US production",
                ))
                break
    for title, stock_k, rem_k, unit, formula in (
        ("Arkansas Inventory Cover", "Arkansas Stocks On Hand", "Arkansas Taxable Removals", "quarters", "AR stocks ÷ AR taxable removals"),
        ("US Inventory Cover", "US Stocks On Hand", "US Taxable Removals", "months", "US stocks ÷ US taxable removals"),
    ):
        for r in [x for x in by_title.get(stock_k, []) if x["value"] is not None and x["end"] <= today]:
            rem = by_tp.get((rem_k, r["period"]))
            if rem is not None and rem > 0:
                cover = Decimal(r["value"]) / rem
                cards.append(dict(
                    title=title, period=r["period"], value=f"{cover:.2f}", unit=unit,
                    pct=None, delta=None, ttm="", lag=r["lag"], url=r["url"], formula=formula,
                ))
                break
    return cards


def view(root, path, params, now):
    active(root)
    today = now.astimezone(CENTRAL).date()
    selected = {"/permits": "applications", "/breweries": "breweries"}.get(path, params.get("source", ""))
    q, status = params.get("q", "").strip()[:120], params.get("status", "pending")
    sources, leads, metrics = {}, [], []
    with history.database(root) as db:
        if path == "/business":
            return dict(path=path, business=load(db, "private").get("current", []), columns=COLUMNS)
        for name in [*connectors.SOURCES, "manual"]:
            batch = load(db, name)
            records = batch.pop("records", {})
            sources[name] = batch | dict(total=len(records))
            for key, item in records.items():
                row = item["versions"][-1] | dict(key=key, source=name, earlier=item["versions"][:-1],
                                                status=item["status"], last=item["last"])
                if name in SERIES:
                    metrics.append(row)
                elif (not selected or selected == name) and status in ("all", item["status"]):
                    if q.casefold() in " ".join(str(v) for v in row.values() if isinstance(v, str)).casefold():
                        leads.append(row)
    leads.sort(key=lambda r: r["observed"], reverse=True)
    total = len(leads)
    pages = max(1, (total + 29) // 30)
    page = min(pages, max(1, int(params.get("page", "1"))))
    leads = leads[(page-1)*30:page*30]
    filters = urlencode(dict(source=selected, q=q, status=status))
    compared = compare(metrics, today)
    return dict(path=path, today=today, catalog=connectors.SOURCES, manual=connectors.MANUAL,
                total=total, filters=filters, page=page, pages=pages,
                sources=sources, leads=leads, metrics=compared, kpis=kpis(compared, today),
                selected=selected, q=q, status=status, series=SERIES)


def operating(text):
    reader_csv = csv.DictReader(io.StringIO(text), strict=True)
    if reader_csv.fieldnames != COLUMNS.split(","):
        raise ValueError("Check the CSV header.")
    result, ranges = [], {}
    for i, row in enumerate(reader_csv, 2):
        try:
            if None in row or None in row.values():
                raise ValueError
            start, end = (date.fromisoformat(row[k]) for k in ("start", "end"))
            sku, unit = row["sku"].strip(), row["unit"].strip().lower()
            if not sku or len(sku) > 100 or unit not in ("cases", "cans", "kegs", "bbl") or end < start:
                raise ValueError
            periods = ranges.setdefault((sku.casefold(), unit), [])
            if any(start <= b and end >= a for a, b in periods):
                raise ValueError
            periods.append((start, end))
            numbers = [Decimal(row[k]) if row[k] else None for k in COLUMNS.split(",")[4:]]
            if any(n is not None and (not n.is_finite() or n < 0 or n > 10**12 or n.as_tuple().exponent < -6)
                   for n in numbers):
                raise ValueError
            sold, stock, packed, cost, lead = numbers
            if sold is None or stock is None or (cost is not None and not packed):
                raise ValueError
            days = (end-start).days + 1
            supply = stock*days/sold if sold else None
            sell = sold*100/(stock+sold) if stock+sold else None
            per = cost/packed if cost is not None else None
            def show(n):
                return f"{n:.2f}" if n is not None else "—"
            result.append(row | dict(sku=sku, unit=unit, supply=show(supply), sell=show(sell), cost=show(per),
                                     short=supply is not None and lead is not None and supply < lead))
        except (InvalidOperation, ValueError, OverflowError):
            raise ValueError(f"Check row {i} for invalid values or overlapping periods.") from None
    if not result or len(result) > 1000:
        raise ValueError("Supply 1–1000 records.")
    return result


def business(root, filename, apply):
    active(root)
    if filename == "undo":
        with reader.locked(root), history.database(root, write=True) as db:
            active(root)
            data = load(db, "private")
            if "previous" not in data:
                raise ValueError("No import to undo.")
            save(db, "private", dict(current=data["previous"]))
        return
    raw = Path(filename).read_bytes()
    if len(raw) > 1000000:
        raise ValueError("File exceeds 1 MB.")
    rows = operating(raw.decode("utf-8-sig"))
    totals = {}
    for row in rows:
        k = (row["start"], row["end"], row["unit"])
        totals[k] = totals.get(k, Decimal(0)) + Decimal(row["sold"])
    with reader.locked(root), history.database(root, write=True) as db:
        active(root)
        data = load(db, "private")
        if apply:
            if data.get("preview") != history.digest(raw):
                raise ValueError("Preview this exact file first.")
            save(db, "private", dict(current=rows, previous=data.get("current", [])))
            print("Imported. Open arb business. Undo with arb import undo.")
        else:
            data["preview"] = history.digest(raw)
            save(db, "private", data)
            print(f"Preview · {len(rows)} rows would replace {len(data.get('current', []))}. Sales totals")
            for key, total in sorted(totals.items()):
                print(*key, total)
            print("Repeat with --apply to replace.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["sync", "import"])
    parser.add_argument("target", nargs="?")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    if args.command == "import":
        if not args.target:
            parser.error("Supply a CSV path or undo.")
        business(root, args.target, args.apply)
        return 0
    if args.target and args.target not in connectors.SOURCES:
        parser.error("Choose " + ", ".join(connectors.SOURCES))
    failed = False
    for source in [args.target] if args.target else connectors.SOURCES:
        message = sync(root, source, datetime.now(UTC))
        print(source, message)
        failed |= message.startswith("failed")
    return int(failed)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, sqlite3.Error, csv.Error) as exc:
        sys.exit(str(exc) if type(exc) is ValueError else "Check the file, archive and permissions.")
