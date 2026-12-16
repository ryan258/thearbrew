"""Phase 5 offline source and private archive checks."""
import io
import zipfile
from datetime import timedelta
from decimal import Decimal

import pytest

import connectors as c
import history
import ops
import research as r
import storage
from test_pipeline import NOW, site  # noqa: F401
from test_server import app  # noqa: F401

URL = "https://example.org/report.pdf"
CSV = r.COLUMNS + "\n2026-01-01,2026-01-10,SecretLot,cases,40,10,50,25,4\n"


def test_abc_layout():
    text = """WEEK ENDING LIST FROM 11/23/2026 TO 11/27/2026
APPLICANT'S NAME    BUSINESS NAME       BUSINESS ADDRESS     COUNTY       TYPE OF APPLICATION/APP#/PERMIT TYPE
1. PERSONAL NAME    TEST CO                                  Benton       REP (49046)
                                        42 MAIN ROAD                      BEER
                                        Rogers,AR 72756"""
    row, = c.applications(text, URL)
    assert row["organization"] == "TEST CO" and row["city"] == "Rogers"
    assert "PERSONAL" not in str(row) and "MAIN ROAD" not in str(row)
    action = "00278-01     FORMER PERSON     NEW PERSON    Change of Manager    11/18/2026\nCounty: Benton\n\n"
    a, b = c.changes(action * 2, URL)
    assert a["key"] != b["key"] and "PERSON" not in str(a)
    assert a["county"] == "Benton"
    outside, = c.changes(action.replace("Benton", "Out of State"), URL)
    assert outside["county"] == "Out of State" and "State County" not in outside["detail"]


def test_series():
    rows = list(c.tax("""Fiscal Year Ending 6/30/2027
Month       Beer Tax    Other
November $ 784,785 $ 33
December           $ -
January $ 0 $ 20""", URL))
    assert [v["period"] for v in rows] == ["2026-11", "2027-01"]
    assert rows[1]["value"] == "0"
    rows.append(c.measure("Arkansas Beer Tax", "2025-11", "700000", URL, "USD"))
    r.compare(rows, NOW.date())
    assert rows[0]["delta"] == Decimal("84785") and rows[1]["delta"] is None
    header = "CY_Month_Number,Year,Statistical_Group,Statistical_Category,Statistical_Detail,Value,Stat_Redaction\n"
    line = "1,2026,1-Production,0-Category Total,1-Production,123,TRUE\n"
    row, = c.national((header+line).encode(), URL, 2026)
    assert row["value"] is None


def test_workbook():
    data = io.BytesIO()
    strings = ["Reporting Period: Q3 2026", "Report Date: 24-NOV-2026", "Barrels", "Production",
               "Taxable Removals", "Tax Free Removals", "Stocks On Hand", "Arkansas", "-"]
    with zipfile.ZipFile(data, "w") as f:
        f.writestr("xl/sharedStrings.xml", "<sst>"+"".join(f"<si><t>{s}</t></si>" for s in strings)+"</sst>")
        f.writestr("xl/worksheets/sheet1.xml", "<sheet><row>"+"".join(
            f'<c r="{col}1" t="s"><v>{i}</v></c>' for i,col in enumerate("AFGBCDE"))+
            '</row><row><c r="A2" t="s"><v>7</v></c><c r="B2"><v>32</v></c>'
            '<c r="C2" t="s"><v>8</v></c><c r="D2"><v>0</v></c></row></sheet>')
    assert [v["value"] for v in c.state(data.getvalue(), URL)] == ["32", None, "0", None]


def test_archive_replay(tmp_path, monkeypatch):
    root = tmp_path
    row = c.lead("abc", "Proposal", "One", URL)
    monkeypatch.setattr(c, "collect", lambda *args: [row])
    def inbox():
        return r.view(root, "/sources", {}, NOW)
    for _ in range(2):
        assert r.sync(root, "applications", NOW) == "1 matched"
    item, = inbox()["leads"]
    assert not item["earlier"]
    form = dict(action="promote", source="applications", key=item["key"], digest=item["digest"])
    r.act(root, form, NOW)
    assert not inbox()["leads"]
    with history.database(root, write=True) as db:
        db.execute("UPDATE events SET note='keep'")
    row["detail"] = "Two"
    r.sync(root, "applications", NOW+timedelta(days=1))
    with pytest.raises(ValueError):
        r.act(root, form, NOW)
    form["digest"] = inbox()["leads"][0]["digest"]
    r.act(root, form, NOW)
    with history.database(root) as db:
        event, = history.roots(db)
        assert event["note"] == "keep" and event["stage"] == "Unreviewed"
        assert db.execute("select count(*) from observations").fetchone()[0] == 2
    monkeypatch.setattr(c, "collect", lambda *args: [])
    assert r.sync(root, "applications", NOW+timedelta(days=2)).startswith("failed")
    batch = inbox()["sources"]["applications"]
    assert batch["error"] and batch["total"] == 1 and batch["success"]
    r.act(root, dict(action="pause", source="applications"), NOW)
    assert r.sync(root, "applications", NOW) == "paused"
    (root/history.PAUSE).touch()
    with pytest.raises(ValueError):
        r.sync(root, "changes", NOW)


