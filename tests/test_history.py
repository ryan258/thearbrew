"""Phase 3 acceptance. All industry developments here are fictional."""
from datetime import timedelta

import pytest

import history
import ingest
import ops
import reader
import server
import storage
from test_pipeline import CITY, NOW, OUTLET, rss, site  # noqa: F401

A = ("SQZBX brewery expands to Sample Street in Hot Springs", "https://o.test/sqzbx", 2)
B = ("Second source covers the SQZBX expansion", "https://c.test/news", 1)
C = ("SQZBX opens the new Sample Street site", "https://o.test/open", 0)
ID = ingest.url_id(A[1])


def setup_edition(site):
    site.feeds[OUTLET] = rss(A)
    site.feeds[CITY] = rss(B)
    site.model.rules[B[0]] = dict(cluster_with=ID)
    site.model.rules[A[0]] = dict(status="proposed")
    site.model.rules[B[0]]["status"] = "proposed"
    site.feeds[OUTLET] = rss(A, ("Example local taproom hosts a winter market", "https://o.test/m", 3))
    return ingest.build(site, NOW)


def action(site, command, key=ID, /, **params):
    with reader.locked(site):
        history.act(site, dict(action=command, id=key, **params), NOW)


def review(site, /, key=ID, **changes):
    with history.database(site) as db:
        e = history.find(db, key)
    values = {k: e[k] for k in history.FIELDS}
    action(site, "review", key, version=str(e["updated"]), reason="Fixture review", **(values | changes))


def detail(site):
    return history.view(site, "/event", {"id": ID})


def test_opening_duplicate_correction_restart(site):
    setup_edition(site)
    assert len(detail(site)["evidence"]) == 2
    review(site, stage="Announced", aliases="Sample Pizza", owner="Test owner", brands="Test brand")
    assert not history.view(site, "/directory", {})["orgs"][0]["openings"]
    site.feeds[OUTLET] = rss(A, C)
    ingest.build(site, NOW + timedelta(hours=2))
    review(site, ingest.url_id(C[1]), parent=ID)
    with pytest.raises(ValueError):
        review(site, stage="Operating")
    review(site, stage="Operating", evidence=C[1], occurred="2026-12-12")
    action(site, "note", note="private <script>example</script>")
    corrected = "SQZBX opens a site on Sample Street in Hot Springs"
    review(site, correction=corrected)
    ingest.build(site, NOW + timedelta(hours=3), rerate=True)
    for f in ("public/index.html", "public/feed.xml"):
        text = (site / f).read_text()
        assert corrected in text and "private" not in text
    assert "private" not in str(site.model.calls)
    org, = history.view(site, "/directory", {})["orgs"]
    assert len(org["sites"]) == len(org["openings"]) == 1
    assert len(detail(site)["evidence"]) >= 3
    assert detail(site)["event"]["title"] == A[0]
    assert history.view(site, "/history", {"q":"test brand"})["total"] == 1
    html = server.ENV.get_template("history.html.j2").render(**detail(site))
    assert "&lt;script&gt;" in html and "Fixture review" in html
    action(site, "undo", version=str(detail(site)["event"]["updated"]))
    assert not detail(site)["event"]["correction"]
    assert len(detail(site)["changes"]) >= 6


def test_cursor_and_retention(site):
    setup_edition(site)
    action(site, "save")
    rows = history.view(site, "/changes", {})["changes"]
    assert len(rows) == 3
    ingest.rerender(site, NOW)
    assert len(history.view(site, "/changes", {})["changes"]) == len(rows)
    review(site, county="Garland")
    action(site, "caught", upto=str(rows[-1]["seq"]))
    assert len(history.view(site, "/changes", {})["changes"]) == 1
    action(site, "back")
    assert len(history.view(site, "/changes", {})["changes"]) == 4
    site.feeds[OUTLET] = rss(("New edition from a different brewery", "https://o.test/new", -1200))
    ingest.build(site, NOW + timedelta(days=50))
    assert ID not in (site / "public/index.html").read_text()
    saved = history.view(site, "/saved", {})
    assert saved["events"][0]["id"] == saved["resume"]["id"] == ID
    action(site, "remove")
    assert not history.view(site, "/saved", {})["events"] and detail(site)["event"]


