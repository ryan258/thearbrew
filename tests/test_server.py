"""Local server and Settings page (spec.md section 7.5)."""

import html
import re
import socket
import threading

import httpx
import pytest

import ingest
import reader
import server
from test_pipeline import NOW, OUTLET, rss, site  # noqa: F401  (site is a fixture)

A = ("Walmart moves headquarters staff to Bentonville campus", "https://o.test/a", 1)
B = ("Tyson buys Springdale poultry plant", "https://o.test/b", 1)

VOTE = {"key": "abc123abc123", "id": "0" * 16, "vote": "less", "headline": "Walmart opens new campus",
        "source_name": "Outlet", "at": "2026-12-12T18:00:00+00:00"}


def test_settings_page_renders():
    page = server.render_settings(
        interests="Commercial real estate",
        sources=[{"name": "Outlet", "on": True}, {"name": "City Hall", "on": False}],
        votes=[VOTE],
        running=False,
        updated="Sat Dec 12, 12:00 PM CST",
        last_result=None,
        flash="Hidden: <b>x</b>",
        profile={"interests": "Commercial real estate", "more_like": [], "less_like": [{"headline": VOTE["headline"], "source": "Outlet"}]},
    )
    assert 'name="text"' in page and "Commercial real estate" in page
    assert "Outlet" in page and "City Hall" in page
    assert 'action="/undo"' in page and 'value="abc123abc123"' in page
    assert "&lt;b&gt;x&lt;/b&gt;" in page and "<b>x</b>" not in page
    assert "What the model is told about you" in page
    taps, told = page.split("What the model is told about you")
    assert "Walmart opens new campus" in taps and "Walmart opens new campus" in told
    assert "Re-rate 45 days" in page and "Charges vary" in page
    assert "<script" not in page.lower()


