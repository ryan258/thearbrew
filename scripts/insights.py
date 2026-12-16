"""Read-only research summaries and explicit pairwise identity review."""
import re
from collections import Counter, defaultdict
from datetime import date, datetime
from decimal import Decimal
from itertools import combinations

import connectors
import history
import research

PATHS = ("/dashboard", "/coverage", "/trends", "/matches", "/alerts")
# Maximum days since successful check and period end, respectively.
LIMITS = {"ktlo": (3, None), "advocate": (3, None), "applications": (7, 14),
          "changes": (31, 62), "breweries": (90, None), "tax": (31, 62),
          "state": (90, 185), "national": (31, 120), "counts": (180, 550), "bls": (31, 90)}


def health(name, batch, latest, today):
    check, period = LIMITS.get(name, (31, None))
    success = batch.get("success")
    flags = []
    if batch.get("paused"):
        flags.append("Paused")
    if batch.get("error"):
        flags.append(batch["error"])
    if not success:
        flags.append("Never checked successfully")
    elif (today - datetime.fromisoformat(success).astimezone(research.CENTRAL).date()).days > check:
        flags.append("Check overdue")
    if period and latest and (today-latest).days > period:
        flags.append("Old reporting period")
    return dict(name=name, label=connectors.SOURCES[name][0], success=success, latest=latest,
                flags=flags, check=check, period=period)


def trends(rows):
    groups = defaultdict(dict)
    for r in rows:
        period = r["period"]
        step = 4 if "-Q" in period else 12 if "-" in period else 1
        groups[(r["title"], r["unit"], step)][period] = r
    for (title, unit, step), values in sorted(groups.items()):
        def ordinal(period):
            if step == 1:
                return int(period)
            return int(period[:4])*step + int(period[5:].lstrip("Q"))-1
        points = []
        peak = max([abs(Decimal(r["value"])) for r in values.values() if r["value"] is not None] or [0])
        for i in range(ordinal(min(values)), ordinal(max(values))+1):
            year, offset = divmod(i, step)
            key = f"{year}-Q{offset+1}" if step == 4 else f"{year}-{offset+1:02}" if step == 12 else str(year)
            row = values.get(key, {})
            value = row.get("value")
            width = 100*abs(Decimal(value))/peak if peak and value is not None else 0
            points.append(dict(period=key, value=value, width=round(width, 2), url=row.get("url")))
        yield dict(title=title, unit=unit, points=points, latest=points[-1])


def names(db):
    for source in ("breweries", "applications"):
        for key, item in research.load(db, source).get("records", {}).items():
            row = item["versions"][-1]
            if row.get("organization") and item["status"] != "dismissed":
                yield dict(key=key, name=row["organization"], city=row.get("city", ""), site=row.get("site", ""),
                           source=source, url=row["url"], version=row["digest"])
    for event in history.roots(db):
        if event["organization"]:
            yield dict(key=event["id"], name=event["organization"], city=event["city"], site=event["site"],
                       source="history", url="/event?id="+event["id"], version=event["fields"])


def candidates(db):
    # Promoted leads and their event share an ID. Prefer the event's current identity.
    grouped = defaultdict(list)
    for item in {r["key"]: r for r in names(db)}.values():
        words = re.findall(r"[a-z0-9]+", item["name"].casefold())
        token = " ".join(w for w in words if w not in {"llc", "inc", "company", "co", "brewery", "brewing"})
        if token:
            grouped[token].append(item)
    decisions = research.load(db, "matches")
    for token, group in grouped.items():
        for a, b in combinations(sorted(group, key=lambda r: r["key"]), 2):
            key = research.hash_id([a["key"], b["key"]])
            digest = research.hash_id([a, b])
            audit = decisions.get(key, [])
            current = audit[-1] if audit else {}
            status = current.get("action", "pending") if current.get("digest") == digest else "pending"
            yield dict(key=key, a=a, b=b, token=token, digest=digest, status=status, audit=audit,
                       version=research.hash_id([digest, len(audit)]))


def act(root, form, now):
    research.active(root)
    with history.database(root, write=True) as db:
        pair = next((p for p in candidates(db) if p["key"] == form["key"]), None)
        if not pair or pair["version"] != form["version"]:
            raise ValueError("This comparison changed. Reload matches.")
        action = form["action"]
        if action not in ("same", "different", "pending"):
            raise ValueError("Choose a listed decision.")
        log = research.load(db, "matches")
        log.setdefault(pair["key"], []).append(dict(action=action, at=now.isoformat(), digest=pair["digest"],
                                                    names=[pair["a"]["name"], pair["b"]["name"]]))
        research.save(db, "matches", log)
    return "/matches"


def view(root, path, params, now):
    research.active(root)
    today = now.astimezone(research.CENTRAL).date()
    county, month = params.get("county", ""), params.get("month", "")
    counts, months, workload = defaultdict(Counter), set(), Counter()
    records, sources, series = [], [], []
    with history.database(root) as db:
        archive = research.load(db, "backfill")
        pairs = list(candidates(db))
        for name in [*connectors.SOURCES, "manual"]:
            batch = research.load(db, name)
            latest = None
            for key, item in batch.get("records", {}).items():
                row = item["versions"][-1]
                if name in research.SERIES:
                    point = research.compare([row], today)[0]
                    series.append(point)
                    end = point["end"]
                else:
                    workload[item["status"]] += 1
                    if name not in ("applications", "changes"):
                        continue
                    end = date.fromisoformat(row["period"])
                    place = row.get("county", "").strip() or "Unknown"
                    months.add(row["period"][:7])
                    if not month or row["period"][:7] == month:
                        counts[place][name] += 1
                        if place == county:
                            records.append(row | dict(status=item["status"], source=name, id=key))
                latest = max(latest or end, end)
            if name != "manual":
                sources.append(health(name, batch, latest, today))
    pending = [p for p in pairs if p["status"] == "pending"]
    resolved = [p for p in pairs if p["status"] != "pending"]
    return dict(path=path, today=today, month=month, county=county, counts=sorted(counts.items()),
                months=sorted(months, reverse=True), records=sorted(records, key=lambda r:r["period"], reverse=True),
                workload=workload, sources=sources, alerts=[s for s in sources if s["flags"]],
                archive=sorted(archive.items(), key=lambda x:x[1]["attempt"], reverse=True),
                failures=sum(not a["success"] for a in archive.values()), charts=list(trends(series)),
                pending=pending, resolved=resolved)
