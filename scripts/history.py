"""Private local research. All callers hold the reader lock.

Use SQLite's in-memory image API to commit one closed database image alongside
the wire's existing file journal. No open on-disk handles or WAL sidecars.
"""
import hashlib
import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import date

from pydantic import HttpUrl

import storage
from models import froth_problems

DB = storage.HISTORY
PAUSE = storage.PAUSED
KINDS = ("Unclassified", "Opening", "Expansion", "Relocation", "Temporary pause", "Closure",
         "Ownership", "Distribution", "Rule", "Release", "Other")
STAGES = ("Unreviewed", "Announced", "Pending", "Operating", "Closed", "Withdrawn", "Confirmed", "Disputed")
FIELDS = ("organization", "aliases", "owner", "brands", "site", "city", "county", "kind", "stage",
          "jurisdiction", "occurred", "effective", "evidence", "uncertainty", "correction", "parent")
# Optional keys live in the existing audited event JSON. Legacy reviews remain valid.
DETAILS = ("document", "procedure", "activity", "exceptions", "deadline", "official", "next_check",
           "distributor", "territory", "channel", "starts", "ends", "exclusive")
SCHEMA = """
CREATE TABLE organizations(id INTEGER PRIMARY KEY, identity TEXT UNIQUE NOT NULL);
CREATE TABLE sites(id INTEGER PRIMARY KEY, organization INTEGER REFERENCES organizations,
                   location TEXT NOT NULL, city TEXT NOT NULL, UNIQUE(organization,location,city));
CREATE TABLE events(id TEXT PRIMARY KEY, title TEXT NOT NULL, fields TEXT NOT NULL,
                    saved INTEGER DEFAULT 0, note TEXT DEFAULT '', updated INTEGER DEFAULT 0);
CREATE TABLE reports(id TEXT PRIMARY KEY, event TEXT REFERENCES events, url TEXT NOT NULL,
                     publisher TEXT NOT NULL, first_seen TEXT NOT NULL, last_seen TEXT NOT NULL);
CREATE TABLE observations(seq INTEGER PRIMARY KEY, report TEXT REFERENCES reports,
                          observed TEXT NOT NULL, digest TEXT, record TEXT NOT NULL);
CREATE INDEX evidence ON observations(report,seq);
CREATE TABLE changes(seq INTEGER PRIMARY KEY, event TEXT REFERENCES events, at TEXT,
                     action TEXT, reason TEXT, prior TEXT, revised TEXT);
CREATE TABLE editions(id TEXT PRIMARY KEY, generated TEXT, members TEXT, html TEXT, rss TEXT);
CREATE TABLE settings(key TEXT PRIMARY KEY,value TEXT);
PRAGMA user_version=1;
"""


def digest(value):
    return hashlib.sha256(value).hexdigest()


def encode(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False)


def verify(db):
    if db.execute("PRAGMA user_version").fetchone()[0] != 1:
        raise ValueError("Unknown research database version")
    if db.execute("PRAGMA quick_check").fetchone()[0] != "ok" or db.execute("PRAGMA foreign_key_check").fetchone():
        raise ValueError("Damaged research database")
    for table in ("organizations", "sites", "events", "reports", "observations", "changes", "editions", "settings"):
        db.execute(f"SELECT * FROM {table} LIMIT 0")


@contextmanager
def database(root, *, write=False, image=None):
    path = root / DB
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA foreign_keys=ON")
        if image is not None or path.exists():
            db.deserialize(path.read_bytes() if image is None else image)
            verify(db)
        else:
            db.executescript(SCHEMA)
        yield db
        if write and db.total_changes:
            db.commit()
            storage.atomic(path, db.serialize())
    finally:
        db.close()


def setting(db, key, default=""):
    row = db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return row[0] if row else default


def put(db, key, value):
    db.execute("INSERT OR REPLACE INTO settings VALUES(?,?)", (key, str(value)))


def find(db, key):
    row = db.execute("SELECT * FROM events WHERE id=?", (key,)).fetchone()
    if not row:
        raise ValueError("This event is unavailable. Reload History.")
    return dict(row) | json.loads(row["fields"])


def event_id(db, key):
    row = db.execute("SELECT event FROM reports WHERE id=?", (key,)).fetchone()
    return row[0] if row else key


def log_change(db, key, now, action, reason="", prior=None, revised=None):
    seq = db.execute("INSERT INTO changes(event,at,action,reason,prior,revised) VALUES(?,?,?,?,?,?)",
                     (key, now.isoformat(), action, reason, prior, revised)).lastrowid
    db.execute("UPDATE events SET updated=? WHERE id=?", (seq, key))


