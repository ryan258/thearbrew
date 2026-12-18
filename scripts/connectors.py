"""Public research only. No reader state, credentials or classification."""
import calendar
import csv
import io
import json
import re
import subprocess
import zipfile
from datetime import date, datetime
from decimal import Decimal
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit
from xml.etree import ElementTree

import feedparser
from pydantic import AnyHttpUrl

ABC = "https://www.dfa.arkansas.gov/office/alcohol-beverage-control/permit-changes/"
DFA = "https://www.dfa.arkansas.gov/office/taxes/excise-tax-administration/miscellaneous-tax/arkansas-miscellaneous-tax-laws/beer/"
TTB = "https://www.ttb.gov/regulated-commodities/beverage-alcohol/beer/statistics"
STATE = "https://www.ttb.gov/statistics/{}-quarterly-beer-state-statistical-releases"
BLS = "https://api.bls.gov/publicAPI/v1/timeseries/data/"
BLS_SERIES = (
    ("CUSR0000SEFW01", "US CPI: Beer at Home", "index"),
    ("CUSR0000SEFX", "US CPI: Alcohol Away from Home", "index"),
    ("PCU312120312120", "US PPI: Breweries", "index"),
    ("PCU332431332431", "US PPI: Metal Can Manufacturing", "index"),
    ("SMU05000007072200001", "Arkansas Food Services & Drinking Places Employment", "thousands"),
)
NATIONAL_SERIES = {
    ("1-Production", "0-Category Total", "1-Production"): ("US Production", "barrels"),
    ("2-Removals", "0-Category Total", "2-Taxable*"): ("US Taxable Removals", "barrels"),
    ("2-Removals", "2-Taxable*", "1-In bottles & cans"): ("US Bottles & Cans Removals", "barrels"),
    ("2-Removals", "2-Taxable*", "2-In kegs"): ("US Kegs Removals", "barrels"),
    ("2-Removals", "3-Tax Free", "1-For export (includes vessels & aircraft)"): ("US Exports (Tax-Free)", "barrels"),
    ("4-Stocks On Hand End-of-Month", "0-Category Total", "4-Stocks On Hand End-of-Month"): ("US Stocks On Hand", "barrels"),
    ("01-Count of IMs", "01-Count of IMs", "Number of Industry Members"): ("US Reporting Breweries", "breweries"),
}
DFA_COLUMNS = (
    "Arkansas Beer Tax",
    "Arkansas Beer Enforcement Tax",
    "Arkansas Liquor-Malt Tax",
    "Arkansas Hard Cider Tax",
    "Arkansas Total Beer Revenue",
)
SOURCES = {
    "applications": ("ABC applications", ABC, "Latest weekly list. An application is a lead only."),
    "changes": ("ABC permit changes", ABC, "Latest monthly actions. Verify current status separately."),
    "breweries": ("Open Brewery DB", "https://api.openbrewerydb.org/v1/breweries?by_state=arkansas&per_page=200",
                  "Arkansas directory leads, including potentially outdated entries."),
    "ktlo": ("KTLO", "https://www.ktlo.com/feed/", "North central Arkansas beer headlines."),
    "advocate": ("Arkansas Advocate", "https://arkansasadvocate.com/feed/", "State policy headlines mentioning beer or alcohol."),
    "tax": ("DFA Beer Revenue", DFA, "Monthly Arkansas collections in dollars for three fiscal years."),
    "state": ("TTB Arkansas", TTB, "Quarterly Arkansas barrel reports for this and the preceding calendar year."),
    "national": ("TTB US", TTB, "Monthly US production, packaged/draft removals, exports, stocks and breweries."),
    "counts": ("TTB AR Brewery Count", TTB, "Annual federal count of permitted breweries in Arkansas."),
    "bls": ("BLS Prices & Hospitality", BLS, "Monthly US beer CPI, brewery & metal can PPI, and Arkansas hospitality employment."),
}
MANUAL = {
    "Active permit lookup": "https://atap.arkansas.gov/?link=PERMITSEARCH",
    "Board disposition": "https://www.dfa.arkansas.gov/office/alcohol-beverage-control/abc-board-meetings/",
    "Legislation": "https://arkleg.state.ar.us/Bills/Search",
    "Municipal decision": "", "County decision": "", "Brewery announcement": "",
    "Distributor announcement": "",
}
BEER = re.compile(r"\b(?:beer|brew\w*|taproom|alcohol\w*|liquor|wet county|dry county)\b", re.I)


