"""ABC brewery filings as wire entries (spec.md section 2.3). No model, no reader state."""

import logging
import string
from datetime import UTC, datetime
from pathlib import Path

import brews
import connectors

WEEKLY = r"/\d{8}_?ABC(?:_WeeklyReports)?\.pdf$"
log = logging.getLogger("filings")


def noon(day):
    # ponytail: 18:00 UTC is noon Central, so the shown date is the list's date
    return datetime.strptime(day, "%Y-%m-%d").replace(hour=18, tzinfo=UTC)


def title(name):
    return string.capwords(name)  # ABC lists are often all caps; the headline gate rejects shouting


def weekly(rows):
    for r in rows:
        _county, code, category = r["detail"].split(" · ", 2)
        kinds = [k.strip().lower() for k in category.split(",") if "BREW" in k.upper()]
        if not kinds or not r["organization"]:
            continue
        name, kind = title(r["organization"]), kinds[0]
        where = title(r["city"]) if r["city"] else f"{title(r['county'])} County"
        if code == "NEW":
            headline, impact = f"{name} applies for a new {kind} permit in {where}", 3
        elif code == "TOL":
            headline, impact = f"{name} applies to move its {kind} permit to {where}", 3
        else:
            headline, impact = f"{name} files a {kind} permit application ({code}) in {where}", 1
        # One application number is one story, whichever weekly list repeats it.
        yield dict(title=headline, link=f"{connectors.ABC}?application={r['document']}", document=r["url"],
                   impact=impact, when=noon(r["period"]),
                   summary=f"Arkansas ABC weekly applications, week ending {r['period']}: {r['detail']}. "
                           "An application is not an opening.")


def monthly(root):
    files = sorted((Path(root) / "data").glob("ar-breweries-????-??.csv"))[-2:]
    if len(files) < 2:
        return []
    before, after = ({r["permit_number"]: r for r in brews.read(f)} for f in files)
    month = files[-1].stem[-7:]
    # ponytail: dated by when arb brews saved the list (file time); ABC posts it weeks after the month
    saved = datetime.fromtimestamp(files[-1].stat().st_mtime, UTC)
    out = []
    for numbers, side, verb in ((after.keys() - before.keys(), after, "appears on"),
                                (before.keys() - after.keys(), before, "no longer on")):
        for n in sorted(numbers):
            r = side[n]
            out.append(dict(title=f"{title(r['name'])} brewery permit {verb} the state list ({title(r['city'])})",
                            link=f"{connectors.ABC}?permit={n}&list={month}", impact=3, when=saved,
                            summary=f"Arkansas ABC monthly permit list, {brews.month(files[-1])}: permit {n}, "
                                    f"{r['permit_types'].lower()}, {title(r['city'])}, {title(r['county'])} County. "
                                    "A permit list change does not confirm an opening or closure."))
    return out


def fetch(root):
    entries, failed = {}, []
    reports = connectors.links(connectors.ABC, WEEKLY)[:6]  # ~45 days of lists, newest first
    for report in reversed(reports):  # oldest first, so a repeated application keeps its first listing
        try:
            for e in weekly(connectors.applications(connectors.pdf(report), report)):
                entries.setdefault(e["link"], e)
        except Exception as exc:  # one unreadable list must not hide the others
            log.warning("ABC list skipped: %s: %s", report, type(exc).__name__)
            failed.append(report)
    if reports and len(failed) == len(reports):
        raise ValueError("no ABC weekly list could be read")
    return list(entries.values()) + monthly(root)