def initial(title):
    fields = dict.fromkeys(FIELDS, "")
    fields.update(kind=KINDS[0], stage=STAGES[0])
    # Keep the location explicit and the stage unreviewed. No tenant/host guesses.
    match = re.fullmatch(r"(.{2,60}?) (?:pizza joint and brewery|brewery) expands to (.+?) in ([A-Za-z .'-]+)", title, re.I)
    if match:
        org, site, city = match.groups()
        fields.update(organization="SQZBX" if org.casefold() == "sqzbx" else org,
                      site=site, city=city, kind="Expansion")
    return fields


def observe(db, key, report, url, publisher, record, now):
    stamp = now.isoformat()
    db.execute("INSERT OR IGNORE INTO reports VALUES(?,?,?,?,?,?)", (report, key, url, publisher, stamp, stamp))
    db.execute("UPDATE reports SET last_seen=? WHERE id=? AND last_seen<>?", (stamp, report, stamp))
    if not record:
        return
    body = encode(record)
    previous = db.execute("SELECT digest FROM observations WHERE report=? ORDER BY seq DESC LIMIT 1", (report,)).fetchone()
    if previous and previous[0] == digest(body.encode()):
        return
    db.execute("INSERT INTO observations(report,observed,digest,record) VALUES(?,?,?,?)",
               (report, stamp, digest(body.encode()), body))
    if previous:
        log_change(db, event_id(db, report), now, "Updated evidence")


def identities(db, fields):
    """Stable identity keys. Keep old keys in revisions when an association is corrected."""
    org, site, city = site_id(fields)
    fields["organization_id"] = fields["site_id"] = None
    if org:
        db.execute("INSERT OR IGNORE INTO organizations(identity) VALUES(?)", (org,))
        oid = db.execute("SELECT id FROM organizations WHERE identity=?", (org,)).fetchone()[0]
        fields["organization_id"] = oid
        if site and city:
            db.execute("INSERT OR IGNORE INTO sites(organization,location,city) VALUES(?,?,?)", (oid, site, city))
            fields["site_id"] = db.execute("SELECT id FROM sites WHERE organization=? AND location=? AND city=?",
                                          (oid, site, city)).fetchone()[0]
    return fields


def record(db, stories, now, url_id, *, built=None, raw_updates=None):
    """Observe clustered parents and supporting reports, without collapsing independent histories."""
    for story in stories:
        ids = [story.id] + [url_id(str(link.url)) for link in story.related_links]
        known = [event_id(db, i) for i in ids if db.execute("SELECT 1 FROM reports WHERE id=?", (i,)).fetchone()]
        key = known[0] if known else story.id
        if not known:
            db.execute("INSERT INTO events(id,title,fields) VALUES(?,?,?)",
                       (key, story.headline, encode(identities(db, initial(story.headline)))))
            log_change(db, key, now, "New report")
        for i, link in enumerate([None, *story.related_links]):
            rid = ids[i]
            detail = story if not link else (built or {}).get(rid, (None,))[0]
            if link and "/subscriber/" in str(link.url).lower():
                continue
            exists = db.execute("SELECT 1 FROM reports WHERE id=?", (rid,)).fetchone()
            if (known or link) and not exists:
                log_change(db, key, now, "Additional coverage")
            info = None
            if detail and (not exists or rid in (built or {})):
                info = dict(headline=detail.headline, original=detail.original_title, excerpt=detail.excerpt,
                            published=detail.published_at.isoformat(), source=detail.source_name,
                            status=detail.status, section=detail.column, impact=detail.impact)
            observe(db, key, rid, str(link.url if link else story.url),
                    link.label if link else story.outlet or story.source_name, info, now)
    for raw in (raw_updates or {}).values():
        previous = db.execute("""SELECT r.event,o.record FROM reports r JOIN observations o ON o.report=r.id
                               WHERE r.id=? ORDER BY o.seq DESC LIMIT 1""", (raw.id,)).fetchone()
        if not previous:
            continue
        prior = json.loads(previous["record"])
        if raw.title == (prior.get("original") or prior["headline"]) and raw.snippet == prior["excerpt"]:
            continue
        updated = dict(prior, original=raw.title, headline=raw.title, excerpt=raw.snippet,
                       published=raw.published_at.isoformat(), status="Unreviewed feed revision")
        observe(db, previous["event"], raw.id, raw.url, raw.outlet or raw.source_name, updated, now)