def checked(url):
    parsed = AnyHttpUrl(url)
    if parsed.username or parsed.password or not parsed.host:
        raise ValueError("Use a public link without credentials.")
    return str(parsed)


def fetch(url):
    # Only fixed endpoints and same-host document links. Ignore local curl configuration.
    return subprocess.run(["curl", "-q", "-fsS", "--proto", "=https", "--max-time", "15",
                           "--max-filesize", "12000000", url], capture_output=True,
                          timeout=18, check=True).stdout


class Links(HTMLParser):
    def __init__(self, url):
        super().__init__()
        self.url = url
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            target = urljoin(self.url, dict(attrs).get("href") or "")
            if target.startswith("https://" + urlsplit(self.url).netloc + "/") and target not in self.links:
                self.links.append(target)


def links(index, pattern):
    parser = Links(index)
    parser.feed(fetch(index).decode())
    found = [u for u in parser.links if re.search(pattern, u, re.I)]
    if not found:
        raise ValueError("Report links unavailable")
    return found


def pdf(url):
    return subprocess.run(["pdftotext", "-layout", "-", "-"], input=fetch(url), timeout=15,
                          capture_output=True, check=True).stdout.decode().replace("\xad", "-")


def iso(value):
    return datetime.strptime(value, "%m/%d/%Y").date().isoformat()


def lead(key, title, detail, url, period="", **fields):
    return dict(key=key, title=title, detail=detail, url=checked(url), period=period, **fields)


def applications(text, url):
    period = iso(re.search(r"LIST FROM \S+ TO (\S+)", text)[1])
    for page, body in enumerate(text.split("\f"), 1):
        lines = body.splitlines()
        header = next((line for line in lines if "BUSINESS NAME" in line), "")
        if not header:
            if re.search(r"\(\d{4,}\)", body):
                raise ValueError("Missing columns")
            continue
        a, b, c, d = [header.index(k) for k in ("BUSINESS NAME", "BUSINESS ADDRESS", "COUNTY", "TYPE OF APPLICATION")]
        starts = [i for i, line in enumerate(lines) if re.match(r"\s*\d+\.", line)]
        # A long business name wraps onto lines above and below its numbered row, alone in its column.
        alone = lambda v: v[a:b].strip() and not (v[:a].strip() or v[b:].strip())
        for i, end in zip(starts, starts[1:] + [len(lines)]):
            line = lines[i]
            number = re.search(r"([A-Z]+)\s*\((\d+)\)", line[d-2:])
            if not number:
                raise ValueError("Missing application number")
            top, bottom = i, i + 1
            while top > 0 and alone(lines[top - 1]):
                top -= 1
            while bottom < end and alone(lines[bottom]):
                bottom += 1
            name = " ".join(p for v in lines[top:bottom] if (p := v[a:b].strip()))
            county = line[c:d].strip()
            category = " ".join(v[d:].strip() for v in lines[i+1:end] if v[d:].strip())
            address = "\n".join(v[b:c].strip() for v in lines[i+1:end])
            city = re.search(r"([^,\n]+),\s*AR\s+\d{5}", address)
            place = city[1].strip() if city else ""
            yield lead(number[2], f"{name} · application {number[2]}",
                       f"{county} County · {number[1]} · {category}", f"{url}#page={page}",
                       period, county=county, document=number[2], organization=name, city=place)


