# Historical research and source alerts · Phase 6

Open [the research dashboard](http://localhost:8788/dashboard) with `arb dashboard`. It reads the local archive without advancing the reading cursor or fetching reports. Research sync and historical backfill stay separate from the scheduled refresh (which runs wire feeds, `ABC filings` and `arb brews` per spec §7.4). Use the dashboard for source checks and the [decision desk](decision-desk.md) for tasks, deadlines and watch matches.

## Daily review

1. Check **Source alerts**. Look first for failed or overdue sources. Use the suggested sync command to request a current update. Check the publisher's date when the latest report is old even after a successful check.
2. Open **County coverage**. Choose a month, then a location to inspect original pages or find an item in the inbox. An accepted lead opens its event history.
3. Open **Identity review**. Compare the two sources and their cities. Choose **Same organization** or **Different** only if supported. Leave uncertainty pending.
4. Open **Market trends**. Use **Jump to a measure** to locate the relevant series. Follow a period to its report, then check [Market](http://localhost:8788/market) for year-over-year comparisons.

## Add historical reports

Run `arb sync applications` and `arb sync changes` for the first matching weekly and monthly reports on the [ABC index](https://www.dfa.arkansas.gov/office/alcohol-beverage-control/permit-changes/). The archive command skips these first links and works through older matching PDFs in publisher order. It requires the same curl and pdftotext tools as [source sync](research.md).

| Command | Result |
|---|---|
| `arb backfill --preview` | Read the index and list the next URLs without changing the archive or downloading PDFs. |
| `arb backfill` | Stage up to one older weekly and one older monthly report. Repeat to continue. |
| `arb backfill applications --limit 3` | Read up to three older application reports. The maximum is eight per source per run. |
| `arb backfill changes --retry` | Include failed monthly reports alongside unseen ones in index order. |
| `arb alerts` | Inspect report links, attempts, failures, matched rows and new keys. |

Each successful URL is checkpointed separately. A stopped run retains completed documents. Repeat the command to resume. Ordinary runs skip earlier failures. Use --retry after correcting a dependency or parser problem. An unavailable index is checked again on the next run. Pause a connector in [source controls](http://localhost:8788/sources#health) to skip it. History pause blocks archive writes. Successful URLs are not periodically rechecked for replaced historical files.

Archive imports add only unseen keys. Application numbers identify weekly leads. Permit number, effective date, status and occurrence within the report identify monthly actions. A historical overlap keeps the existing record and review. The import log retains the older document link for comparison. Reordered actions or identifiers reused by the publisher may need manual investigation. The parser reconciles recognized identifiers against extracted rows and permits a repeated application across pages when the first description is empty and the business, county and application code agree. Unexpected layouts can fail a whole report. Check originals before acting.

## Interpretation

**County coverage** counts stored ABC records across all inbox statuses. Weekly application dates are week endings. Permit actions use effective dates, which may fall outside the month on the PDF. Unknown locations and Out of State appear separately when present. A location without a row has no matching imported records. The count of location groups is not a count of Arkansas counties or operating sites. This view covers alcohol permits beyond beer.

**Market trends** groups by measure, unit and reporting frequency. Each bar shows magnitude relative to the largest absolute value in that series. Read the signed value alongside it. Missing periods between observations have no source link. An unavailable figure has a report but no published value. Zero is explicit. Each chart scales independently. The dashboard displays the last stored period even if its value is unavailable. Private CSV data stays on the separate operations page.

**Identity review** compares organization names in non-dismissed applications, brewery leads and history. It ignores punctuation, case and common terms such as Brewery, Brewing and LLC. A promoted record uses its event identity. Matches are suggestions and can miss aliases or unrelated names. Decisions are pairwise, reversible and timestamped. They do not consolidate events, create ownership or combine sites. Use History for reviewed corrections and event links. Changed evidence can return a pair to review. A pair that no longer shares wording leaves the suggestion list.

## Alert thresholds

[Alerts](http://localhost:8788/alerts) compares Central calendar dates on page load. A reminder appears after the indicated number of days. These are local review defaults, not publisher deadlines. The last successful check and the latest available reporting date are independent. Backfill never refreshes the current sync timestamp. Failed, paused and never-successful checks are labeled separately. No email, background polling or model requests are involved.

| Source | Check age in days | Period age in days |
|---|---:|---:|
| KTLO and Arkansas Advocate | 3 | — |
| ABC applications | 7 | 14 |
| ABC permit changes | 31 | 62 |
| Brewery directory | 90 | — |
| DFA revenue | 31 | 62 |
| TTB state | 90 | 185 |
| TTB national | 31 | 120 |
| TTB annual counts | 180 | 550 |
| BLS | 31 | 90 |

The period check uses the newest date across a connector. Individual measures can lag. Check each chart's last period. An old annual release can be the latest available even when the connector works.

## Recovery and maintenance

Use `arb backup` before substantial imports. The [history recovery guide](history.md) covers restoring a named backup. Archive progress, identity review, research, tasks and private operations share the SQLite snapshot and restore together. Protect unencrypted backups. No individual backfill undo is provided.

Run `uv run pytest -q tests/test_insights.py tests/test_research.py` for the focused offline regression checks. Live publisher coverage can differ from the fixtures.