def remember(root, stories, now, url_id, files, payload, **kwargs):
    if (root / PAUSE).exists():
        return
    with database(root, write=True) as db:
        record(db, stories, now, url_id, **kwargs)
        members = [payload.top_lead.id] + [s.id for _, group in payload.columns for s in group]
        html = digest(files[root / "public/index.html"])
        rss = digest(files[root / "public/feed.xml"])
        db.execute("INSERT OR IGNORE INTO editions VALUES(?,?,?,?,?)",
                   (digest((html + rss).encode()), payload.generated_at.isoformat(), encode(members), html, rss))


def normalize(text):
    return " ".join(text.casefold().split())


def site_id(event):
    return tuple(normalize(event[k]) for k in ("organization", "site", "city"))


def roots(db):
    return [dict(r) | json.loads(r["fields"]) for r in db.execute("SELECT * FROM events ORDER BY updated DESC")]


def directory(events):
    orgs = {}
    for e in events:
        if not e["organization"] or e["parent"]:
            continue
        org = orgs.setdefault(e["organization_id"], dict(name=e["organization"], events=[], sites={}, openings=set()))
        org["events"].append(e)
        if e["site"] and e["city"]:
            sid = e["site_id"]
            org["sites"].setdefault(sid, e)
            if e["stage"] == "Operating" and e["kind"] in ("Opening", "Expansion") and e["evidence"]:
                org["openings"].add(sid)
    return sorted(orgs.values(), key=lambda x: x["name"].casefold())


def corrections(root):
    if (root / PAUSE).exists() or not (root / DB).exists():
        return {}
    with database(root) as db:
        fields = {e["id"]: e for e in roots(db)}
        result = {}
        for rid, key in db.execute("SELECT id,event FROM reports"):
            e = fields[key]
            correction = fields[e["parent"] or key]["correction"]
            if correction:
                result[rid] = correction
        return result


def review(db, old, form, now):
    if str(old["updated"]) != form.get("version"):
        raise ValueError("This event changed. Reload before editing.")
    key = old["id"]
    if form["action"] == "undo":
        stack = []  # each review pushes what it replaced; each undo pops one
        for row in db.execute("SELECT action,prior FROM changes WHERE event=? AND prior IS NOT NULL ORDER BY seq", (key,)):
            if row["action"] != "Undo":
                stack.append(row["prior"])
            elif stack:
                stack.pop()
        if not stack:
            raise ValueError("No review to undo.")
        fields, reason = json.loads(stack[-1]), "Undo last review"
    else:
        fields = {k: form.get(k, "").strip() for k in FIELDS}
        fields.update({k: form.get(k, old.get(k, "")).strip() for k in DETAILS})
        reason = form.get("reason", "").strip()
        if not reason:
            raise ValueError("Give a short reason for this review.")
    if fields["kind"] not in KINDS or fields["stage"] not in STAGES:
        raise ValueError("Choose a listed action and stage.")
    if any(len(fields.get(k, "")) > 500 for k in FIELDS + DETAILS) or len(reason) > 500:
        raise ValueError("Keep each review field within 500 characters.")
    for k in ("occurred", "effective", "deadline", "starts", "ends"):
        if fields.get(k):
            fields[k] = date.fromisoformat(fields[k]).isoformat()
    if fields.get("starts") and fields.get("ends") and fields["ends"] < fields["starts"]:
        raise ValueError("Territory end must be on or after its start.")
    if fields.get("exclusive") not in (None, "", "Unknown", "Exclusive", "Non-exclusive"):
        raise ValueError("Choose an exclusivity option.")
    if fields.get("official"):
        fields["official"] = str(HttpUrl(fields["official"]))
    if fields.get("exclusive") in ("Exclusive", "Non-exclusive") and not fields["evidence"]:
        raise ValueError("Cite evidence for the stated exclusivity.")
    if fields["evidence"]:
        fields["evidence"] = str(HttpUrl(fields["evidence"]))
    if fields["stage"] == "Operating" and not all((*site_id(fields), fields["evidence"])):
        raise ValueError("Operating requires an organization, site, city and evidence URL.")
    if fields["correction"]:
        fields["correction"] = " ".join(fields["correction"].split())
        if not 15 <= len(fields["correction"]) <= 95 or froth_problems(fields["correction"]):
            raise ValueError("Use a neutral 15–95 character correction.")
    if fields["parent"]:
        target = find(db, fields["parent"])
        if target["id"] == key or target["parent"] or any(e["parent"] == key for e in roots(db)):
            raise ValueError("Choose an independent event. Unlink existing follow-ups first.")
    revised = encode(identities(db, fields))
    if revised != old["fields"]:
        db.execute("UPDATE events SET fields=? WHERE id=?", (revised, key))
        log_change(db, key, now, "Review" if form["action"] != "undo" else "Undo", reason, old["fields"], revised)


