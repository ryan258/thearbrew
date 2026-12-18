"""Monthly brewery permit check (spec.md section 15)."""

import io
import zipfile
from xml.sax.saxutils import escape

import pytest

import brews

HEAD = ["Permit Number", "Permit Suffix", "Company", "Alias", "Permit Type", "Phone",
        "Primary Owner Name", "Business Physical Address", "City", "Zip", "County"]


def book(*businesses):
    rows = [HEAD] + [[n, "1", name + " LLC", name, kind, "5015550100", "PRIVATE PERSON", "1 Main St", "Rogers", "72756", "Benton"]
                     for n, name, kind in businesses]
    strings, sheet = [], []
    for i, row in enumerate(rows, 1):
        cells = []
        for col, value in zip("ABCDEFGHIJK", row):
            cells.append(f'<c r="{col}{i}" t="s"><v>{len(strings)}</v></c>')
            strings.append(f"<si><t>{escape(value)}</t></si>")
        sheet.append(f"<row>{''.join(cells)}</row>")
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("xl/sharedStrings.xml", f"<sst>{''.join(strings)}</sst>")
        z.writestr("xl/worksheets/sheet1.xml", f"<worksheet><sheetData>{''.join(sheet)}</sheetData></worksheet>")
    return out.getvalue()


BREW = "SMALL BREWERY-Active(00001-01)"


@pytest.fixture
def check(tmp_path, monkeypatch):
    (tmp_path / "data").mkdir()

    def run(month, data):
        url = f"https://www.dfa.arkansas.gov/wp-content/uploads/FullPermit{month}.xlsx"
        monkeypatch.setattr(brews.connectors, "links", lambda *a: [url])
        monkeypatch.setattr(brews.connectors, "fetch", lambda u: data)
        return brews.run(tmp_path)

    run.data = tmp_path / "data"
    return run


def test_extract_keeps_active_breweries_without_personal_fields():
    rows = brews.extract(book(("1", "Alpha", BREW), ("2", "Liquor Barn", "RETAIL LIQUOR-Active(00002-01)"),
                              ("3", "Dormant", "SMALL BREWERY-Inactive(00003-01)")))
    assert [r["name"] for r in rows] == ["Alpha"]
    assert rows[0]["permit_types"] == "SMALL BREWERY"
    assert "PRIVATE PERSON" not in str(rows) and "5015550100" not in str(rows)


def test_baseline_then_diff(check):
    assert "First list saved" in check("202610", book(("1", "Alpha", BREW), ("2", "Bravo", BREW)))
    out = check("202611", book(("1", "Alpha Renamed", BREW), ("3", "Charlie", BREW)))
    assert "1 new, 1 gone, 1 changed" in out
    assert "+ Charlie" in out and "- Bravo" in out and "Alpha -> Alpha Renamed" in out
    assert (check.data / "ar-breweries-2026-11.csv").exists()


def test_no_newer_list_repeats_without_downloading(check, monkeypatch):
    check("202610", book(("1", "Alpha", BREW)))
    check("202611", book(("1", "Alpha", BREW), ("2", "Bravo", BREW)))
    out = check("202611", b"not downloaded")
    assert "No newer list" in out and "+ Bravo" in out


@pytest.mark.parametrize("bad", [
    book(("1", "Alpha", BREW)),
    book(("9", "Liquor Barn", "RETAIL LIQUOR-Active(00009-01)")),
])
def test_suspicious_list_is_rejected(check, bad):
    check("202610", book(*[(str(i), f"B{i}", BREW) for i in range(6)]))
    with pytest.raises(ValueError):
        check("202611", bad)
    assert sorted(p.name for p in check.data.iterdir()) == ["ar-breweries-2026-10.csv"]


def test_quiet_check_prints_nothing_without_a_newer_list(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(brews, "run", lambda root: "No newer list from ABC yet (latest is October 2026).\n…")
    monkeypatch.setattr(brews.brewdb, "sync", lambda root: None)
    brews.main(tmp_path, ["--quiet"])
    assert capsys.readouterr().out == ""
    brews.main(tmp_path, [])
    assert "No newer list" in capsys.readouterr().out
