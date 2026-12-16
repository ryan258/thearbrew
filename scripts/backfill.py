"""Explicit, bounded Arkansas ABC archive intake."""
import argparse
import re
import sqlite3
import sys
from datetime import UTC, datetime
from pathlib import Path

import connectors
import history
import reader
import research

PATTERNS = {
    "applications": r"/\d{8}_?ABC(?:_WeeklyReports)?\.pdf$",
    "changes": r"PermitChangeList.*\.pdf$",
}


def parse(source, url):
    text = connectors.pdf(url)
    if source == "applications":
        rows = list(connectors.applications(text, url))
        expected = re.findall(r"\((\d{4,})\)", text)
        if sorted(expected) != sorted(r["document"] for r in rows):
            raise ValueError("Application count mismatch")
        if any(not r["organization"] or not r["county"] for r in rows):
            raise ValueError("Incomplete business columns")
        complete = {}
        for row in rows:
            prior = complete.get(row["key"])
            if prior and not (row["organization"] == prior["organization"]
                              and row["county"] == prior["county"]
                              and prior["detail"].endswith(" · ")
                              and row["detail"].startswith(prior["detail"])
                              and row["detail"] != prior["detail"]
                              and row["url"] != prior["url"]):
                raise ValueError("Conflicting applications")
            complete[row["key"]] = row
        rows = list(complete.values())
    else:
        rows = list(connectors.changes(text, url))
        expected = re.findall(r"(?m)^\s*(\d{4,}-\d+)\b", text)
        if sorted(expected) != sorted(r["document"] for r in rows):
            raise ValueError("Permit count mismatch")
    if not rows or len({r["key"] for r in rows}) != len(rows):
        raise ValueError("Empty or duplicate records")
    return rows


def record(root, source, url, rows, error, stamp):
    with reader.locked(root), history.database(root, write=True) as db:
        research.active(root)
        batch = research.load(db, source)
        log = research.load(db, "backfill")
        if batch.get("paused") or log.get(url, {}).get("success"):
            return "skipped"
        # The historical snapshot can fill gaps but never supersede existing observations.
        fresh = [r for r in rows if research.hash_id([source, r["key"]]) not in batch.get("records", {})]
        if fresh:
            staging = {}
            research.stage(staging, source, fresh, stamp)
            batch.setdefault("records", {}).update(staging["records"])
            research.save(db, source, batch)
        log[url] = dict(source=source, attempt=stamp, success=not error, error=error,
                        matched=len(rows), added=len(fresh), attempts=log.get(url, {}).get("attempts", 0)+1)
        research.save(db, "backfill", log)
    return error or f"{len(fresh)} added of {len(rows)}"


def run(root, source, limit=1, preview=False, retry=False):
    with reader.locked(root, readonly=True), history.database(root) as db:
        research.active(root)
        if research.load(db, source).get("paused"):
            print(source, "paused")
            return False
        log = research.load(db, "backfill")
    try:
        urls = connectors.links(connectors.ABC, PATTERNS[source])[1:]
    except Exception:
        print(source, "archive index unavailable")
        if not preview:
            record(root, source, "index-" + source, [], "Index unavailable", datetime.now(UTC).isoformat())
        return True
    if not preview and "index-" + source in log:
        with reader.locked(root), history.database(root, write=True) as db:
            research.active(root)
            current = research.load(db, "backfill")
            current.pop("index-" + source, None)
            research.save(db, "backfill", current)
    pending = [url for url in urls if url not in log or (retry and not log[url]["success"])]
    print(source, len(pending), "eligible older reports")
    failed = False
    for url in pending[:limit]:
        if preview:
            print(url)
            continue
        with reader.locked(root, readonly=True), history.database(root) as db:
            research.active(root)
            if research.load(db, source).get("paused"):
                break
        try:
            rows = parse(source, url)
            error = ""
        except Exception as exc:
            rows = []
            error = "Report format or count mismatch" if isinstance(exc, (ValueError, AttributeError)) else "Download or conversion failed"
            failed = True
        print(url, record(root, source, url, rows, error, datetime.now(UTC).isoformat()), flush=True)
    return failed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", nargs="?", choices=[*PATTERNS, "both"], default="both")
    parser.add_argument("--limit", type=int, choices=range(1, 9), default=1, help="per source")
    parser.add_argument("--preview", action="store_true")
    parser.add_argument("--retry", action="store_true", help="include earlier failures")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    try:
        failed = False
        for source in PATTERNS if args.source == "both" else [args.source]:
            failed |= run(root, source, args.limit, args.preview, args.retry)
        sys.exit(int(failed))
    except (OSError, sqlite3.Error, ValueError):
        sys.exit("Check history pause, archive integrity and permissions with arb doctor.")