def act(root, form, now):
    if (root / PAUSE).exists():
        raise ValueError("History is paused. Run arb history-on.")
    action = form["action"]
    with database(root, write=True) as db:
        if action in ("caught", "back"):
            cursor = int(setting(db, "cursor", "0"))
            if action == "caught":
                upto = int(form["upto"])
                if not cursor < upto <= min(cursor + 50, db.execute("SELECT coalesce(max(seq),0) FROM changes").fetchone()[0]):
                    raise ValueError("Refresh changes before continuing.")
                put(db, "previous", cursor)
            else:
                upto = int(setting(db, "previous", "0"))
            put(db, "cursor", upto)
            return "/changes"
        key = event_id(db, form["id"])
        old = find(db, key)
        if action in ("save", "remove"):
            db.execute("UPDATE events SET saved=? WHERE id=?", (int(action == "save"), key))
        elif action == "note":
            db.execute("UPDATE events SET note=?,saved=1 WHERE id=?", (form.get("note", "")[:2000], key))
        elif action in ("review", "undo"):
            review(db, old, form, now)
        elif action != "resume":
            raise ValueError("Unknown research action.")
        put(db, "resume", key)
        return "/event?id=" + key


def view(root, path, params):
    """Build a private view. GETs never advance the review cursor."""
    if (root / PAUSE).exists():
        return dict(paused=True)
    with database(root) as db:
        events = roots(db)
        by_id = {e["id"]: e for e in events}
        for e in events:
            e["label"] = e["correction"] or e["title"]
        resume = by_id.get(setting(db, "resume"))
        query = params.get("q", "").strip()[:120] if path in ("/history", "/saved", "/directory") else ""
        term = normalize(query)
        hits = {e["id"] for e in events if term in normalize(" ".join(
            [e["title"], e["note"], *(e.get(k, "") for k in FIELDS + DETAILS)]))}
        if term:
            hits.update(row[0] for row in db.execute("""SELECT r.event,r.publisher,o.record FROM reports r
                        LEFT JOIN observations o ON r.id=o.report""")
                        if term in normalize(row[1] + " " + (row[2] or "")))
        events = [e for e in events if e["id"] in hits]
        context = dict(path=path, q=query, resume=resume, kinds=KINDS, stages=STAGES, by_id=by_id)
        if path == "/event":
            key = event_id(db, params.get("id", ""))
            if key not in by_id:
                raise ValueError("Event unavailable. Open History to find the current record.")
            event = by_id[key]
            group = event["parent"] or key
            family = [e for e in events if e["id"] == group or e["parent"] == group]
            keys = [e["id"] for e in family]
            marks = ",".join("?" for _ in keys)
            evidence = []
            for row in db.execute(f"""SELECT r.*,o.observed,o.record FROM reports r LEFT JOIN observations o
                       ON o.report=r.id WHERE r.event IN ({marks}) ORDER BY o.seq DESC""", keys):
                evidence.append(dict(row) | dict(info=json.loads(row["record"]) if row["record"] else {}))
            changes = [dict(r) | dict(values=json.loads(r["revised"] or "{}"))
                       for r in db.execute(f"SELECT * FROM changes WHERE event IN ({marks}) ORDER BY seq DESC", keys)]
            context.update(event=event, family=family, evidence=evidence, changes=changes,
                           choices=[e for e in events if e["id"] != key and not e["parent"]])
        elif path == "/changes":
            cursor = int(setting(db, "cursor", "0"))
            rows = db.execute("SELECT * FROM changes WHERE seq>? ORDER BY seq LIMIT 51", (cursor,)).fetchall()
            context.update(changes=rows[:50], more=len(rows) > 50, cursor=cursor,
                           can_undo=int(setting(db, "previous", "0")) < cursor)
        elif path == "/directory":
            context.update(orgs=directory(events))
        elif path == "/saved":
            events = [e for e in events if e["saved"]]
        page = max(1, int(params.get("page", 1)))
        context.update(events=events[(page-1)*30:page*30], page=page, total=len(events))
        return context