def changes(text, url):
    counts = {}
    for page, body in enumerate(text.split("\f"), 1):
        for block in re.split(r"\n[ \t]*\n", body):
            for line in block.splitlines():
                match = re.match(r"\s*(\d{4,}-\d+)\s+.*\s{2,}(Change of Manager|Change of TradeName|New Permit|Inactive|Replacement|NEWA|TOL|Transfer of Location|Change of Ownership|Active|Cancelled|Revoked|Suspended)\s+(\d+/\d+/\d{4})\s*$", line)
                if not match:
                    if re.match(r"\s*\d{4,}-\d+\b", line):
                        raise ValueError("Unrecognized permit action")
                    continue
                permit, status, when = match.groups()
                counties = re.findall(r"County:[ \t]*(Out of State|[A-Za-z.]+(?: [A-Za-z.]+)?)", block)
                county = counties[-1] if counties else ""
                location = county if county == "Out of State" else (county or "Unknown") + " County"
                key = f"{permit}/{iso(when)}/{status.strip()}"
                counts[key] = counts.get(key, 0) + 1
                yield lead(f"{key}/{counts[key]}", f"Permit {permit} · {status.strip()}",
                           f"{location} · effective {iso(when)}",
                           f"{url}#page={page}", iso(when), county=county, document=permit)


def measure(name, period, value, url, unit="barrels", vintage=""):
    if value is not None:
        value = Decimal(str(value).replace(",", ""))
        if not value.is_finite():
            raise ValueError("Invalid figure")
        value = str(value)
    return dict(key=name + "/" + period, title=name, period=period, value=value,
                unit=unit, url=url, vintage=vintage)


def _money(token):
    token = token.strip()
    if token in ("-", "", "—"):
        return None
    if token.startswith("(") and token.endswith(")"):
        return "-" + token[1:-1]
    return token


def tax(text, url):
    fy = int(re.search(r"Fiscal Year Ending\s+6/30/(\d{4})", text)[1])
    if not re.search(r"Month\s+Beer Tax", text):
        raise ValueError("Unrecognized tax columns")
    full = "Total Revenue" in text
    for line in text.splitlines():
        m = re.match(r"\s*([A-Za-z]+)\s+(.+)$", line)
        if not (m and m[1] in calendar.month_name):
            continue
        month = list(calendar.month_name).index(m[1])
        period = f"{fy - (month >= 7)}-{month:02}"
        tokens = re.findall(r"\$\s*(\(?[\d,]+\)?|-)", m[2])
        if full and len(tokens) >= 5:
            for name, tok in zip(DFA_COLUMNS, tokens[:5]):
                val = _money(tok)
                if val is not None:
                    yield measure(name, period, val, url, "USD", f"FY {fy}")
        elif len(tokens) >= 2 and _money(tokens[0]) is not None:
            yield measure("Arkansas Beer Tax", period, _money(tokens[0]), url, "USD", f"FY {fy}")


def _xlsx_rows(data):
    with zipfile.ZipFile(io.BytesIO(data)) as book:
        if sum(f.file_size for f in book.infolist()) > 25000000:
            raise ValueError("Workbook too large")
        strings = ["".join(i.itertext()) for i in ElementTree.fromstring(book.read("xl/sharedStrings.xml"))]
        sheet = ElementTree.fromstring(book.read("xl/worksheets/sheet1.xml"))
        return [{re.sub(r"\d", "", c.get("r")): strings[int(v.text)] if c.get("t") == "s" else v.text
                 for c in row for v in c.findall("{*}v")} for row in sheet.findall(".//{*}row")]


def state(data, url):
    rows = _xlsx_rows(data)
    labels = " ".join(str(v) for row in rows for v in row.values())
    q, year = re.search(r"Reporting Period:\s*Q([1-4]) (\d{4})", labels).groups()
    vintage = re.search(r"Report Date:\s*(\S+)", labels)[1]
    names = {"B": "Production", "C": "Taxable Removals", "D": "Tax Free Removals", "E": "Stocks On Hand"}
    if "Barrels" not in labels or not all(any(name.lower() in " ".join(str(r.get(k)).split()).lower()
                                              for r in rows) for k, name in names.items()):
        raise ValueError("Unrecognized barrel measures")
    row = next(r for r in rows if r.get("A") == "Arkansas")
    for col, name in names.items():
        v = row.get(col)
        yield measure("Arkansas " + name, year + "-Q" + q, None if v in ("-", "", "—") else v, url, vintage=vintage)


