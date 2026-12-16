"""Offline operator commands. Restore only data, always regenerate presentation."""
import argparse
import json
import os
import re
import shutil
import subprocess
import tempfile
from datetime import UTC, datetime
from pathlib import Path

import yaml

import brewdb
import health
import history
import sqlite3
import ingest
import reader
import storage
from models import FrontpagePayload, TopLead


def validate(files):
    page = FrontpagePayload.model_validate_json(files["data/frontpage.json"] or b"")
    seen = json.loads(files["data/seen.json"] or b"{}")
    if not isinstance(seen, dict) or not all(datetime.fromisoformat(v).tzinfo for v in seen.values()):
        raise ValueError("Invalid seen dates")
    prefs = yaml.safe_load(files["config/me.yaml"] or b"{}")
    if not isinstance(prefs, dict) or not isinstance(prefs.get("sources", {}), dict):
        raise ValueError("Invalid preferences")
    votes = json.loads(files["data/feedback.json"] or b"[]")
    if not isinstance(votes, list) or not all(
        isinstance(v, dict) and v.get("vote") in ("less", "more")
        and all(isinstance(v.get(k), str) for k in reader.FIELDS) for v in votes
    ):
        raise ValueError("Invalid votes")
    hidden = json.loads(files["data/hidden.json"] or b"{}")
    if not isinstance(hidden, dict) or not all(
        TopLead.model_validate(e["story"]).id == i and e["reason"] in ("less", "source_off")
        for i, e in hidden.items()
    ):
        raise ValueError("Invalid hidden stories")
    return page


KEEP_AUTO = 30


def auto_backup(root, now=None, dest=None):
    """One snapshot per local day, plus a copy in dest when given (spec.md section 8)."""
    now = now or datetime.now(UTC)
    folder = root / "data/backups"

    def autos(where):
        return sorted(where.glob("*-auto.json"))

    def day(path):
        taken = datetime.strptime(path.name, "%Y%m%dT%H%M%S%fZ-auto.json").replace(tzinfo=UTC)
        return taken.astimezone().date()

    with reader.locked(root, readonly=True):
        if not any(day(p) == now.astimezone().date() for p in autos(folder)):
            with history.database(root):  # a damaged archive must not rotate out good snapshots
                pass
            storage.backup(root, "-auto", now)
    places = [folder]
    if dest:
        away = Path(dest).expanduser()
        if not away.is_dir():
            raise FileNotFoundError(f"Backup folder {away} is not there. Is the drive connected?")
        newest = autos(folder)[-1]
        if not (away / newest.name).exists():
            storage.atomic(away / newest.name, newest.read_bytes())
        places.append(away)
    for where in places:
        for old in autos(where)[:-KEEP_AUTO]:
            old.unlink()


def restore(root, name, apply=False, now=None, *, history_only=False):
    now = now or datetime.now(UTC)
    with reader.locked(root, ".build.lock"), reader.locked(root, readonly=not apply):
        if name == "good":
            path = root / storage.GOOD
        elif re.fullmatch(r"[0-9]{8}T[0-9]{12}Z(-auto)?", name):
            path = root / "data/backups" / (name + ".json")
        else:
            raise ValueError("Invalid backup ID")
        raw = path.read_bytes()
        envelope = json.loads(raw)
        if not isinstance(envelope, dict) or not isinstance(envelope.get("files"), dict):
            raise ValueError("Invalid snapshot")
        extended = history.DB in envelope["files"]
        extras = [n for n in (history.DB, storage.BREWERIES) if n in envelope["files"]]
        files = storage.unpack(raw, (*storage.STATE, *extras))
        breweries = files.pop(storage.BREWERIES, None)
        if storage.BREWERIES in extras:
            brewdb.validate(breweries)
        if extended:
            if not files[history.DB]:
                raise ValueError("Missing history image")
            with history.database(root, image=files[history.DB]):
                pass
        if history_only:
            if not extended:
                raise ValueError("This snapshot predates history")
            print(name, "· replaces history only · keeps current edition and reader files")
            if not apply:
                print(f"To restore: arb restore {name} --history-only --apply")
                return
            print("Safety copy", storage.backup(root))
            storage.atomic(root / history.DB, files[history.DB])
            if ingest.load_state(root / "data/frontpage.json"):
                ingest.render_saved(root, archived=True)
            return
        if name == "good":
            # Repair the edition without undoing subsequent reader decisions.
            current = storage.capture(root)
            for key in storage.STATE[:3]:
                files[key] = current[key]
        page = validate(files)
        scope = "edition only" if name == "good" else "edition and reader files"
        scope += " · replaces history" if extended else " · preserves history"
        scope += " · replaces breweries" if breweries else " · preserves breweries"
        print(f"{name} · {page.generated_at.isoformat()} · {scope}")
        if not apply:
            print(f"To restore: arb restore {name} --apply")
            return
        print("Safety copy", storage.backup(root))
        storage.apply(root, files)
        ingest.reassemble(root, now)
        if breweries:  # last, so a failed restore above never touches it
            storage.atomic(root / storage.BREWERIES, breweries)


