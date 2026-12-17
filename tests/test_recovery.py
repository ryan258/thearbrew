"""Offline trust, operator and recovery checks. Use only temporary state."""
import json
from datetime import timedelta
from types import SimpleNamespace

import pytest

import health
import ingest
import ops
import reader
import server
import storage
from test_pipeline import CITY, NOW, OUTLET, all_stories, rss, site  # noqa: F401

A = ("Sample taproom opens in Rogers", "https://o.test/a", 1)
B = ("Example brewery opens in Little Rock", "https://c.test/b", 2)


def edition(site):
    site.feeds.update({OUTLET: rss(A), CITY: rss(B)})
    return ingest.build(site, NOW)


def test_source_off_undo(site):
    story = edition(site).top_lead
    srv = SimpleNamespace(root=site, clock=lambda: NOW, say=lambda *args, **kw: None, start_build=lambda r: True)
    with reader.locked(site):
        server.vote(srv, story.id, "less")
        server.toggle_source(srv, story.source_name, False)
        server.undo(srv, reader.load_feedback(site)[0]["key"])
        assert not reader.load_feedback(site)
        assert story.id not in {s.id for s in ingest.load_state(site / "data/frontpage.json")}
        server.toggle_source(srv, story.source_name, True)
        assert story.id in {s.id for s in ingest.load_state(site / "data/frontpage.json")}


def test_bad_dates_and_links(site):
    p = edition(site)
    path = site / "data/seen.json"
    path.write_text(json.dumps({"bad": "2026-12-15", "valid": NOW.isoformat()}))
    assert ingest.load_seen(path, NOW - ingest.WINDOW) == {"valid": NOW}
    story = p.top_lead.model_dump(mode="json")
    story["related_links"] = [42]
    (site / "data/hidden.json").write_text(json.dumps({story["id"]: {"story": story, "reason": "less"}}))
    assert reader.load_hidden(site) == {}


def test_editorial(site):
    text = "Pine Bluff council considers Sunday sales resolution"
    assert ingest.new_facts(text.replace("considers", "approves"), text)
    assert ingest.new_facts(text.replace("Pine", "Rogers"), text)
    item = "Community fundraiser set for Dec. 10 in Rogers"
    site.feeds[OUTLET] = rss((text, "https://o.test/1", 1), (item, "https://o.test/2", 96))
    site.model.rules.update({text: dict(column="rules", impact=4, why_it_matters="Retailers gain another selling day"),
                             item: dict(column="on_tap")})
    p = ingest.build(site, NOW)
    assert p.top_lead.original_title == text
    assert p.top_lead.why_it_matters is None
    for file in ("index.html", "feed.xml"):
        doc = (site / "public" / file).read_text()
        assert "unconfirmed" in doc and "Past event" in doc and "Retailers gain" not in doc


@pytest.mark.parametrize("name", ["data/frontpage.json", "public/index.html", "public/feed.xml",
                                  "data/seen.json", storage.GOOD])
def test_fail_after_each_replace(site, monkeypatch, name):
    edition(site)
    before = storage.capture(site, storage.MANAGED)
    atomic = storage.atomic
    failed = False

    def fail_once(path, data):
        nonlocal failed
        atomic(path, data)
        if path == site / name and not failed:
            failed = True
            raise OSError("interrupted")

    monkeypatch.setattr(storage, "atomic", fail_once)
    with pytest.raises(OSError):
        ingest.build(site, NOW + timedelta(hours=1))
    assert before == storage.capture(site, storage.MANAGED)
    assert health.read(site)["state"] == "failed"


def test_reader_rollback_and_recovery(site, monkeypatch):
    p = edition(site)
    before = storage.capture(site, storage.MANAGED)
    with pytest.raises(OSError), reader.locked(site):
        reader.add_vote(site, p.top_lead, "less", NOW)
        reader.stash(site, [p.top_lead], "less")
        raise OSError()
    assert before == storage.capture(site, storage.MANAGED)
    storage.atomic(site / storage.JOURNAL, storage.pack(before))
    (site / "public/index.html").write_text("partial")
    with reader.locked(site, readonly=True):
        assert before == storage.capture(site, storage.MANAGED)
        assert not (site / storage.JOURNAL).exists()


