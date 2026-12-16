"""Offline Phase 6 tests with local SQLite archives."""
from datetime import date, timedelta

import pytest

import backfill
import connectors as c
import history
import insights as i
import ops
import research as r
import storage
from test_pipeline import NOW, site  # noqa: F401
from test_server import app  # noqa: F401

URL = "https://example.org/abc.pdf"


def seed(root, source, rows):
    with history.database(root, write=True) as db:
        batch = r.load(db, source)
        r.stage(batch, source, rows, NOW.isoformat())
        r.save(db, source, batch)


def lead(key, county="Benton", day="2026-11-20"):
    return c.lead(key, "Example", "COM", URL, day, county=county, document=key,
                  organization="Example Brewery", city="Rogers")


def test_backfill(tmp_path, monkeypatch):
    (tmp_path/"data").mkdir()
    seed(tmp_path, "applications", [lead("1")])
    with history.database(tmp_path, write=True) as db:
        batch = r.load(db, "applications")
        existing = next(iter(batch["records"].values()))
        existing["status"] = "accepted"
        batch.update(error="prior failure")
        r.save(db, "applications", batch)
    monkeypatch.setattr(c, "links", lambda *a: ["current", "old", "bad"])
    calls = []
    def fetch(source, url):
        calls.append(url)
        if url == "bad":
            raise ValueError
        return [lead("1", "Other"), lead("2")]
    monkeypatch.setattr(backfill, "parse", fetch)
    before = (tmp_path/history.DB).read_bytes()
    backfill.run(tmp_path, "applications", preview=True)
    assert not calls and before == (tmp_path/history.DB).read_bytes()
    assert backfill.run(tmp_path, "applications", limit=2)
    assert not backfill.run(tmp_path, "applications")
    assert calls == ["old", "bad"]
    with history.database(tmp_path) as db:
        result = r.load(db, "applications")
        assert result["count"] == 1 and result["success"] == NOW.isoformat() and result["error"] == "prior failure"
        assert len(result["records"]) == 2 and existing in result["records"].values()
        assert not history.roots(db)
    monkeypatch.setattr(backfill, "parse", lambda *a: [lead("3")])
    assert not backfill.run(tmp_path, "applications", retry=True)
    assert i.view(tmp_path, "/alerts", {}, NOW)["failures"] == 0
    r.act(tmp_path, dict(action="pause", source="applications"), NOW)
    monkeypatch.setattr(c, "links", lambda *a: pytest.fail("paused"))
    backfill.run(tmp_path, "applications")
    (tmp_path/history.PAUSE).touch()
    with pytest.raises(ValueError):
        backfill.run(tmp_path, "changes")


def test_archive_layout(monkeypatch):
    text = """WEEK ENDING LIST FROM 11/16/2026 TO 11/20/2026
APPLICANT'S NAME    BUSINESS NAME       BUSINESS ADDRESS     COUNTY       TYPE OF APPLICATION/APP#/PERMIT TYPE
1. PERSONAL NAME    TEST CO                                  Benton       REP (49046)
"""
    monkeypatch.setattr(c, "pdf", lambda url: text+"\f"+text+" "*74+"BEER")
    row, = backfill.parse("applications", URL)
    assert row["url"].endswith("#page=2") and "PERSONAL" not in str(row)
    monkeypatch.setattr(c, "pdf", lambda url: text+"\f"+text.replace("TEST CO", "OTHER CO"))
    with pytest.raises(ValueError):
        backfill.parse("applications", URL)
    monkeypatch.setattr(c, "pdf", lambda url: "00278-01    OLD    NEW    Change of TradeName    11/18/2026")
    assert len(backfill.parse("changes", URL)) == 1


def test_alerts():
    day = NOW.astimezone(r.CENTRAL).date()
    batch = dict(success=(NOW-timedelta(days=7)).isoformat())
    assert not i.health("applications", batch, day-timedelta(days=14), day)["flags"]
    flags = i.health("applications", batch, day-timedelta(days=14), day+timedelta(days=1))["flags"]
    assert flags == ["Check overdue", "Old reporting period"]
    assert len(i.health("counts", dict(paused=True, error="failure"), None, day)["flags"]) == 3


@pytest.mark.parametrize("first,last,gap", [("2023","2025","2024"), ("2025-Q4","2026-Q2","2026-Q1"),
                                           ("2025-12","2026-02","2026-01")])
def test_trends(first,last,gap):
    rows = [c.measure("Volume", first, 0, URL), c.measure("Volume", last, None, URL)]
    chart, = i.trends(rows)
    a, b, d = chart["points"]
    assert a["value"] == "0" and b["period"] == gap and not b["url"]
    assert d["url"] and d["value"] is None


def test_counties(tmp_path):
    (tmp_path/"data").mkdir()
    seed(tmp_path, "applications", [lead("1"), lead("2", ""), lead("3", "Out of State")])
    seed(tmp_path, "changes", [lead("4",day="2026-10-03")])
    ctx = i.view(tmp_path,"/coverage",dict(month="2026-11", county="Benton"), NOW)
    assert len(ctx["records"]) == 1
    assert set(dict(ctx["counts"])) == {"Benton", "Unknown", "Out of State"}
    assert dict(ctx["counts"])["Benton"]["changes"] == 0


def test_routes_and_review(app):
    seed(app.root, "applications", [lead("111")])
    seed(app.root, "breweries", [lead("222") | dict(organization="Example Brewing LLC")])
    with history.database(app.root, write=True) as db:
        r.save(db, "private", dict(current=[dict(sku="PrivateSKU")]))
    before = (app.root/history.DB).read_bytes()
    for path in i.PATHS:
        response = app.get(path)
        assert response.status_code == 200 and "PrivateSKU" not in response.text and "Check history status" not in response.text
    assert before == (app.root/history.DB).read_bytes()
    def pair():
        return i.view(app.root, "/matches", {}, NOW)
    item, = pair()["pending"]
    form = dict(action="same", key=item["key"], version=item["version"])
    assert app.post("/identity",data=form,headers={"Origin":"https://example.org"}).status_code == 403
    assert app.post("/identity",data=form).status_code == 303
    assert app.post("/identity",data=form).status_code == 400
    saved = storage.backup(app.root)
    resolved, = pair()["resolved"]
    assert app.post("/identity",data=form | dict(action="pending", version=resolved["version"])).status_code == 303
    assert len(pair()["pending"]) == 1
    ops.restore(app.root, saved, apply=True, history_only=True)
    assert pair()["resolved"][0]["status"] == "same"
    seed(app.root, "applications", [lead("111") | dict(city="Bentonville")])
    assert pair()["pending"][0]["audit"]
    assert not app.srv.started
