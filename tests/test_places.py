"""Map mode (spec.md section 14)."""

import pytest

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