@pytest.fixture
def app(site):
    site.feeds[OUTLET] = rss(A, B)
    site.model.rules.update({A[0]: {"impact": 5}})
    ingest.build(site, NOW)
    srv = server.make_server(site, port=0)
    srv.clock = lambda: NOW
    srv.started = []
    srv.start_build = lambda rerate: srv.started.append(rerate) or True
    threading.Thread(target=srv.serve_forever, args=(0.05,), daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    c = httpx.Client(base_url=base, headers={"Origin": base}, follow_redirects=False)
    c.srv, c.root = srv, site
    yield c
    srv.shutdown()
    srv.server_close()


def story_id(c, headline):
    return next(s.id for s in ingest.load_state(c.root / "data" / "frontpage.json") if s.headline == headline)


def feedback(c):
    return reader.load_feedback(c.root)


def test_less_hides_and_undo_restores(app):
    r = app.post("/vote", data={"id": story_id(app, B[0]), "v": "less"})
    assert r.status_code == 303 and r.headers["location"] == f"/#s{story_id(app, A[0])}"  # stay in place
    page = app.get("/").text
    assert f'>{B[0]}</a>' not in page
    assert f'Hidden: "{B[0]}"' in html.unescape(page)
    [rec] = feedback(app)
    assert f'value="{rec["key"]}"' in page  # the banner's Undo button
    app.post("/undo", data={"key": rec["key"], "back": "/"})
    page = app.get("/").text
    assert f'>{B[0]}</a>' in page and "Restored" in page
    assert feedback(app) == []
    assert "Restored" not in app.get("/").text  # the banner shows once


def test_more_records_vote_only(app):
    app.post("/vote", data={"id": story_id(app, B[0]), "v": "more"})
    assert [r["vote"] for r in feedback(app)] == ["more"]
    page = app.get("/").text
    assert f'>{B[0]}</a>' in page and "Noted: more like" in page


def test_stale_vote_and_double_undo(app):
    app.post("/vote", data={"id": "f" * 16, "v": "less"})
    assert "Already hidden or gone" in app.get("/").text
    assert feedback(app) == []
    app.post("/undo", data={"key": "nope", "back": "/"})
    assert "Nothing to undo" in app.get("/").text


def test_undo_refused_while_page_unreadable(app):
    hidden = story_id(app, B[0])
    app.post("/vote", data={"id": hidden, "v": "less"})
    [rec] = feedback(app)
    app.get("/")  # take the Hidden banner
    (app.root / "data" / "frontpage.json").write_text("{")
    app.post("/undo", data={"key": rec["key"], "back": "/"})
    assert "Can't undo right now" in html.unescape(app.get("/").text)
    assert feedback(app) == [rec] and hidden in reader.load_hidden(app.root)  # nothing lost


def test_failed_action_shows_banner(app, monkeypatch):
    monkeypatch.setattr(server, "vote", lambda *a: 1 / 0)
    r = app.post("/vote", data={"id": story_id(app, B[0]), "v": "less"})
    assert r.status_code == 303
    assert "Something went wrong" in app.get("/").text


def test_cross_site_post_forbidden(app):
    r = app.post("/vote", data={"id": story_id(app, B[0]), "v": "less"}, headers={"Origin": "https://evil.test"})
    assert r.status_code == 403
    r = app.post("/vote", data={"id": story_id(app, B[0]), "v": "less"}, headers={"Origin": ""})
    assert r.status_code == 403
    assert not (app.root / "data" / "feedback.json").exists()


def test_last_reported_story_refused(app):
    app.post("/vote", data={"id": story_id(app, B[0]), "v": "less"})
    app.get("/")
    app.post("/vote", data={"id": story_id(app, A[0]), "v": "less"})
    page = app.get("/").text
    assert "Can't hide the last reported story" in html.unescape(page)
    assert f'>{A[0]}</a>' in page
    assert [r["headline"] for r in feedback(app)] == [B[0]]


def test_source_off_refused_when_it_holds_every_lead(app):
    app.post("/source", data={"name": "Outlet", "on": "0"})
    page = app.get("/settings").text
    assert "Can't turn off Outlet" in html.unescape(page)
    assert reader.load_me(app.root)["sources"] == {}
    assert reader.load_hidden(app.root) == {}


def test_source_off_and_on_with_other_stories(app, site):
    other = ingest.TopLead(id="1" * 16, headline="Rogers approves new hotel downtown", url="https://c.test/h",
                           source_name="City Hall", published_at=NOW, column="rules", impact=4)
    with reader.locked(site):
        ingest.reassemble(site, NOW, restore=[other])
    app.post("/source", data={"name": "Outlet", "on": "0"})
    assert reader.load_me(site)["sources"] == {"Outlet": False}
    page = app.get("/").text
    assert A[0] not in page and B[0] not in page and other.headline in page
    assert "Outlet" not in re.search(r"<p>Sources: (.*?)</p>", page)[1]  # footer agrees at once
    app.post("/source", data={"name": "Outlet", "on": "1"})
    page = app.get("/").text
    assert A[0] in page and B[0] in page
    assert app.srv.started == [False]


def test_unknown_source_ignored(app):
    app.post("/source", data={"name": "Not A Source", "on": "0"})
    assert reader.load_me(app.root)["sources"] == {}


def test_interests_saved(app):
    r = app.post("/interests", data={"text": "  Commercial real estate in Rogers  "})
    assert r.headers["location"] == "/settings"
    assert reader.load_me(app.root)["interests"] == "Commercial real estate in Rogers"
    assert "Saved" in app.get("/settings").text


def test_rerate_once_at_a_time(app):
    app.srv.start_build = server.Server.start_build.__get__(app.srv)
    app.srv.proc = type("P", (), {"poll": lambda self: None})()  # a build still running
    app.post("/rerate")
    assert "A build is already running" in app.get("/settings").text


def test_static_files_and_404(app):
    assert app.get("/feed.xml").status_code == 200
    assert app.get("/../config/sources.yaml").status_code == 404
    assert app.get("/nope").status_code == 404


def test_more_and_undo_land_on_the_story(app):
    sid = story_id(app, B[0])
    assert app.post("/vote", data={"id": sid, "v": "more"}).headers["location"] == f"/#s{sid}"
    [rec] = feedback(app)
    assert app.post("/undo", data={"key": rec["key"], "back": "/"}).headers["location"] == f"/#s{sid}"


def test_banner_stays_in_view(app):
    app.post("/vote", data={"id": story_id(app, B[0]), "v": "more"})
    assert "position:fixed" in app.get("/").text


def test_idle_connection_does_not_block(app):
    host, port = app.srv.server_address
    idle = socket.create_connection((host, port))  # a browser preconnect that sends nothing
    try:
        assert httpx.get(f"http://{host}:{port}/settings", timeout=2).status_code == 200
    finally:
        idle.close()


@pytest.mark.parametrize("host", ["evil.example", "evil.example:{port}", "localhost.evil.example:{port}", "127.0.0.1:1"])
def test_foreign_host_refused(app, host):
    headers = {"Host": host.format(port=app.srv.server_address[1])}
    for path in ("/", "/settings", "/history", "/business", "/week.txt", "/sample"):
        assert app.get(path, headers=headers).status_code == 403, path
    r = app.post("/vote", data={"id": story_id(app, B[0]), "v": "more"}, headers=headers)
    assert r.status_code == 403
    assert not (app.root / "data" / "feedback.json").exists()


def test_localhost_host_allowed(app):
    assert app.get("/", headers={"Host": f"localhost:{app.srv.server_address[1]}"}).status_code == 200


def test_web_builds_run_the_full_refresh(app, monkeypatch):
    started = []
    monkeypatch.setattr(server.subprocess, "Popen", lambda args, **kw: started.append(args) or type("P", (), {"poll": lambda s: 0})())
    srv = server.Server.__new__(server.Server)
    srv.root, srv.proc = app.root, None
    assert srv.start_build(True)
    assert started[0][-2:] == [str(server.Path(server.__file__).with_name("refresh.sh")), "--rerate"]


def test_pages_cannot_be_framed(app):
    r = app.get("/settings")
    assert r.headers["x-frame-options"] == "DENY"
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
