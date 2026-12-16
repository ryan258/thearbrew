"""The maintained brewery record: data/breweries.sqlite3 (spec.md section 16)."""

import csv
import sqlite3
from contextlib import contextmanager
from datetime import date
from urllib.parse import urldefrag, urlsplit

import storage

SCHEMA = """
create table if not exists breweries(
  permit_number text primary key, name text not null, company text not null, permit_types text not null,
  address text not null, city text not null, zip text not null, county text not null,
  active integer not null, month text not null,
  about text not null default '', status text not null default 'unclear',
  source text not null default '', checked text not null default '');
create table if not exists links(
  permit_number text not null references breweries, kind text not null, url text not null,
  found text not null, added text not null, primary key(permit_number, url));
"""
HOSTS = {"facebook.com": "facebook", "instagram.com": "instagram", "x.com": "x", "twitter.com": "x",
         "tiktok.com": "tiktok", "youtube.com": "youtube", "youtu.be": "youtube", "untappd.com": "untappd"}
PERMIT = ("name", "company", "permit_types", "address", "city", "zip", "county")


def path(root):
    return root / "data" / "breweries.sqlite3"


def export_path(root):
    return root / "data" / "breweries.sql"


def rebuild(root):
    """A missing database comes back from its text export (spec.md section 16)."""
    if path(root).exists() or not export_path(root).exists():
        return
    db = sqlite3.connect(":memory:")
    try:
        db.executescript(export_path(root).read_text())
        storage.atomic(path(root), db.serialize())
    finally:
        db.close()


@contextmanager
def connect(root):
    rebuild(root)
    db = sqlite3.connect(path(root))
    db.row_factory = sqlite3.Row
    try:
        with db:  # commit on success, roll back on error
            db.executescript(SCHEMA)
            yield db
        storage.atomic(export_path(root), ("\n".join(db.iterdump()) + "\n").encode())
    finally:
        db.close()


def validate(image):
    """Raise unless the bytes are a readable brewery database."""
    db = sqlite3.connect(":memory:")
    try:
        db.deserialize(image or b"")
        if db.execute("pragma integrity_check").fetchone()[0] != "ok":
            raise ValueError("Damaged brewery database")
        db.execute("select permit_number, name, active from breweries limit 1")
        db.execute("select permit_number, kind, url from links limit 1")
    finally:
        db.close()


def web(url):
    return url.startswith(("https://", "http://")) and bool(urlsplit(url).hostname)


def kind(url):
    host = urlsplit(url).hostname or ""
    return next((k for h, k in HOSTS.items() if host == h or host.endswith("." + h)), "website")


def add(db, permit_number, url, found):
    url = urldefrag(url.strip()).url
    if not web(url):
        raise ValueError(f"Not a web link: {url}")
    return db.execute("insert or ignore into links values(?,?,?,?,?)",
                      (permit_number, kind(url), url, found, date.today().isoformat())).rowcount


def link(root, name, url, found="manual"):
    with connect(root) as db:
        rows = db.execute("select * from breweries where active and instr(lower(name), lower(?))", (name,)).fetchall()
        if len(rows) != 1:
            options = "\n".join(f"  {r['name']} ({r['city']}) · {r['permit_number']}" for r in rows)
            rows = db.execute("select * from breweries where permit_number = ?", (name,)).fetchall()
            if len(rows) != 1:
                raise ValueError(f"'{name}' matches several. Use the permit number:\n{options}" if options
                                 else f"No active brewery matches '{name}'.")
        b = rows[0]
        new = add(db, b["permit_number"], url, found)
        return f"{'Saved' if new else 'Already had'} {kind(url)} for {b['name']} ({b['city']})."


def sync(root):
    """Bring permit fields up to the newest snapshot. Research and links are never overwritten."""
    files = sorted((root / "data").glob("ar-breweries-????-??.csv"))
    if not files:
        return
    month = files[-1].stem[-7:]
    with files[-1].open(newline="") as f:
        rows = list(csv.DictReader(f))
    with connect(root) as db:
        db.execute("update breweries set active = 0")
        for r in rows:
            db.execute(f"""insert into breweries(permit_number, {", ".join(PERMIT)}, active, month)
                values(?,?,?,?,?,?,?,?,1,?) on conflict(permit_number) do update set
                {", ".join(f"{c}=excluded.{c}" for c in PERMIT)}, active=1, month=excluded.month""",
                (r["permit_number"], *(r[c] for c in PERMIT), month))
        seed = root / "data" / "brewery-details.csv"
        if seed.exists():
            with seed.open(newline="") as f:
                for d in csv.DictReader(f):
                    b = db.execute("select permit_number from breweries where name=? and city=? and checked=''",
                                   (d["name"], d["city"])).fetchone()
                    if b:
                        db.execute("update breweries set about=?, status=?, source=?, checked=? where permit_number=?",
                                   (d["about"], d["status"], d["source"] if web(d["source"]) else "", d["checked"], b[0]))
                        if web(d["website"]):
                            add(db, b[0], d["website"], "research")


def active(root):
    """(snapshot month, active breweries with links), read-only."""
    rebuild(root)
    if not path(root).exists():
        return None, []
    db = sqlite3.connect(f"{path(root).resolve().as_uri()}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    try:
        links = {}
        for l in db.execute("select * from links order by kind != 'website', kind, url"):
            links.setdefault(l["permit_number"], []).append((l["kind"], l["url"]))
        rows = [dict(r, links=links.get(r["permit_number"], []))
                for r in db.execute("select * from breweries where active order by name")]
    finally:
        db.close()
    return max((r["month"] for r in rows), default=None), rows
