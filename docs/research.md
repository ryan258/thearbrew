# Source inbox and measurements · Phase 5

Start with `arb permits`. Pick an application, open the original PDF and confirm the business, number, county and application type. Use **Review in history** to create an unreviewed event. Follow it or set a verification date. Use **Add a public record or company statement** in [Sources](http://localhost:8788/sources) for a subsequent decision. Link the records in History. Update the reviewed stage only when the evidence supports it. A permit and an operating site answer different questions.

## Collect on demand

Run `arb sync applications` to update the latest weekly list or `arb sync` for all enabled research sources. Research sync is separate from the scheduled wire, though brewery-type ABC weekly applications and monthly permit-list changes also flow to The Board on every refresh via the `ABC filings` source and scheduled `arb brews` (spec §2.3, §7.4). It uses curl and, for PDF reports, Poppler's pdftotext on PATH. No OpenRouter key is needed. On a Mac with Homebrew, install missing PDF support with `brew install poppler`. Each request has a 15-second limit and a 12 MB download cap. There are no automatic retries. A failure returns a nonzero exit after other sources have had their turn.

Open `arb sources` and select **Check source dates and failures**. Each connector has a separate pause switch, last attempt, last success, matched count and archived total. Pausing skips future syncs until resumed. Resume does not fetch. A missing dependency, unavailable report or unrecognized format can leave old results in place. Check the period on each record. A successful check today can return an older report. A valid news feed with zero headline matches is a successful check. A feed with no entries is a failure.

| Sync name | Question and coverage | Interpretation |
|---|---|---|
| applications | [ABC permit changes](https://www.dfa.arkansas.gov/office/alcohol-beverage-control/permit-changes/) · first linked weekly report matching the filename pattern | Week ending, business column, city when legible, county, application code and type. Includes other alcohol categories. Check wrapped or truncated fields on the cited page. |
| changes | Same index, first monthly change list | Permit ID, effective date, action and county where legible. Repeated actions retain separate sequence numbers in report order. Verify page breaks and reordered rows. No matching to applicants by name. |
| breweries | [Open Brewery DB](https://api.openbrewerydb.org/v1/breweries?by_state=arkansas&per_page=200) · Arkansas records | Directory research with site, type and city. A full 200-row page triggers a coverage warning through failed sync. Listings can be stale, missing or duplicated. Use `arb breweries` for inbox leads, `arb directory` for assigned organizations and `arb brews` (also run during scheduled refreshes) for the monthly Arkansas ABC brewery permit tracker and `data/breweries.sqlite3` database shown on `/map`. |
| ktlo, advocate | [KTLO](https://www.ktlo.com/feed/) and [Arkansas Advocate](https://arkansasadvocate.com/feed/) | Current RSS titles containing beer, brewing, taproom, alcohol, liquor or wet/dry county terms. Expect gaps, false positives and overlap with wire reporting. |
| state | [TTB beer statistics](https://www.ttb.gov/regulated-commodities/beverage-alcohol/beer/statistics) · up to four quarterly workbooks per year for the current and previous year | Arkansas production, taxable and tax-free removals and ending stocks in barrels. A missing annual index can leave the whole connector on its previous snapshot. |
| national | Same TTB index, monthly national CSV | Monthly US production, taxable removals (total, bottles & cans, kegs), tax-free exports, ending stocks and reporting brewery counts from the current and preceding two calendar years. Redactions display as unavailable. |
| counts | Same TTB index, annual brewery count by state workbook | Annual federal count of permitted breweries in Arkansas (`AR`). |
| tax | [DFA beer reports](https://www.dfa.arkansas.gov/office/taxes/excise-tax-administration/miscellaneous-tax/arkansas-miscellaneous-tax-laws/beer/) · first three linked annual revenue PDFs | Monthly Beer Tax, Beer Enforcement Act #271, Liquor-Malt, Hard Cider and Total Revenue in dollars. July–December fall in the calendar year before the June fiscal year end. Empty future months are omitted. |
| bls | [BLS Public Data API v1](https://api.bls.gov/publicAPI/v1/timeseries/data/) · five fixed monthly series | US CPI for beer at home (`CUSR0000SEFW01`) and alcohol away from home (`CUSR0000SEFX`), US PPI for breweries (`PCU312120312120`) and metal cans (`PCU332431332431`), and Arkansas food services & drinking places employment (`SMU05000007072200001`, thousands). |

The inbox shows 30 results per page. Search by business, place, permit, title or wording. Use the status filter to recover dismissed items. Records persist after they disappear from a listing. There is no automatic historical backfill; use `arb backfill` explicitly for older ABC reports and `arb dashboard` for archive alerts, county coverage, trends and identity review (see [historical research and source alerts](dashboard.md)). The archive keeps a digest of normalized fields, the link and observation time for each version. **Earlier versions** shows what changed. Original files remain with their publishers. Republishing the same record under a new report link or reporting period does not create a revision or reset a dismissed or accepted review; only substantive field changes reopen a reviewed lead. Accepting a revision appends evidence and preserves earlier reviews. Check and correct the event if the old title or assigned fields are obsolete.

## Add evidence by hand

Choose the source type and record date, paste a public link and give a title and short factual status. Government records also require jurisdiction and reference. No arbitrary URL is fetched. Use public record references if the link opens a search form. Keep personal names, login links and private business details out of captures.

- Check [active permit status](https://atap.arkansas.gov/?link=PERMITSEARCH) separately from [board materials](https://www.dfa.arkansas.gov/office/alcohol-beverage-control/abc-board-meetings/). Record the lookup date and permit number. An agenda alone leaves disposition unresolved.
- Use [General Assembly search](https://arkleg.state.ar.us/Bills/Search) for the session, bill number and dated procedural step. Capture amendments and adopted text separately. For a city or county, cite the clerk, ordinance or election record and distinguish a proposed vote from a certified result.
- Attribute brewery and distributor statements to the issuer. Save conflicting reports separately. Verify a territory and validity dates in the [decision desk](decision-desk.md) before counting a distribution relationship.

## Read the measures

Open `arb market`. The top KPI summary shows the latest official release for each series alongside same-period prior-year change (absolute and %), trailing 12-month (TTM) or 4-quarter flow totals where a full contiguous window exists, and four derived ratios with explicit formulas: US draft share (`kegs ÷ (bottles & cans + kegs)`), Arkansas share of US production (`AR quarterly production ÷ matching 3-month US production`), Arkansas inventory cover (`AR stocks ÷ AR taxable removals`, in quarters) and US inventory cover (`US stocks ÷ US taxable removals`, in months). Each series links to the underlying file. Lag counts days from period end to today in Central time. Missing comparisons show a dash. Stocks and brewery counts are point-in-time balances; do not sum them across periods. Collections, production, price indices and employment have different definitions and reporting schedules. Check vintage and revisions before interpreting a change. These figures cannot establish a brewery's sales or share.

## Optional private operations

Keep the UTF-8 CSV outside the checkout. Use this header and replace the fictional example with aggregate data.

```csv
start,end,sku,unit,sold,on_hand,packaged,packaging_usd,lead_days
2026-11-01,2026-11-30,Example IPA,cases,120,20,140,70,7
```

Use ISO dates and cases, cans, kegs or bbl. Units must match within a row. Sales cover the inclusive period, stock is measured at its end. Leave optional final fields empty when unknown, retaining the commas. Packaging cost requires positive packaged quantity. Use nonnegative values with up to six decimal places. The file limit is 1 MB and 1,000 rows. Overlapping dates for the same SKU and unit are rejected.

1. Run `arb import ~/Documents/beer.csv`. Check the replacement count and sales totals by period and unit in your terminal. The preview stores a file digest. Figures may remain in terminal scrollback.
2. Run `arb import ~/Documents/beer.csv --apply` to replace the complete private dataset. A changed file requires another preview.
3. Open `arb business`. Use `arb import undo` to restore the previous dataset once.

The example has four cases sold per day, five days of supply (20 ÷ 4), 85.71% sell-through (120 ÷ 140) and $0.50 packaging per case (70 ÷ 140). Five days is below the seven-day lead time. Sell-through uses sold divided by sold plus closing stock and assumes a reconciled inventory without other losses or transfers. Zero sales leave supply undefined. Missing or undefined figures display as dashes. These are historical ratios.

## Recovery

Use `arb backup` before major changes. The [history restore procedure](history.md) includes all staged sources, backfill logs, identity match decisions, reviews, private metrics and undo state in the same SQLite snapshot. History-only restore replaces them together. Snapshots are unencrypted. Protect them and the original CSV. History pause blocks research writes. No private measurements go into the wire, brief, dashboard, trends, feed or model prompts.

Run `uv run pytest -q tests/test_research.py tests/test_insights.py` for isolated format, failure, backfill, dashboard, identity review, privacy, route and recovery tests.
