"""Small local transactions. The caller holds the reader lock throughout."""
import base64
import hashlib
import json
import os
import sqlite3
import tempfile
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

STATE = ("config/me.yaml", "data/feedback.json", "data/hidden.json",
         "data/frontpage.json", "data/seen.json")
GOOD = "data/.last-good.json"
HISTORY = "data/history.sqlite3"
PAUSED = "data/.history-paused"
BREWERIES = "data/breweries.sqlite3"  # backed up, but outside MANAGED: restore writes it last
MANAGED = (*STATE, "public/index.html", "public/feed.xml", GOOD, HISTORY, PAUSED)
JOURNAL = "data/.journal.json"


def atomic(path: Path, data: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, suffix=".tmp", delete=False) as stream:
        tmp = Path(stream.name)
        try:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
    try:
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def capture(root, names=STATE):
    return {n: (root / n).read_bytes() if (root / n).exists() else None for n in names}


def pack(files):
    data = {n: base64.b64encode(v).decode() if v is not None else None for n, v in files.items()}
    body = json.dumps(data, sort_keys=True)
    return json.dumps({"version": 1, "sha256": hashlib.sha256(body.encode()).hexdigest(),
                       "files": data}).encode()


def unpack(raw, names=STATE):
    obj = json.loads(raw)
    if not isinstance(obj, dict) or obj.get("version") != 1 or not isinstance(obj.get("files"), dict):
        raise ValueError("Invalid snapshot")
    files = obj["files"]
    digest = hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()
    if names == MANAGED and set(files) == set(MANAGED[:-2]):
        names = MANAGED[:-2]  # Allow recovery from a pre-history interrupted write.
    if set(files) != set(names) or obj.get("sha256") != digest:
        raise ValueError("Snapshot checksum or file list mismatch")
    return {n: base64.b64decode(v, validate=True) if v is not None else None for n, v in files.items()}


def apply(root, files):
    for name, data in files.items():
        path = root / name
        if data is None:
            path.unlink(missing_ok=True)
        elif not path.exists() or path.read_bytes() != data:
            atomic(path, data)


def recover(root):
    journal = root / JOURNAL
    if journal.exists():
        apply(root, unpack(journal.read_bytes(), MANAGED))
        journal.unlink()


@contextmanager
def transaction(root):
    journal = root / JOURNAL
    before = capture(root, MANAGED)
    atomic(journal, pack(before))
    try:
        yield
        journal.unlink()
    except BaseException:
        recover(root)
        raise


def backup(root, suffix="", now=None):
    folder = root / "data/backups"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    name = (now or datetime.now(UTC)).strftime("%Y%m%dT%H%M%S%fZ") + suffix
    files = capture(root, (*STATE, HISTORY) if (root / HISTORY).exists() else STATE)
    if (root / BREWERIES).exists():
        db = sqlite3.connect(f"{(root / BREWERIES).resolve().as_uri()}?mode=ro", uri=True)
        try:
            files[BREWERIES] = db.serialize()  # consistent even if arb brews is writing
        finally:
            db.close()
    atomic(folder / (name + ".json"), pack(files))
    return name
