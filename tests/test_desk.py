"""Phase 4 uses synthetic records and a temporary SQLite archive."""
import threading
from datetime import timedelta

import httpx
import pytest

import desk
import history
import ingest
import ops
import reader
import server
import storage
from test_history import A, C, ID, action, detail, review, setup_edition
from test_pipeline import NOW, OUTLET, rss, site  # noqa: F401

OTHER = ingest.url_id("https://o.test/m")
TODAY = "2026-12-12"
PLAN = dict(id=ID, category="Sales prospect", reason="Local prospect", step="Verify opening",
            account="Private target", due=TODAY)


def get(root, path="/desk", **filters):
    return desk.view(root, path, filters, NOW)


def post(root, op, **form):
    with reader.locked(root):
        return desk.act(root, dict(action=op, **form), NOW)


def render(root, path, **filters):
    name = "weekly.txt.j2" if path == "/week.txt" else "desk.html.j2"
    return server.ENV.get_template(name).render(**get(root, path, **filters))


def test_footprint_dates_site_identity_and_duplicate(site):
    setup_edition(site)
    assert not get(site)["movement"][1]["Openings and expansions"][1]
    review(site, stage="Operating", evidence=A[1], occurred="2026-12-06", county="Garland")
    review(site, OTHER, organization="sqzbx", kind="Opening", stage="Operating", evidence=C[1],
           city="Hot Springs", site="Sample Street", occurred=TODAY, county="Garland")
    selected = get(site, place="garland")["movement"][1]["Openings and expansions"][1]
    assert len(selected) == 1 and len(next(iter(selected.values()))) == 2
    assert "1 selected" in render(site, "/footprint")
    review(site, OTHER, parent=ID)
    assert len(get(site)["events"]) == 1
    review(site, occurred="2026-12-05")
    previous, current = get(site)["movement"][1]["Openings and expansions"]
    assert len(previous) == 1 and not current
    review(site, occurred="", kind="Closure", stage="Closed")
    assert get(site)["movement"][2]
    with pytest.raises(ValueError):
        get(site, start=TODAY, end="2026-12-11")


def test_rules_and_deadline_independent_of_snooze(site):
    setup_edition(site)
    review(site, kind="Rule", stage="Pending", document="Test 10", jurisdiction="Test County",
           procedure="Resolution", activity="Sunday sales", deadline=TODAY,
           next_check="Locate text", official="https://city.test/order")
    post(site, "plan", **PLAN)
    post(site, "snooze", id=ID, version="1")
    ctx = get(site, place="test county")
    assert not ctx["due"] and ctx["deadlines"][0]["document"] == "Test 10"
    page = render(site, "/rules")
    assert "Effective date unconfirmed" in page and "Resolution" in page
    assert "https://city.test/order" in page
    with pytest.raises(ValueError):
        review(site, official="javascript:alert(1)")
    action(site, "undo", version=str(detail(site)["event"]["updated"]))
    assert not get(site)["rules"]


def test_distribution_scope_and_dates(site):
    setup_edition(site)
    review(site, kind="Distribution", stage="Confirmed", brands="Test lager",
           territory="One county", distributor="Fixture Wholesale", channel="On premise")
    assert get(site)["distribution"][0]["territory_state"] == "Needs verification"
    review(site, starts="2026-12-13", evidence=A[1])
    assert "Upcoming" in render(site, "/distribution")
    review(site, starts="2026-12-01", ends=TODAY)
    assert get(site, channel="on premise")["distribution"][0]["territory_state"] == "Current"
    assert not get(site, channel="off premise")["distribution"]
    assert "Exclusivity unknown" in render(site, "/distribution")
    review(site, ends="2026-12-11")
    assert get(site)["distribution"][0]["territory_state"] == "Ended"
    with pytest.raises(ValueError):
        review(site, ends="2026-11-30")


def test_watch_new_evidence_remove_restore(site):
    setup_edition(site)
    post(site, "watch", value="second test")
    assert not get(site)["watched"]
    site.feeds[OUTLET] = rss(("SQZBX opens second test site", A[1], 1))
    ingest.build(site, NOW + timedelta(hours=1))
    assert get(site)["watched"][0]["id"] == ID
    wid = next(iter(get(site)["watches"]))
    post(site, "unwatch", watch_id=wid)
    assert not get(site)["watched"]
    post(site, "reinstate", watch_id=wid)
    post(site, "watch", mode="event", id=ID)
    assert len(get(site)["watched"][0]["matches"]) == 2
    assert "Following event" in render(site, "/watch")