def test_restore_and_preview(site):
    p = edition(site)
    saved = storage.backup(site)
    reader.add_vote(site, p.top_lead, "more", NOW)
    (site / "data/frontpage.json").write_text("{")
    ops.restore(site, "good", now=NOW)
    assert (site / "data/frontpage.json").read_text() == "{"
    ops.restore(site, "good", True, NOW)
    assert reader.load_feedback(site)
    assert len(ingest.load_state(site / "data/frontpage.json")) == 2
    ops.restore(site, saved, True, NOW)
    assert not reader.load_feedback(site)
    assert len(list((site / "data/backups").glob("*.json"))) == 3
    assert len(site.model.calls) == 1
    with pytest.raises(ValueError):
        ops.restore(site, "../.env", True, NOW)
    (site / "data/backups" / (saved + ".json")).write_text("{}")
    with pytest.raises(ValueError):
        ops.restore(site, saved, True, NOW)


def test_restore_failure_rolls_back(site):
    p = edition(site)
    saved = storage.backup(site)
    reader.add_vote(site, p.top_lead, "more", NOW)
    before = storage.capture(site, storage.MANAGED)
    with pytest.raises(ingest.BuildError):
        ops.restore(site, saved, True, NOW + timedelta(days=46))
    assert storage.capture(site, storage.MANAGED) == before


def test_usage_and_partial(site, monkeypatch):
    site.feeds[OUTLET] = rss(A)
    ingest.build(site, NOW)
    report = health.read(site)
    assert report["state"] == "partial" and report["calls"] == 1
    assert "cost unavailable" in health.usage(report)
    assert "0.012300" in health.usage(dict(report, costs=["0.0123"]))
    assert "Stale" in health.summary(report, NOW, NOW + timedelta(days=2))
    monkeypatch.setenv("ARB_MAX_CALLS", "0")
    with pytest.raises(ingest.BuildError):
        ingest.build(site, NOW, rerate=True)
    assert health.read(site)["limited"] and len(site.model.calls) == 1


def test_sample_and_first_run(site):
    srv = SimpleNamespace(root=site, clock=lambda: NOW, take_banner=lambda: (None, None))
    assert "/sample" in server.recovery_page(srv)
    page = server.sample_page(NOW)
    assert "fictional" in page and "/vote" not in page and not site.model.calls


def test_render_offline(site):
    edition(site)
    original = (site / "data/frontpage.json").read_bytes()
    ingest.rerender(site, NOW)
    assert (site / "data/frontpage.json").read_bytes() == original
    assert len(site.model.calls) == 1


def test_fake_provider_costs_and_rss_publisher(site, monkeypatch):
    # Exercise the actual request and response path without a network connection.
    import importlib.util
    spec = importlib.util.spec_from_file_location("wire_under_test", ingest.__file__)
    wire = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(wire)
    headline = "Sample brewery adds a second taproom"
    feed = rss((headline + " - Gazette", A[1], 1))
    wire.fetch_feed = lambda url: feed.replace(b"</item>", b"<source>Gazette</source></item>")
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-only-placeholder")

    def provider(url, **request):
        assert request["json"]["response_format"]["json_schema"]["strict"]
        result = dict(id=wire.url_id(A[1]), relevant=True, personal=False, column="board",
                      impact=3, status="reported", headline=None, why_it_matters=None, cluster_with=None)
        body = json.dumps({"classifications": [result]})
        return SimpleNamespace(is_error=False, json=lambda: {
            "usage": {"cost": 0.004}, "choices": [{"message": {"content": body}}]})

    monkeypatch.setattr(wire.httpx, "post", provider)
    wire.build(site, NOW)
    assert "0.004000" in health.usage(health.read(site))
    assert "Gazette (reported)" in (site / "public/feed.xml").read_text()
    assert "test-only-placeholder" not in (site / "data/health.json").read_text()


def test_failed_feed_remembers_last_success(site):
    edition(site)
    site.feeds.pop(CITY)
    ingest.build(site, NOW + timedelta(hours=1))
    report = health.read(site)
    assert report["state"] == "partial"
    assert report["sources"][1]["last_success"] == NOW.isoformat()
    assert report["calls"] == 0
    (site / "data/health.json").write_text('{"sources":[]}')
    assert health.read(site) == {}


def test_partial_without_answers_keeps_last_good(site, monkeypatch):
    edition(site)
    before = storage.capture(site, storage.MANAGED)
    monkeypatch.setattr(ingest, "ask_model", lambda *args, **kwargs: [])
    with pytest.raises(ingest.BuildError):
        ingest.build(site, NOW, rerate=True)
    assert storage.capture(site, storage.MANAGED) == before
    assert health.read(site)["unanswered"] == 2


