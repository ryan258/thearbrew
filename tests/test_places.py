"""Map mode (spec.md section 14)."""

import pytest

import brewdb
import places
from test_pipeline import site  # noqa: F401  (fixture used by app)
from test_server import A, app  # noqa: F401


@pytest.mark.parametrize("headline, excerpt, expected", [
    ("Ol’Bart closed at Diamond Bear in North Little Rock", "", ["North Little Rock"]),
    ("Brewery moves from Little Rock to Hot Springs", "", ["Hot Springs", "Little Rock"]),
    ("Pine Bluff council approves Sunday sales", "Rogers objected", ["Pine Bluff"]),
    ("Beer and Carols fundraiser set", "The event is in Rogers.", ["Rogers"]),
    ("Benton County weighs a beer ordinance", "", []),
    ("Congress passes funding bill", "", []),
    ("Brewers hope for a better year", "", []),
    ("Ozark Beer Company releases a winter stout", "", []),
    ("Brewery opens in Ozark", "", ["Ozark"]),
])
def test_match(headline, excerpt, expected):
    assert places.match(headline, excerpt) == expected


def test_outlet_name_is_not_a_location():
    assert places.match("Beer tax rises", "Beer tax rises Hot Springs Sentinel Record", "Hot Springs Sentinel Record") == []


def test_map_route(app):
    page = app.get("/map").text
    assert 'id="bentonville"' in page and 'href="#bentonville"' in page and A[0] in page
    assert "Springdale" in page
    assert "<script" not in page.lower()


def test_map_without_edition(app):
    (app.root / "data/frontpage.json").write_text("{")
    r = app.get("/map")
    assert r.status_code == 200 and "No readable edition" in r.text


def test_breweries_layer(app):
    head = "name,company,permit_types,address,city,zip,county,permit_number\n"
    (app.root / "data/ar-breweries-2026-09.csv").write_text(head + "Old Brewing,Old,SMALL BREWERY,1 Old St,Mena,71953,Polk,1\n")
    (app.root / "data/ar-breweries-2026-10.csv").write_text(
        head + "<Scranton> Brewing,S,SMALL BREWERY,2 Main St,Scranton,72863,Logan,2\n"
             + "Lost Brewing,L,SMALL BREWERY,3 Elm St,Nowhereville,70000,Polk,3\n")
    brewdb.sync(app.root)
    page = app.get("/map").text
    assert 'id="scranton"' in page and "&lt;Scranton&gt; Brewing" in page and "2 Main St" in page
    assert "October 2026" in page and "does not confirm" in page
    assert "1 permit in a town not on the map" in page
    assert "Old Brewing" not in page


def test_map_without_brewery_file(app):
    assert 'id="layer"' not in app.get("/map").text


def test_brewery_details(app):
    (app.root / "data/ar-breweries-2026-10.csv").write_text(
        "name,company,permit_types,address,city,zip,county,permit_number\n"
        "A Brewing,A,SMALL BREWERY,2 Main St,Scranton,72863,Logan,2\n"
        "B Brewing,B,SMALL BREWERY,3 Elm St,Scranton,72863,Logan,3\n")
    (app.root / "data/brewery-details.csv").write_text(
        "name,city,website,about,status,source,checked\n"
        "A Brewing,Scranton,https://a.test/,Farm taproom.,open,https://news.test/a,2026-12-16\n"
        "B Brewing,Scranton,javascript:alert(1),<b>Pub</b>,closed,javascript:alert(2),2026-12-16\n")
    brewdb.sync(app.root)
    brewdb.link(app.root, "a brewing", "https://facebook.com/abrewing")
    page = app.get("/map").text
    assert 'href="https://facebook.com/abrewing"' in page and ">Facebook</a>" in page
    assert 'href="https://a.test/"' in page and "Farm taproom." in page and 'href="https://news.test/a"' in page
    assert "Reported closed" in page and "2026-12-16" in page
    assert "javascript:" not in page and "<b>Pub" not in page