def status(root, doctor=False):
    with reader.locked(root, readonly=True):
        report = health.read(root)
        try:
            page = FrontpagePayload.model_validate_json((root / "data/frontpage.json").read_bytes())
            generated = page.generated_at
            print("Edition", generated.astimezone(ingest.CENTRAL).isoformat())
        except (sqlite3.Error, OSError, ValueError):
            generated = None
            print("Missing or unreadable edition · arb restore good or arb build")
        print(health.summary(report, generated, datetime.now(UTC)))
        for source in report.get("sources", []):
            print(source["name"], source.get("error", f"{source['entries']} entries · {source['skipped']} skipped"))
        if not doctor:
            return
        if (root / history.DB).exists():
            with history.database(root) as db:
                print("History", "paused" if (root / history.PAUSE).exists() else "active",
                      "·", db.execute("SELECT count(*) FROM events").fetchone()[0], "events")
        sources, _ = ingest.load_config(root)
        print(len(ingest.skip_patterns(sources)), "enabled sources · model", ingest.model(),
              "· call limit", health.limit())
        print("OpenRouter key", "present" if os.getenv("OPENROUTER_API_KEY") else "missing · check .env")
        print("Storage", "writable" if all(os.access(root / d, os.W_OK) for d in ("data", "public", "config"))
              else "check permissions", "·", shutil.disk_usage(root).free // 1048576, "MiB free")
        print("arb", shutil.which("arb") or "missing from PATH")
        for job in ("server", "refresh"):
            if shutil.which("launchctl"):
                result = subprocess.run(["launchctl", "print", f"gui/{os.getuid()}/com.ryanjohnson.thearbrew.{job}"],
                                        capture_output=True, text=True, timeout=3)
                print(job, "loaded" if not result.returncode else "unavailable or unloaded")
        if (root / storage.GOOD).exists():
            validate(storage.unpack((root / storage.GOOD).read_bytes()))
            print("Last-good snapshot valid")
        else:
            print("No last-good snapshot yet · arb render after a successful build")


def migrate(root, apply=False, now=None):
    """Rehearse activation on a private copy. Never re-fetch or rewrite reader inputs."""
    with reader.locked(root, ".build.lock"), reader.locked(root, readonly=not apply):
        original = storage.capture(root)
        page = validate(original)
        stamp = now or datetime.now(UTC)
        stories = [page.top_lead] + [s for _, items in page.columns for s in items]
        with tempfile.TemporaryDirectory() as folder:
            copy = Path(folder)
            storage.apply(copy, storage.capture(root, (*storage.STATE, history.DB,
                                                      "config/sources.yaml", "config/overrides.yaml")))
            with history.database(copy, write=True) as db:
                history.record(db, stories, stamp, ingest.url_id)
            ingest.render_saved(copy, page.generated_at)
            with history.database(copy) as db:
                ids = {row[0] for row in db.execute("SELECT id FROM reports")}
                if not all(s.id in ids for s in stories) or storage.capture(copy) != original:
                    raise ValueError("Migration reconciliation failed")
                print(len(stories), "edition stories verified ·", len(ids), "source IDs ·",
                      len(history.roots(db)), "events · reader files unchanged")
            derived = ("public/index.html", "public/feed.xml")
            outputs = storage.capture(copy, derived)
            for name in derived:
                before = root / name
                print(name, "unchanged" if before.exists() and before.read_bytes() == outputs[name] else "will update")
            if not apply:
                print("Preview only · arb migrate --apply")
                return
            print("Safety copy", storage.backup(root))
            (root / history.PAUSE).unlink(missing_ok=True)
            storage.apply(root, storage.capture(copy, (history.DB, storage.GOOD, *derived)))
            if storage.capture(root, derived) != outputs or storage.capture(root) != original:
                raise ValueError("Activation reconciliation failed")


def main(root=ingest.ROOT):
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("status", "doctor", "backup", "auto-backup", "restore", "migrate", "history-off", "history-on"))
    parser.add_argument("name", nargs="?")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--history-only", action="store_true")
    args = parser.parse_args()
    if args.history_only and args.command != "restore":
        parser.error("--history-only requires restore")
    try:
        if args.command in ("migrate", "history-on"):
            migrate(root, args.apply or args.command == "history-on")
        elif args.command == "history-off":
            with reader.locked(root, ".build.lock"), reader.locked(root):
                storage.atomic(root / history.PAUSE, b"paused")
                if (root / "data/frontpage.json").exists():
                    ingest.render_saved(root, archived=True)
                print("History paused · arb history-on to resume")
        elif args.command == "backup":
            with reader.locked(root, readonly=True):
                try:
                    validate(storage.capture(root))
                except (ValueError, TypeError, KeyError, yaml.YAMLError):
                    print("Warning · the edition is unreadable or missing. Saving everything as is;",
                          "restore research from this snapshot with --history-only")
                with history.database(root):
                    pass
                print("Backup", storage.backup(root))
        elif args.command == "auto-backup":
            auto_backup(root, dest=os.getenv("ARB_BACKUP_DIR"))
        elif args.command == "restore":
            if not args.name:
                print("Preview with arb restore good or arb restore ID")
                for path in sorted((root / "data/backups").glob("*.json"), reverse=True):
                    print(path.stem)
            else:
                restore(root, args.name, args.apply, history_only=args.history_only)
        else:
            status(root, args.command == "doctor")
    except (sqlite3.Error, OSError, ValueError, TypeError, KeyError, yaml.YAMLError, re.error, ingest.BuildError) as exc:
        print("Could not complete", args.command, "·", str(exc) if isinstance(exc, ingest.BuildError)
              else type(exc).__name__, "· check edition, snapshot ID and configuration")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