def _brewery(site):
    import brewdb
    (site / "data/ar-breweries-2026-10.csv").write_text(
        "name,company,permit_types,address,city,zip,county,permit_number\n"
        "POLK,S,SMALL BREWERY,1 Main St,Batesville,72501,Independence,10\n")
    brewdb.sync(site)
    brewdb.link(site, "polk", "https://kept.test/")
    return brewdb


def _links(brewdb, site):
    return [url for _, url in brewdb.active(site)[1][0]["links"]]


def test_backup_restores_brewery_links(site, capsys):
    edition(site)
    brewdb = _brewery(site)
    saved = storage.backup(site)
    brewdb.link(site, "polk", "https://later.test/")
    ops.restore(site, saved, now=NOW)
    assert "replaces breweries" in capsys.readouterr().out
    assert len(_links(brewdb, site)) == 2  # preview changes nothing
    ops.restore(site, saved, True, NOW)
    assert _links(brewdb, site) == ["https://kept.test/"]


def test_older_backup_and_good_leave_breweries_alone(site):
    edition(site)
    saved = storage.backup(site)
    brewdb = _brewery(site)
    ops.restore(site, saved, True, NOW)
    ops.restore(site, "good", True, NOW)
    assert _links(brewdb, site) == ["https://kept.test/"]


def test_failed_restore_leaves_breweries_alone(site):
    edition(site)
    brewdb = _brewery(site)
    saved = storage.backup(site)
    brewdb.link(site, "polk", "https://later.test/")
    with pytest.raises(Exception):
        ops.restore(site, saved, True, NOW + timedelta(days=46))
    assert len(_links(brewdb, site)) == 2


def test_damaged_brewery_snapshot_is_refused(site):
    edition(site)
    brewdb = _brewery(site)
    files = storage.capture(site)
    files[storage.BREWERIES] = b"not a database"
    name = "20261216T000000000000Z"
    storage.atomic(site / "data/backups" / (name + ".json"), storage.pack(files))
    with pytest.raises(Exception):
        ops.restore(site, name, now=NOW)
    assert _links(brewdb, site) == ["https://kept.test/"]


def test_backup_and_history_only_restore_survive_an_unreadable_edition(site, monkeypatch, capsys):
    edition(site)
    (site / "data/frontpage.json").write_text("{ damaged")
    monkeypatch.setattr("sys.argv", ["ops", "backup"])
    assert ops.main(site) == 0
    assert "edition is unreadable" in capsys.readouterr().out
    saved = max((site / "data/backups").glob("*.json")).stem
    ops.restore(site, saved, apply=True, now=NOW, history_only=True)
    assert (site / "data/history.sqlite3").exists()
    assert (site / "data/frontpage.json").read_text() == "{ damaged"


# --- Automatic daily backups (spec.md section 8) ---------------------------


def _autos(folder):
    return sorted(p.name for p in folder.glob("*-auto.json"))


def test_auto_backup_once_a_day_keeps_30_and_spares_manual(site):
    edition(site)
    manual = storage.backup(site)
    for day in range(35):
        ops.auto_backup(site, NOW - timedelta(days=40 - day))
    ops.auto_backup(site, NOW - timedelta(days=6) + timedelta(minutes=5))  # same day again
    folder = site / "data/backups"
    assert len(_autos(folder)) == 30
    assert (folder / f"{manual}.json").exists()


def test_auto_backup_copies_off_disk_and_can_be_restored(site, tmp_path_factory):
    edition(site)
    away = tmp_path_factory.mktemp("away")
    ops.auto_backup(site, NOW, str(away))
    name, = _autos(away)
    assert (away / name).read_bytes() == (site / "data/backups" / name).read_bytes()
    ops.restore(site, name.removesuffix(".json"))  # preview accepts the automatic ID


def test_missing_backup_folder_is_reported_not_created(site, tmp_path):
    edition(site)
    missing = tmp_path / "unplugged-drive"
    with pytest.raises(OSError):
        ops.auto_backup(site, NOW, str(missing))
    assert not missing.exists()
    assert len(_autos(site / "data/backups")) == 1  # the local copy was still taken


def test_off_disk_copy_catches_up_when_the_drive_returns(site, tmp_path_factory):
    edition(site)
    ops.auto_backup(site, NOW)
    away = tmp_path_factory.mktemp("away")
    ops.auto_backup(site, NOW + timedelta(minutes=5), str(away))
    assert _autos(away) == _autos(site / "data/backups")


def test_damaged_history_takes_no_automatic_snapshot(site):
    edition(site)
    (site / "data/history.sqlite3").write_bytes(b"damaged")
    with pytest.raises(Exception):
        ops.auto_backup(site, NOW)
    assert not _autos(site / "data/backups")