def test_revision_repeated_feed(site):
    setup_edition(site)
    site.feeds[OUTLET] = rss(("SQZBX postpones Sample Street expansion", A[1], 1))
    ingest.build(site, NOW + timedelta(hours=1))
    ingest.build(site, NOW + timedelta(hours=2))
    assert len([c for c in detail(site)["changes"] if c["action"] == "Updated evidence"]) == 1


def test_migrate_restore_legacy_and_fault(site, monkeypatch):
    setup_edition(site)
    (site / history.DB).unlink()
    before = storage.capture(site)
    old = storage.backup(site)
    ops.migrate(site, False, NOW)
    assert not (site / history.DB).exists()
    ops.migrate(site, True, NOW)
    assert storage.capture(site) == before
    action(site, "note", note="retained")
    saved = storage.backup(site)
    action(site, "note", note="later")
    ops.restore(site, old, True, NOW)
    assert detail(site)["event"]["note"] == "later"
    ops.restore(site, saved, True, NOW)
    assert detail(site)["event"]["note"] == "retained"
    managed = storage.capture(site, storage.MANAGED)
    with pytest.raises(OSError), reader.locked(site):
        history.act(site, dict(action="remove", id=ID), NOW)
        raise OSError("crash")
    assert storage.capture(site, storage.MANAGED) == managed


def test_readonly_routes_and_review_form(site):
    setup_edition(site)
    before = (site / history.DB).read_bytes()
    for route in ("/event","/directory","/saved","/changes","/history"):
        context = history.view(site, route, {"id": ID})
        page = server.ENV.get_template("history.html.j2").render(**context)
        assert "<script" not in page
    assert (site / history.DB).read_bytes() == before
    with pytest.raises(ValueError):
        review(site, parent=ID)
    with pytest.raises(ValueError):
        review(site, evidence="file:///etc/passwd")


def test_history_forms_and_origin(site):
    import threading
    import httpx

    setup_edition(site)
    srv = server.make_server(site, port=0)
    srv.clock = lambda: NOW
    thread = threading.Thread(target=srv.serve_forever, args=(0.03,), daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        with httpx.Client(base_url=base, headers={"Origin":base}, follow_redirects=True) as client:
            assert 'formaction="/research"' in client.get("/").text
            form = {"action":"save", "id": ID}
            assert client.post("/research", data=form, headers={"Origin":"https://example.org"}).status_code == 403
            assert "Remove from Saved" in client.post("/research", data=form).text
            assert "SQZBX" in client.get("/saved").text
            assert "Sample Street" in client.get("/directory").text
            assert "SQZBX" in client.get("/history?q=Hot%20Springs").text
            version = str(detail(site)["event"]["updated"])
            corrected = "SQZBX announces a second test location"
            form.update(action="review", reason="Fixture only", kind="Expansion", stage="Announced",
                        organization="SQZBX", correction=corrected, version=version)
            assert corrected in client.post("/research", data=form).text
            assert corrected in client.get("/").text and corrected in client.get("/feed.xml").text
            assert client.post("/research", data=form).status_code == 400
            assert "Caught up through" in client.get("/changes").text
            assert client.post("/research", data={"action":"caught","upto":4}).status_code == 200
            assert "Undo caught up" in client.get("/changes").text
    finally:
        srv.shutdown()
        srv.server_close()
        thread.join()


def test_history_only_restore_after_expiration(site):
    setup_edition(site)
    action(site, "note", note="saved before expiry")
    saved = storage.backup(site)
    action(site, "remove")
    site.feeds[OUTLET] = rss(("New edition from a different brewery", "https://o.test/new", -480))
    now = NOW + timedelta(days=20)
    page = ingest.build(site, now)
    before = storage.capture(site)
    ops.restore(site, saved, False, now, history_only=True)
    assert not detail(site)["event"]["saved"]
    ops.restore(site, saved, True, now, history_only=True)
    assert detail(site)["event"]["saved"]
    assert storage.capture(site) == before
    assert history.view(site, "/event", {"id":page.top_lead.id})["event"]


def test_undo_steps_back_one_review_per_use(site):
    setup_edition(site)
    def undo():
        action(site, "undo", version=str(detail(site)["event"]["updated"]))
        return detail(site)["event"]["stage"]
    review(site, stage="Announced")
    review(site, stage="Pending")
    assert undo() == "Announced"
    assert undo() == "Unreviewed"
    with pytest.raises(ValueError, match="No review to undo"):
        undo()
    review(site, stage="Withdrawn")  # a review after undoing is itself undoable
    assert undo() == "Unreviewed"