def test_business(tmp_path):
    row, = r.operating(CSV)
    assert row["supply"] == "2.50" and row["short"] and row["sell"] == "80.00" and row["cost"] == "0.50"
    for bad in (CSV+CSV.splitlines()[1], CSV.replace("40", "-1"), CSV.replace("25", "NaN"), CSV.replace("cases", "boxes")):
        with pytest.raises(ValueError):
            r.operating(bad)
    assert r.operating(CSV.replace("40,10,50,25,4", "0,0,,,"))[0]["supply"] == "—"
    path = tmp_path/"test.csv"
    path.write_text(CSV)
    r.business(tmp_path, path, False)
    path.write_text(CSV.replace("40", "45"))
    with pytest.raises(ValueError):
        r.business(tmp_path, path, True)
    path.write_text(CSV)
    r.business(tmp_path, path, True)
    snapshot = storage.backup(tmp_path)
    r.business(tmp_path, "undo", False)
    assert not r.view(tmp_path, "/business", {}, NOW)["business"]
    ops.restore(tmp_path, snapshot, apply=True, history_only=True)
    assert r.view(tmp_path, "/business", {}, NOW)["business"] == [row]


def test_routes(app):
    for path in r.PATHS:
        assert app.get(path).status_code == 200
    form = dict(action="capture", category="Legislation", day="2026-01-01", title="<Bill>", detail="Filed",
                url=URL, jurisdiction="AR", document="2026 HB1")
    assert app.post("/intake", data=form, headers={"Origin":"https://example.com"}).status_code == 403
    assert app.post("/intake", data=form | dict(url="javascript:void(0)")).status_code == 400
    assert app.post("/intake", data=form).status_code == 303
    assert "&lt;Bill&gt;" in app.get("/sources").text
    item, = r.view(app.root, "/sources", {}, NOW)["leads"]
    action = dict(action="promote", source="manual", key=item["key"], digest=item["digest"])
    response = app.post("/intake", data=action)
    assert "Filed" in app.get(response.headers["location"]).text
    assert "HB1" in app.get("/rules").text
    path = app.root/"test.csv"
    path.write_text(CSV)
    r.business(app.root, path, False)
    r.business(app.root, path, True)
    assert "SecretLot" in app.get("/business").text
    for target in ("/", "/feed.xml", "/week.txt", "/sources", "/history", "/market"):
        assert "SecretLot" not in app.get(target).text
    assert not app.srv.started


def test_inbox_filters(tmp_path, monkeypatch):
    rows = [c.lead(str(i), f"Farm {i}", "Benton", URL) for i in range(32)]
    monkeypatch.setattr(c, "collect", lambda *args: rows)
    r.sync(tmp_path, "breweries", NOW)
    params = dict(page="2", q="farm")
    page = r.view(tmp_path, "/breweries", params, NOW)
    assert page["total"] == 32 and len(page["leads"]) == 2
    item = page["leads"][0]
    form = dict(action="dismiss", source="breweries", key=item["key"], digest=item["digest"],
                expected="pending", filter="breweries", **params)
    assert "source=breweries" in r.act(tmp_path, form, NOW)
    with pytest.raises(ValueError):
        r.act(tmp_path, form, NOW)
    r.act(tmp_path, form | dict(expected="dismissed", action="restore"), NOW)
    assert r.view(tmp_path, "/breweries", params, NOW)["total"] == 32


