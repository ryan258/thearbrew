"""Brewery database (spec.md section 16)."""

import pytest

import brewdb

HEAD = "name,company,permit_types,address,city,zip,county,permit_number\n"
POLK = "POLK & PADDLE,S,SMALL BREWERY,1 Main St,Batesville,72501,Independence,10\n"
A = "A BREWING,A,SMALL BREWERY,2 Main St,Scranton,72863,Logan,20\n"
B = "B BREWING,B,SMALL BREWERY,3 Elm St,Scranton,72863,Logan,30\n"


@pytest.fixture
def root(tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "data/ar-breweries-2026-10.csv").write_text(HEAD + POLK + A + B)
    brewdb.sync(tmp_path)
    return tmp_path


@pytest.mark.parametrize("url, kind", [
    ("https://www.facebook.com/people/Polk-Paddle/61558720344340/", "facebook"),
    ("https://instagram.com/x", "instagram"), ("https://x.com/a", "x"), ("https://www.tiktok.com/@a", "tiktok"),
    ("https://youtu.be/a", "youtube"), ("https://untappd.com/a", "untappd"), ("https://fossilcovebrewing.com/", "website"),
    ("https://notfacebook.com/", "website"),
])
def test_kind(url, kind):
    assert brewdb.kind(url) == kind


def test_link_by_name_fragment(root):
    out = brewdb.link(root, "polk", "https://www.facebook.com/people/Polk-Paddle/61558720344340/#")
    assert "POLK & PADDLE" in out and "facebook" in out
    _, rows = brewdb.active(root)
    polk = next(r for r in rows if r["permit_number"] == "10")
    assert polk["links"] == [("facebook", "https://www.facebook.com/people/Polk-Paddle/61558720344340/")]


@pytest.mark.parametrize("name, url", [
    ("brewing", "https://a.test/"), ("nobody", "https://a.test/"), ("polk", "javascript:alert(1)"),
])
def test_link_refuses_ambiguous_unknown_or_unsafe(root, name, url):
    with pytest.raises(ValueError):
        brewdb.link(root, name, url)


def test_sync_keeps_links_and_retires_dropped_permits(root):
    brewdb.link(root, "polk", "https://a.test/")
    (root / "data/ar-breweries-2026-11.csv").write_text(HEAD + POLK.replace("1 Main St", "9 New St") + A)
    brewdb.sync(root)
    month, rows = brewdb.active(root)
    assert month == "2026-11"
    assert {r["permit_number"] for r in rows} == {"10", "20"}
    polk = next(r for r in rows if r["permit_number"] == "10")
    assert polk["address"] == "9 New St" and polk["links"] == [("website", "https://a.test/")]
    with brewdb.connect(root) as db:
        assert db.execute("select active from breweries where permit_number='30'").fetchone()[0] == 0


def test_seeds_research_once(tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "data/ar-breweries-2026-10.csv").write_text(HEAD + A)
    seed = tmp_path / "data/brewery-details.csv"
    seed.write_text("name,city,website,about,status,source,checked\nA BREWING,Scranton,https://a.test/,Taproom.,open,https://n.test/,2026-12-16\n")
    brewdb.sync(tmp_path)
    seed.write_text(seed.read_text().replace("Taproom.", "Changed."))
    brewdb.sync(tmp_path)
    _, [row] = brewdb.active(tmp_path)
    assert row["about"] == "Taproom." and row["links"] == [("website", "https://a.test/")]


def test_reading_without_a_database_creates_nothing(tmp_path):
    assert brewdb.active(tmp_path) == (None, [])
    assert not (tmp_path / "data").exists()


def test_database_is_rebuilt_from_its_text_export(tmp_path):
    import brewdb as b
    (tmp_path / "data").mkdir()
    (tmp_path / "data/ar-breweries-2026-10.csv").write_text(
        "name,company,permit_types,address,city,zip,county,permit_number\n"
        "Flyway,Flyway LLC,BREWERY,314 Maple,North Little Rock,72114,Pulaski,12345-01\n")
    b.sync(tmp_path)
    b.link(tmp_path, "flyway", "https://flyway.test/")
    before = b.active(tmp_path)
    assert "https://flyway.test/" in (tmp_path / "data/breweries.sql").read_text()
    b.path(tmp_path).unlink()
    assert b.active(tmp_path) == before
