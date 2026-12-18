"""arb brews: what changed in the state's brewery permits (spec.md section 15)."""

import csv
import os
import re
import subprocess
import sys
import zipfile
from datetime import datetime
from pathlib import Path

import brewdb
import connectors

FIELDS = ["name", "company", "permit_types", "address", "city", "zip", "county", "permit_number"]


def extract(data):
    header, *rows = connectors._xlsx_rows(data)
    col = {label.strip(): letter for letter, label in header.items()}
    need = ["Permit Number", "Company", "Alias", "Permit Type", "Business Physical Address", "City", "Zip", "County"]
    if not set(need) <= col.keys():
        raise ValueError("Unrecognized permit list columns")
    out = []
    for row in rows:
        get = lambda label: (row.get(col[label]) or "").strip()
        kinds = [k.strip().removesuffix("-Active").replace("â€“", "-")
                 for k in re.split(r"\(\d+-\d+\)", get("Permit Type"))
                 if "BREW" in k.upper() and k.strip().endswith("-Active")]
        if kinds:
            out.append(dict(zip(FIELDS, [get("Alias") or get("Company"), get("Company"), "; ".join(kinds),
                                         get("Business Physical Address"), get("City"), get("Zip"),
                                         get("County"), get("Permit Number")])))
    if not out:
        raise ValueError("No active brewery permits found in the list")
    return sorted(out, key=lambda r: (r["city"].lower(), r["name"]))


def read(path):
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def month(path):
    return f"{datetime.strptime(path.stem[-7:], '%Y-%m'):%B %Y}"


def report(files):
    new = read(files[-1])
    if len(files) == 1:
        return f"First list saved: {month(files[-1])}, {len(new)} brewery permits. Changes will show from the next month."
    before = {r["permit_number"]: r for r in read(files[-2])}
    after = {r["permit_number"]: r for r in new}
    added = [after[k] for k in after.keys() - before.keys()]
    gone = [before[k] for k in before.keys() - after.keys()]
    changed = []
    for k in after.keys() & before.keys():
        diffs = [f"{before[k][f]} -> {after[k][f]}" for f in ("name", "address", "city", "permit_types")
                 if before[k][f] != after[k][f]]
        if diffs:
            changed.append(f"  ~ {after[k]['name']} ({after[k]['city']}): {'; '.join(diffs)}")
    lines = [f"{month(files[-2])} to {month(files[-1])}: {len(added)} new, {len(gone)} gone, {len(changed)} changed. {len(new)} permits now."]
    lines += sorted(f"  + {r['name']} ({r['city']}) · {r['permit_types'].lower()}" for r in added)
    lines += sorted(f"  - {r['name']} ({r['city']})" for r in gone)
    lines += sorted(changed)
    if added or gone:
        lines.append("A permit appearing or disappearing doesn't confirm an opening or closure.")
    return "\n".join(lines)


def run(root):
    saved = lambda: sorted((root / "data").glob("ar-breweries-????-??.csv"))
    found = {m[1]: u for u in connectors.links(connectors.ABC, r"/FullPermit\d{6}\.xlsx$")
             if (m := re.search(r"FullPermit(\d{4}(?:0[1-9]|1[0-2]))\.xlsx$", u, re.I))}
    if not found:
        raise ValueError("No monthly permit list found on the ABC page")
    latest = max(found)
    files = saved()
    if files and files[-1].stem[-7:].replace("-", "") >= latest:
        return f"No newer list from ABC yet (latest is {month(files[-1])}).\n" + report(files)
    rows = extract(connectors.fetch(found[latest]))
    if files and len(rows) * 2 < len(read(files[-1])):
        raise ValueError(f"The new list has only {len(rows)} brewery permits. Not saved; check it by hand.")
    path = root / "data" / f"ar-breweries-{latest[:4]}-{latest[4:]}.csv"
    partial = path.with_suffix(".tmp")
    with partial.open("w", newline="") as f:
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        w.writerows(rows)
    os.replace(partial, path)
    return report(saved())


def main(root, args):
    quiet = args[:1] == ["--quiet"]  # the scheduled refresh: speak only when there is news
    args = args[1:] if quiet else args
    if args and (args[0] != "link" or len(args) != 3):
        sys.exit("usage: arb brews | arb brews link <name> <url>")
    try:
        if args:
            print(brewdb.link(root, args[1], args[2]))
        else:
            lists = lambda: sorted((root / "data").glob("ar-breweries-????-??.csv"))
            before = lists()
            try:
                text = run(root)
                if not (quiet and text.startswith("No newer list")):
                    print(text)
            finally:
                # ponytail: resync only on a new list, so the scheduled check doesn't rewrite the tracked database
                if lists() != before or not (root / "data" / "breweries.sqlite3").exists():
                    brewdb.sync(root)
    except (subprocess.SubprocessError, zipfile.BadZipFile):
        sys.exit("Couldn't get the list from dfa.arkansas.gov. Nothing changed; try again later.")
    except ValueError as exc:
        sys.exit(f"{exc}\nNothing changed.")


if __name__ == "__main__":
    main(Path(__file__).resolve().parents[1], sys.argv[1:])