def test_new_releases_and_kpis():
    # 5-column DFA revenue PDF including negative parenthesized Hard Cider
    dfa_text = """Beer Monthly Revenue
Fiscal Year Ending 6/30/2027
Month  Beer Tax  Enforcement  Liquor-Malt  Hard Cider  Total Revenue
September  $ 743,763  $ 24,489  $ 3,618  $ (14,909)  $ 756,961
December                                              $ -"""
    dfa_rows = list(c.tax(dfa_text, URL))
    assert len(dfa_rows) == 5
    by_name = {x["title"]: x["value"] for x in dfa_rows}
    assert by_name["Arkansas Hard Cider Tax"] == "-14909"
    assert by_name["Arkansas Total Beer Revenue"] == "756961"

    # Expanded TTB national CSV
    header = "CY_Month_Number,Year,Statistical_Group,Statistical_Category,Statistical_Detail,Value,Stat_Redaction\n"
    body = "\n".join([
        "1,2026,1-Production,0-Category Total,1-Production,1000,FALSE",
        "2,2026,1-Production,0-Category Total,1-Production,1000,FALSE",
        "3,2026,1-Production,0-Category Total,1-Production,1000,FALSE",
        "3,2026,2-Removals,0-Category Total,2-Taxable*,900,FALSE",
        "3,2026,2-Removals,2-Taxable*,1-In bottles & cans,800,FALSE",
        "3,2026,2-Removals,2-Taxable*,2-In kegs,200,FALSE",
        "3,2026,4-Stocks On Hand End-of-Month,0-Category Total,4-Stocks On Hand End-of-Month,450,FALSE",
        "3,2026,01-Count of IMs,01-Count of IMs,Number of Industry Members,9500,FALSE",
    ])
    nat_rows = list(c.national((header + body).encode(), URL, 2026))
    assert len(nat_rows) == 8

    # TTB annual brewery count workbook
    buf = io.BytesIO()
    ss = ["BREWERY COUNT BY STATE: 2020 - Dec 31, 2024", "2020", "2021", "2022", "2023", "2024", "AR"]
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("xl/sharedStrings.xml", "<sst>" + "".join(f"<si><t>{s}</t></si>" for s in ss) + "</sst>")
        zf.writestr("xl/worksheets/sheet1.xml",
                    '<sheet><row><c r="B1" t="s"><v>0</v></c></row>'
                    '<row><c r="B2" t="s"><v>1</v></c><c r="C2" t="s"><v>2</v></c><c r="D2" t="s"><v>3</v></c>'
                    '<c r="E2" t="s"><v>4</v></c><c r="F2" t="s"><v>5</v></c></row>'
                    '<row><c r="A3" t="s"><v>6</v></c><c r="B3"><v>70</v></c><c r="C3"><v>76</v></c>'
                    '<c r="D3"><v>82</v></c><c r="E3"><v>90</v></c><c r="F3"><v>94</v></c></row></sheet>')
    cnt_rows = list(c.counts(buf.getvalue(), URL))
    assert len(cnt_rows) == 5 and cnt_rows[-1]["value"] == "94"

    # BLS JSON series (skips M13 annual average, tags Preliminary)
    bls_payload = ('{"Results":{"series":[{"data":['
                   '{"year":"2026","period":"M11","value":"285.5","footnotes":[{"code":"P"}]},'
                   '{"year":"2025","period":"M11","value":"275.0","footnotes":[{}]},'
                   '{"year":"2025","period":"M13","value":"270.0","footnotes":[{}]}]}]}}').encode()
    bls_rows = list(c.bls_series("US CPI: Beer at Home", "index", bls_payload, URL))
    assert len(bls_rows) == 2 and bls_rows[0]["vintage"] == "Preliminary"

    # Combine with AR quarterly production & check derived KPIs
    ar_rows = [
        c.measure("Arkansas Production", "2026-Q1", "30", URL),
        c.measure("Arkansas Stocks On Hand", "2026-Q1", "15", URL),
        c.measure("Arkansas Taxable Removals", "2026-Q1", "30", URL),
    ]
    all_rows = r.compare(nat_rows + cnt_rows + bls_rows + ar_rows, NOW.date())
    cards = {k["title"]: k for k in r.kpis(all_rows, NOW.date())}
    assert cards["Arkansas Permitted Breweries"]["value"] == "94"
    assert cards["Arkansas Permitted Breweries"]["pct"] == "+4.4%"
    assert cards["US Draft Share"]["value"] == "20.0%"
    assert cards["Arkansas Share of US Production"]["value"] == "1.000%"
    assert cards["Arkansas Inventory Cover"]["value"] == "0.50"
    assert cards["US Inventory Cover"]["value"] == "0.50"
    assert cards["US CPI: Beer at Home"]["pct"] == "+3.8%"


@pytest.mark.parametrize("status", ["dismissed", "accepted"])
def test_republished_record_keeps_its_review(status):
    batch = {}
    row = dict(key="123", title="X Brewing · application 123", detail="Pulaski County", url=URL + "#page=1", period="2026-12-04")
    r.stage(batch, "applications", [row], "s1")
    item, = batch["records"].values()
    item["status"] = status
    r.stage(batch, "applications", [dict(row, url=URL + "?week=2#page=3", period="2026-12-11")], "s2")
    assert item["status"] == status and len(item["versions"]) == 1 and item["last"] == "s2"
    r.stage(batch, "applications", [dict(row, detail="Saline County")], "s3")
    assert item["status"] == "pending" and len(item["versions"]) == 2