def test_queue_resume_backup_and_privacy(site):
    setup_edition(site)
    post(site, "plan", **PLAN)
    assert get(site, q="private target")["due"][0]["id"] == ID
    assert get(site)["resume"]["id"] == ID
    with pytest.raises(ValueError):
        post(site, "plan", **PLAN)
    snapshot = storage.backup(site)
    post(site, "done", id=ID, version="1", outcome="Verified")
    assert not get(site)["pending"]
    assert "Verified" in render(site, "/opportunities")
    post(site, "reopen", id=ID, version="2")
    assert get(site)["due"]
    ops.restore(site, snapshot, True, NOW, history_only=True)
    assert get(site)["due"][0]["version"] == 1
    ingest.build(site, NOW, rerate=True)
    for path in ("public/index.html", "public/feed.xml", "data/frontpage.json"):
        assert "Private target" not in (site / path).read_text()
    assert "Private target" not in str(site.model.calls)


def test_brief_local_dates_cursor_and_notes(site):
    setup_edition(site)
    action(site, "note", note="Secret reader text")
    post(site, "plan", **PLAN)
    review(site, correction="Corrected fictional expansion in Hot Springs", evidence=A[1],
           stage="Operating", occurred=TODAY)
    before = (site / history.DB).read_bytes()
    for path in desk.PATHS:
        page = render(site, path)
        assert "Secret reader text" not in page and "<script" not in page
    brief = render(site, "/week.txt")
    assert "Corrected fictional" in brief and A[1] in brief and "Verify opening" in brief
    assert "Openings and expansions · 1" in brief
    assert get(site, end="2026-12-11")["week"] == []
    assert desk.day("2026-12-13T01:00:00Z").isoformat() == TODAY
    assert (site / history.DB).read_bytes() == before


def test_routes_and_forms(site):
    setup_edition(site)
    srv = server.make_server(site, port=0)
    srv.clock = lambda: NOW
    thread = threading.Thread(target=srv.serve_forever, args=(0.03,), daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        with httpx.Client(base_url=base, headers={"Origin":base}, follow_redirects=True) as client:
            assert "Decision desk" in client.get("/").text
            assert "Plan follow-up" in client.get("/event?id="+ID).text
            assert 'id="plan"' in client.get("/opportunities?id="+ID).text
            form = dict(PLAN, action="plan")
            assert client.post("/decision", data=form, headers={"Origin":"https://example.org"}).status_code == 403
            assert "Verify opening" in client.post("/decision", data=form).text
            assert "Verify opening" in client.get("/desk").text
            assert "Follow event" in client.get("/week").text
            download = client.get("/week.txt")
            assert "attachment" in download.headers["Content-Disposition"]
            assert "Verify opening" in download.text
            assert "Follow" in client.post("/decision", data={"action":"watch","mode":"event","id":ID}).text
    finally:
        srv.shutdown()
        srv.server_close()
        thread.join()


def test_quick_check_and_expired_snooze(site):
    setup_edition(site)
    post(site, "quick", id=ID)
    assert get(site)["pending"][0]["due"] == "2026-12-13"
    post(site, "snooze", id=ID, version="1")
    future = desk.view(site, "/desk", {}, NOW + timedelta(days=8))
    assert future["due"][0]["status"] == "Open"
    assert "Verify the development" in server.ENV.get_template("desk.html.j2").render(**future)
    with pytest.raises(ValueError):
        post(site, "quick", id=ID)


@pytest.mark.parametrize("term,text,hit", [
    ("IPA", "municipal election set for march", False),
    ("ale", "wholesale beer tax bill", False),
    ("IPA", "brewery releases a winter ipa.", True),
    ("hot springs", "taproom opens in hot springs, officials say", True),
    ("Stone's Throw", "stone's throw adds a patio", True),
])
def test_watch_matches_whole_words(term, text, hit):
    item = dict(source_text=text, family=[])
    assert bool(desk.reason(dict(mode="term", value=term), item)) is hit
    assert bool(desk.reason(dict(mode="term", value=term), dict(source_text="", family=[], organization=text))) is hit