def counts(data, url):
    rows = _xlsx_rows(data)
    header = next((r for r in rows if sum(1 for v in r.values() if re.fullmatch(r"20\d\d", str(v).strip())) >= 5), None)
    row = next((r for r in rows if str(r.get("A", "")).strip() in ("AR", "Arkansas")), None)
    if not header or not row:
        raise ValueError("Unrecognized brewery count workbook")
    vintage = next((str(v).strip(" «") for r in rows[:6] for v in r.values() if "BREWERY COUNT" in str(v).upper()), "")
    for col, label in header.items():
        yr = str(label).strip()
        if re.fullmatch(r"20\d\d", yr):
            v = row.get(col)
            yield measure("Arkansas Permitted Breweries", yr, None if v in (None, "-", "", "—") else v,
                          url, unit="breweries", vintage=vintage)


def national(data, url, year):
    for r in csv.DictReader(io.StringIO(data.decode("utf-8-sig"))):
        spec = NATIONAL_SERIES.get((r["Statistical_Group"], r["Statistical_Category"], r["Statistical_Detail"]))
        if spec and int(r["Year"]) >= year - 2:
            title, unit = spec
            month = date(int(r["Year"]), int(r["CY_Month_Number"]), 1)
            value = r["Value"] if r["Stat_Redaction"].upper() == "FALSE" else None
            yield measure(title, month.strftime("%Y-%m"), value, url, unit=unit)


def bls_series(title, unit, data, url):
    payload = json.loads(data.decode("utf-8-sig"))
    series = payload.get("Results", {}).get("series", [])
    points = series[0].get("data", []) if series else []
    if not points:
        raise ValueError("Missing BLS series data")
    for pt in points:
        period = pt.get("period", "")
        if not re.fullmatch(r"M(0[1-9]|1[0-2])", period):
            continue
        val = pt.get("value", "")
        prelim = any(f.get("code") == "P" for f in pt.get("footnotes", []))
        yield measure(title, f"{pt['year']}-{period[1:]}", None if val in ("-", "", "—") else val,
                      url, unit=unit, vintage="Preliminary" if prelim else "")


def collect(source, year):
    url = SOURCES[source][1]
    if source in ("applications", "changes"):
        weekly = source == "applications"
        report = links(url, r"/\d{8}_?ABC(?:_WeeklyReports)?\.pdf$" if weekly else r"PermitChangeList.*\.pdf$")[0]
        yield from (applications if weekly else changes)(pdf(report), report)
    elif source == "tax":
        for report in links(url, r"beerRevenueFYE\d{4}.*\.pdf$")[:3]:
            yield from tax(pdf(report), report)
    elif source == "state":
        for y in (year-1, year):
            for report in links(STATE.format(y), r"\.xlsx$")[:4]:
                yield from state(fetch(report), report)
    elif source == "counts":
        report = links(url, r"brewery_count_by_state.*\.xlsx$")[0]
        yield from counts(fetch(report), report)
    elif source == "national":
        report = links(url, r"Beer_National_Report_Monthly_csv\.csv$")[0]
        yield from national(fetch(report), report, year)
    elif source == "bls":
        for sid, title, unit in BLS_SERIES:
            endpoint = BLS + sid
            yield from bls_series(title, unit, fetch(endpoint), endpoint)
    elif source == "breweries":
        items = json.loads(fetch(url))
        if len(items) >= 200:
            raise ValueError("Directory needs pagination")
        for r in items:
            if r["state_province"] != "Arkansas":
                raise ValueError("Unexpected state")
            yield lead(r["id"], r["name"], " · ".join(filter(None, (r["brewery_type"], r["address_1"], r["city"]))),
                       "https://api.openbrewerydb.org/v1/breweries/" + r["id"],
                       organization=r["name"], site=r["address_1"] or "", city=r["city"])
    else:
        feed = feedparser.parse(fetch(url))
        if not feed.entries:
            raise ValueError("No feed items")
        for entry in feed.entries:
            if BEER.search(entry.title):
                yield lead(entry.link, entry.title, entry.get("published", ""), entry.link)
