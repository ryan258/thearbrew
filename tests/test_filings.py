"""ABC brewery filings on The Board (spec.md section 2.3)."""

import csv
import os
from datetime import UTC, datetime

import pytest

import yaml

import connectors as c
import filings
import ingest
from test_pipeline import NOW, OUTLET, rss, site  # noqa: F401

PDF = "https://www.dfa.arkansas.gov/wp-content/uploads/20261030ABC_WeeklyReports.pdf"
WRAPPED = """WEEK ENDING LIST FROM 10/26/2026 TO 10/30/2026
APPLICANT'S NAME      BUSINESS NAME         BUSINESS ADDRESS              COUNTY       TYPE OF APPLICATION/APP#/PERMIT TYPE
13.SOME PERSON        DOLLAR STORE #1                                     Benton       COM (48863)
                                            154 N MAIN STREET
                                                                                       RETAIL BEER OFF PREMISES
                                            Decatur,AR 72722

                      ORTHODOX FARMHOUSE
14.OTHER PERSON                                                           Washington   NEW (48864)
                      BREWERY
                                            15660 BALL ROAD
                                                                                       MICROBREWERY RESTAURANT, MICROBREWERY-
                                                                                       RESTAURANT WHOLESALE
                                            Elkins,AR 72727
"""


def test_wrapped_business_name_is_joined():
    store, brewery = c.applications(WRAPPED, PDF)
    assert brewery["organization"] == "ORTHODOX FARMHOUSE BREWERY"
    assert store["organization"] == "DOLLAR STORE #1"
    assert "PERSON" not in str(brewery)


def test_only_brewery_applications_become_entries():
    entry, = filings.weekly(c.applications(WRAPPED, PDF))
    assert entry["title"] == "Orthodox Farmhouse Brewery applies for a new microbrewery restaurant permit in Elkins"
    assert entry["impact"] == 3
    assert entry["link"] == c.ABC + "?application=48864"
    assert entry["document"].startswith(PDF + "#page=")
    assert entry["when"].date().isoformat() == "2026-10-30"


def test_other_codes_are_routine():
    row = dict(organization="SPA CITY BREWING", city="", county="Garland", document="1",
               detail="Garland County · REP · SMALL BREWERY", url=PDF + "#page=1", period="2026-10-23")
    entry, = filings.weekly([row])
    assert entry["title"] == "Spa City Brewing files a small brewery permit application (REP) in Garland County"
    assert entry["impact"] == 1


def test_upper_case_city_is_title_cased():
    row = dict(organization="BUBBA BREWS", city="BONNERDALE", county="HOT SPRING", document="7",
               detail="HOT SPRING County · NEW · SMALL BREWERY", url=PDF + "#page=1", period="2026-10-23")
    entry, = filings.weekly([row])
    assert entry["title"] == "Bubba Brews applies for a new small brewery permit in Bonnerdale"
    assert not ingest.needs_rewrite(entry["title"])
    row["city"] = ""
    assert filings.weekly([row]).__next__()["title"].endswith("in Hot Spring County")


def test_a_repeated_application_is_one_entry_at_its_first_listing(monkeypatch):
    older, newer = PDF.replace("1030", "1023"), PDF
    lists = {older: WRAPPED.replace("10/30/2026", "10/23/2026"), newer: WRAPPED}
    monkeypatch.setattr(c, "links", lambda index, pattern: [newer, older])  # newest first, as ABC lists them
    monkeypatch.setattr(c, "pdf", lambda url: lists[url])
    entry, = filings.fetch("/nonexistent")
    assert entry["document"].startswith(older) and entry["when"].date().isoformat() == "2026-10-23"


def test_an_unreadable_list_is_skipped_not_fatal(monkeypatch, caplog):
    bad = PDF.replace("1030", "1023")
    monkeypatch.setattr(c, "links", lambda index, pattern: [PDF, bad])
    monkeypatch.setattr(c, "pdf", lambda url: WRAPPED if url == PDF else "BUSINESS NAME\n9. (12345)")
    entry, = filings.fetch("/nonexistent")
    assert "48864" in entry["link"] and bad in caplog.text


def test_every_list_unreadable_fails_the_source(monkeypatch):
    monkeypatch.setattr(c, "links", lambda index, pattern: [PDF])
    monkeypatch.setattr(c, "pdf", lambda url: "BUSINESS NAME\n9. (12345)")
    with pytest.raises(ValueError):
        filings.fetch("/nonexistent")


def save(site, month, *rows):
    path = site / "data" / f"ar-breweries-{month}.csv"
    path.parent.mkdir(exist_ok=True)
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, ["name", "company", "permit_types", "address", "city", "zip", "county", "permit_number"])
        w.writeheader()
        for name, number in rows:
            w.writerow(dict(name=name, company=name, permit_types="SMALL BREWERY", address="", city="Rogers",
                            zip="", county="Benton", permit_number=number))


def test_monthly_list_changes(site):
    assert filings.monthly(site) == []
    save(site, "2026-10", ("OLD BARN BREWING", "1"), ("STAYING PUT", "2"))
    save(site, "2026-11", ("STAYING PUT", "2"), ("NEW HOPS CO", "3"))
    saved = datetime(2026, 12, 15, 9, tzinfo=UTC)
    os.utime(site / "data" / "ar-breweries-2026-11.csv", (saved.timestamp(),) * 2)
    entries = filings.monthly(site)
    assert {e["when"] for e in entries} == {saved}  # posted weeks after November ended
    titles = sorted(e["title"] for e in entries)
    assert titles == ["New Hops Co brewery permit appears on the state list (Rogers)",
                      "Old Barn Brewing brewery permit no longer on the state list (Rogers)"]


def test_filings_reach_the_board_without_the_model(site, monkeypatch):
    sources = yaml.safe_load((site / "config" / "sources.yaml").read_text())
    sources.insert(0, {"name": "ABC filings", "url": c.ABC, "kind": "filings", "tier": 1, "enabled": True})
    (site / "config" / "sources.yaml").write_text(yaml.safe_dump(sources))
    entry = dict(title="Spa City Brewing applies for a new small brewery permit in Hot Springs",
                 link=c.ABC + "?application=48827", document=PDF + "#page=2", summary="Garland County · NEW · SMALL BREWERY",
                 when=NOW.replace(hour=12), impact=3)
    monkeypatch.setattr(filings, "fetch", lambda root: [entry])
    site.feeds[OUTLET] = rss(("Rogers brewery opens taproom", "https://o.test/1", 1))
    payload = ingest.build(site, NOW)
    assert payload.top_lead.status == "reported"
    filed, = [s for s in payload.columns.board if s.status == "filing"]
    assert filed.headline == entry["title"] and filed.impact == 3
    assert [str(link.url) for link in filed.related_links] == [entry["document"]]
    assert entry["title"] not in site.model.sent_titles()
    assert "Filing" in (site / "public" / "index.html").read_text()
    assert len(ingest.build(site, NOW).columns.board) == 1  # carried, not rebuilt or duplicated
