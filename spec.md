# The AR Brew · Local market wire contract

This file governs the application. Change it before changing behavior. The wire was ported from The NWA Report on 16 December 2026. This independent contract supersedes the sibling project's windows, publishing and reader rules.

## 1. Purpose

Ryan's single-user, local Arkansas beer market wire answers “What changed, who reported it and what remains uncertain?” Preserve short commands, keyboard and dictation access, one-action feedback and easy resumption. Serve loopback only at http://localhost:8788/. No publication, accounts, hosting or JavaScript.

## 2. Edition

1. **The Board** covers openings, closures, expansions, acquisitions, distribution and territory.
2. **The Rules** covers ABC, taxes, votes, Sunday sales, distribution law and related hemp or THC actions.
3. **On Tap** covers releases, collaborations, awards, festivals and taproom events.

Include statewide beer business and culture. National developments need a plausible Arkansas connection. Market impact ranges from 1 (routine), 2 (release, medal or festival), 3 (expansion, distribution or pending vote), 4 (notable opening, closure, sale or local rule change) to 5 (statewide change). Keep personal preference separate from impact. Use personal relevance only as a tie-breaker in column selection.

### 2.1 Selection

Use a rolling 45-day publication window. A valid pinned parent wins, otherwise lead with the highest-impact reported story from the past 72 hours or, failing that, the full window. Break ties by recency. With no eligible reported lead and no pin, retain the prior edition and record the run as partial with no reported lead. That is a quiet news day, not a failed refresh: it exits with its own code and posts no failure notification. Still commit what the run decided: history, rejected IDs, and the classified stories themselves, held in data/held.json until a later run can publish them, so no item is sent to the model twice. Select up to ten others per column by impact, limiting impact-1 filler to the first three slots. Display newest first. Trim the lowest-ranked item from the fullest column until generated HTML fits 50,000 bytes.

### 2.2 Coverage

Group reports of one event, preserving existing parents, then preferring feed order and earliest publication. A reported event may replace a proposal. Keep up to three distinct related URLs, primary documents first. Any nonempty publisher label up to 60 characters including AP is valid. Use the publisher in HTML and RSS, retain the discovery feed separately, remove matching aggregator suffixes and omit subscriber-path links.

### 2.3 Filings

A source with `kind: filings` in config/sources.yaml brings Arkansas ABC brewery filings onto The Board without the model. Each refresh reads the six newest ABC weekly application lists (about the 45-day window) and keeps applications whose permit type names a brewery. One application number is one story, however many weekly lists repeat it: it keeps its first listing. Each one shows the business name (never the applicant's personal name), city or county in title case, the application code and permit type. It links to the ABC permit-changes page by application number, with the list's PDF page as its primary-document related link. A list that cannot be parsed is skipped and logged; the source fails only when every list fails. It also compares the two newest saved monthly brewery permit lists (section 15) and adds permits that appeared or are no longer listed. Headlines are fixed templates: "applies for a new ... permit", "applies to move its ... permit", "files a ... permit application (CODE)", "brewery permit appears on the state list", "brewery permit no longer on the state list". They never say opening, closing or sale. New applications, moves and list changes are impact 3; other application codes are impact 1. Status is filing: it never leads and the model never assigns it. Date a weekly application by its list's closing date and a monthly change by when the newer list was saved, because ABC posts monthly lists weeks after the month ends. A failed filings fetch is a failed source like any feed and never stops the wire. Filings enter history as unreviewed events with filing status, like any wire story; they never count toward footprint or directory totals until a review confirms a stage.

## 3. Reading

Show publication dates in Central time, visible reported/proposed/analysis/filing labels and attribution. Retain distinct underline styles, focus outlines and 44px voting controls. Mark clearly dated past event announcements as past, based on explicit supported date patterns. Do not infer a date when ambiguous. Display edition time independently of last attempt, partial coverage and stale status (more than 24 hours). Unknown health is distinct from successful coverage.

## 4. Editorial evidence

Reported means attributed, not independently verified. Preserve original feed title and up to 600 characters of summary for new stories. A legacy headline without a retained excerpt cannot support an added explanation. Show only source-supported excerpts or fixed uncertainty prompts. For resolutions and other rule actions, leave effective date and affected sellers unconfirmed. Do not infer legal effect, financial condition or a host business closure from another entity's action.

### 4.2 Headline gate

Use the original when valid. Length never disqualifies a source headline: keep it whole up to 300 characters and cut a longer one at a word boundary. Reject trailing ellipsis, question/exclamation marks, sensational terms and all-cap words of five or more letters except recognized names including SQZBX and NEIPA. Allow conservative case and punctuation cleanup. Reject semantic rewrites, including substituted first words, changed actions, negation and quantities. Retry failed classifications once within the call limit. Omit invalid individual stories without losing valid siblings.

## 5. Data

Use timezone-aware dates, HTTP(S) links, stable normalized URL hashes and Pydantic validation. The 1.0 payload accepts legacy records with optional new evidence fields. Generated files include data/frontpage.json, data/seen.json, public/index.html and public/feed.xml. Never hand-edit them. A seen ID means a settled decision, including rejected or capped stories. Unanswered items can retry. Invalid cache entries must not break the build.

## 6. Inputs and privacy

RSS only, except the filings source in section 2.3. Verify a new feed returns items before adding it. Source names must be unique, at most 40 characters. File order is rank. Respect enabled flags, skip patterns and config/overrides.yaml pin_top_lead and suppress URLs.

### 6.2 Reader

Ryan owns config/me.yaml, data/feedback.json and data/hidden.json. Less hides an event and its related reports, More expresses interest, Undo removes a vote. Apply source eligibility, suppression, age and hidden rules on every selection and restore. Do not hide the last eligible lead. Retain hidden records within the 45-day window. Keep reader and generated files, backups, journals, local diagnostics and .env outside Git. Disclose that OpenRouter receives new titles and snippets, existing headlines, interests and examples from up to 40 recent votes. Never include the key in diagnostics or backups.

## 7. Operations

### 7.2 Refresh

Serialize refresh, render and restore using data/.build.lock. Hold data/.lock only for local consistency and recovery, never for feed or model calls. Reconcile reader changes before publication. Record per-source outcomes and counts, model/call usage, reported cost when available, and final outcome for scheduled, web and CLI attempts. Treat empty answers and incomplete coverage explicitly. Pause between feeds on the same host and retry a rate-limited (429) feed once. Count each source's consecutive failed runs and name any source at three or more wherever refresh health is shown. Default maximum 12 model calls per run including retries, batches of 40. A call ceiling is not a dollar guarantee. No live calls for render, sample, status, doctor, backup or restore.

### 7.2.1 Local actions

Reader changes rebuild from saved stories, preserving the original fetch time. Render only refreshes derived HTML/RSS under the same locking and size rules. Re-rate deliberately reconsiders the full 45 days including saved stories off-feed. Preserve their headlines and eligible links, retain unanswered saved stories and remove irrelevant ones.

### 7.4 Schedule

Local launchd refresh at 06:30, 12:30 and 17:30. Show the last successful edition separately from a running, failed or partial attempt. Provide arb status and arb doctor. Every refresh, scheduled or started by arb build, arb rerate or the web Refresh and Re-rate actions, runs through scripts/refresh.sh: daily snapshot, then arb brews (section 15), then the wire. A brews failure is logged and never stops the wire. Automatic network activity is limited to this refresh: the wire feeds, the filings source and arb brews. A refresh that exits with a failure posts a local macOS notification, as does the first success afterwards. Commands that open a page first check that the server answers and otherwise name the command to start it.

### 7.5 Server

Loopback only. Refuse any request whose Host is not localhost or 127.0.0.1 on the serving port, before reading state. Forbid framing on every response (X-Frame-Options DENY and frame-ancestors 'none'). Validate form origin and size. Provide a missing-edition recovery view, a synthetic read-only sample and a deliberate refresh action. Support Less, More, Undo, settings, source toggles and re-rate. No automatic paid call on first visit.

## 8. Recovery

Use a restrictive local rollback journal covering reader state and generated outputs. Recover interrupted changes before another cooperating reader or writer proceeds. Preserve last-good recovery independently of current output. Provide private local backup, preview, validated explicit restore and pre-restore safety copy. An unreadable edition never blocks taking a backup or a history-only restore. The first refresh of each local day takes an automatic snapshot before fetching, keeping the newest 30 and never pruning manual or safety copies. When ARB_BACKUP_DIR names an existing folder, copy the newest automatic snapshot there and keep 30. A backup failure is notified and does not stop the refresh. Never create a missing ARB_BACKUP_DIR, which may be an unmounted drive, and never replace good snapshots with one of a damaged archive. Restore only known state files, never credentials or executable code. Preserve original fetch time. Record failures without replacing a good edition.

## 9. Verification and boundaries

Use offline fixtures for evidence, partial failures, switched sources, interrupted writes, recovery, render limits and first run. Full gate is uv run pytest -q. Phase 3 adds the local history below. Sections 11–16 govern watches, source imports, measurements, historical ABC backfill, the research dashboard, map mode, monthly brewery permit checks and the brewery database. Calendars, voice pages and deployment remain future work.

## 10. Phase 3 · Remember the industry

### 10.1 Durable history

Keep the 45-day wire and existing JSON/reader keys. SQLite in data/history.sqlite3 is authoritative for long-lived research, independent of front-page eligibility. Import a copy of the existing edition without fetching or reclassifying. Never invent missing articles from seen IDs or treat an import timestamp as an event date. Keep original story IDs, attribution, URL, published and observed times, retained excerpts, related evidence and revisions. Record dated edition membership and output hashes. Repeated observations must not create duplicate changes. Capture new eligible clusters before column limits, and retain changed feed text at previously observed URLs as evidence for review.

### 10.2 Identities and corrections

Distinguish an organization, its aliases, owner and brands, and each physical site with city and county. Preserve separate tenants and ambiguous names. Allow manual association and correction. Treat a report as unreviewed until a reader assigns a stage. Store event kind, stage, jurisdiction, occurrence and effective dates, evidence and uncertainties separately. An opening requires a reviewed operating site and supporting evidence. Count distinct confirmed sites, never headlines or permit applications. Link follow-up reports to the same event and preserve the original records. Support undo, stepping back one review per use, and retain the timeline and reason for corrections. Apply explicit headline corrections to the local wire and RSS without changing the underlying source record, private notes or provider input. Corrections persist across builds.

### 10.3 Daily use

Provide searchable history, a brewery and site directory, event detail, saved research and changes since last review. Offer one-action save from the wire, removal from Saved without erasing history, private notes, and explicit resume. Viewing a page never marks it read. Caught up advances only through the displayed change sequence, with undo. Keep controls accessible by keyboard and dictation, with short arb commands and no JavaScript. Keep private research out of provider requests, RSS and the generated front page.

### 10.4 Recovery and acceptance

Use the reader lock and file journal for atomic history and edition changes. Include history in named backups, validate before restoring, and keep history intact when using older backups or last-good edition recovery. Allow a named history-only restore even when the backed-up edition has expired. Preserve the current JSON edition and reader files, and regenerate its derived views when available. Provide a dry migration preview, safety copy and reversible way to pause and resume history without deleting research. Keep history and temporary database files outside Git. No paid request for any history action.

Test the SQZBX scenario with fictional fixtures. An announcement, duplicate report, subsequent opening and correction should resolve to one site and one opening after restart. Verify original evidence, reader state, migration counts, repeated imports, save beyond 45 days, cursor boundaries, correction and undo, export/restore and rollback on interrupted writes.

## 11. Phase 4 · Professional decision support

### 11.1 Local desk

Provide a single local decision desk with short commands and links from the wire and research pages. Begin with overdue or due decisions, upcoming checks, watch matches and unresolved evidence. A decision card links the source, event history, reason and next check. Show empty states, latest feed health and limits of coverage. No network, new model calls, unsolicited outreach, JavaScript, background tasks or simulated market figures. Rule and distribution details are reviewed event fields with the existing audit and undo behavior. Treat older records with missing fields as unknown.

### 11.2 Competitive footprint

Compare inclusive Central calendar dates with the immediately preceding equal-length period. Support geographic, organization and evidence filters. Use occurrence dates, distinct physical site identities and documented reviews. Count opening and expansion sites together only for Operating with supporting evidence. Separate permanent closures, moves, pauses, ownership changes and plans. Show the contributing records, undated and unverified leads separately. Do not convert article dates, mentions, applications, host/tenant associations or missing reports into market changes. Current review values can revise historical comparisons.

### 11.3 Rules and distribution

Surface rule reports from the wire even before manual review. Track jurisdiction, document number, procedural step, affected activity, exceptions, deadlines, effective date, next verification and official link. Never infer a permission to sell. Track brand, distributor, territory, channel, validity dates, explicit exclusivity and evidence. Separate sightings, unknowns, future and ended relationships from current documented coverage. Filter locally and retain links to the underlying records.

### 11.4 Watch and act

Allow direct following of an event or organization and reusable text watches for businesses, distributors, subjects or places. Match whole words or phrases in linked coverage, never fragments of a word, and show why each matched. Unfollow and restore without losing history. Keep watches independent of preferences and Caught up. Persist one editable follow-up per event with category, account, reason, next action, due date, outcome and status. Offer one-action defaults, snooze, complete and reopen. Changing a stage updates the linked record without contacting anybody or converting a prospect into a sale. Show deadlines separately from snoozable tasks. Keep research, watches and tasks private in existing SQLite snapshots. Browsing and exporting never change state.

### 11.5 Weekly brief

Provide an evidence-linked, printable weekly review with a downloadable local text version. Default to the last seven Central dates through today. Group new, changed and corrected coverage by event, distinguish observations from confirmed changes, include current unresolved questions, watch matches and pending checks. State the date basis and coverage limitations. Preserve reader cursor and private notes. Exports are user-initiated, private and never published.

### 11.6 Acceptance

Verify duplicate and linked coverage, distinct-site counting, uncertain and undated reports, period boundaries, corrections, future and expired territories, ambiguous rules, watch changes, lead lifecycle, backup and restart, privacy and read-only exports with isolated fixtures. An operator can locate a material development, inspect evidence, track a next step and resume it. Section 12 adds separate source research.

## 12. Phase 5 · Sources and measurements

### 12.1 Scope and recovery

Apart from the filings source (section 2.3), keep the scheduled wire unchanged. An explicit arb sync fetches bounded public reports without credentials or model calls. Allow selecting a single source or pausing one independently. Show purpose, official or discovery link, last attempt, last success, counts, parse or transport failures and retained older results. A failed or removed source must leave earlier observations and reviewed events intact. Keep versions by source and record, with observation time, origin, period where known and content digest. No changes from browsing. Use locked private SQLite storage, history pause and existing backup and recovery.

### 12.2 Research inbox

Start with Arkansas ABC weekly applications and monthly permit changes. Keep business fields, identifiers, county where available and source pages. Exclude individual applicant data. Separate active permit lookups, board dispositions, legislative steps, municipal and county records, and brewery and distributor statements via dated, linked local capture. Allow separate actions and conflicting evidence. Supplement with an Arkansas brewery directory snapshot and beer-related regional reporting. Support search, filtering, dismissal and review. Promote deliberately into existing event history with provenance and unreviewed status. Revisions must preserve reviews. The same record republished under a new report link or reporting period is not a revision. No inference of authority, operation, closure, distribution or complete coverage.

### 12.3 Comparable measurements

Show Arkansas TTB quarterly barrel measures, TTB annual Arkansas permitted brewery counts, TTB national monthly measures (production, taxable removals by bottles/cans and kegs, tax-free exports, stocks on hand and reporting breweries), Arkansas DFA Beer Monthly Revenue lines in dollars across three fiscal years (beer tax, enforcement act, liquor-malt, hard cider and total revenue) and Bureau of Labor Statistics (BLS) monthly beer CPI, brewery and metal can PPI, and Arkansas food services and drinking places employment. Include report links, period end, lag, units, revisions, same-period prior-year absolute and percentage comparisons only for matching measures, and clearly labeled derived KPIs (trailing 12-month or 4-quarter flow totals, US draft share, Arkansas share of US production and inventory-to-removals cover) with documented formulas. Keep suppressed and missing values distinct from zero. Do not extrapolate individual results, market share or retail demand.

### 12.4 Optional own-business data

Preview and validate a local aggregate CSV before explicit replacement. Reconcile by SKU, period and unit. Show days of supply, sell-through, packaging cost and lead-time exposure with documented formulas. Preserve missing data, reject duplicates and invalid values, support undo and keep figures out of requests, public files, briefs and logs. Local snapshots are private and unencrypted.

### 12.5 Acceptance

Exercise real-format fixtures, partial failures, replay, correction, independent pause, promotion and restored history, missing periods and private import rollback. Document source limits, short commands and recovery. No new automatic network jobs beyond section 7.4.

## 13. Phase 6 · Historical research and alerts

### 13.1 Historical ABC imports

Offer an explicit, bounded, resumable backfill for both ABC lists. Skip the current report handled by sync. Preview the plan, cap each batch, support a retry of failed documents, and record source links, attempts, outcomes and counts per document. Respect history and connector pauses. Use the original parsers, stage records only, preserve newer versions, review decisions and current sync health. Reject ambiguous or incomplete layouts. Persist completed work per report without holding the archive lock during downloads. No new scheduler or model calls; the filings source (section 2.3) reads current lists only.

### 13.2 Research dashboard

Expose an offline, printable dashboard through short commands and local navigation. Show research workload, source failures and freshness, the latest available periods, archive progress, geographic coverage, market trends and possible identity matches. Separate stale checks from old reporting periods. Use explicit local thresholds and show paused, failed and never-checked sources. Alerts are local and computed on read.

### 13.3 Coverage and trends

Compare ABC application and permit-action record counts by county and month, using week ending and effective date respectively. Include unknown and out-of-state rows separately. Support filtering and source drill-down. Never interpret absence as no activity or count a permit as a brewery. Plot comparable measures individually with dates, units, source links, visible numeric values and gaps for missing or suppressed periods. Distinguish zero. No interpolation or private operating figures.

### 13.4 Entity review

Suggest possible organization relationships from directory and application records and existing event identities. Show the evidence and reason. Allow explicit same or different decisions, undo, audit and renewed review after evidence changes. Retain separate sites, records and event histories. Never automatically merge, assign ownership or change footprint counts.

### 13.5 Acceptance

Exercise partial and repeated backfills, recovery, pause, current health and review preservation, alert boundaries, geographic filters, missing periods, stale identity decisions, undo, private data exclusion and read-only page loads. Reuse existing SQLite backups and loopback form safeguards.

## 14. Map mode

Provide a read-only local page at /map, linked from the wire and opened with arb map. Place the current edition's stories on an inline SVG outline of Arkansas by matching a fixed offline list of Arkansas town names in the headline as displayed (including corrections), or in the retained excerpt when the headline names none. A story naming several towns appears under each. Stories with no match appear under Statewide or unplaced. A match means the town is named, not that a site there is confirmed. Never feed matches into history or footprint counts. Selecting a dot or town name shows that town's stories. No JavaScript, map tiles, geocoding service, network or model calls.

A breweries layer, on by default and hidden with one checkbox, reads the newest data/ar-breweries-YYYY-MM.csv (business fields from the Arkansas ABC monthly permit list). Mark each town holding an active brewery permit, visually distinct from story dots, and list its permitted locations when the town is selected. State the list month and that a permit does not confirm a brewery is open. Show permits in towns without coordinates as a count, never drop them silently. With no file, show the map without the layer. Never feed the permit layer into history or footprint counts; filings reach history only through the wire (section 2.3).

Brewery details (website, one-line description, open/closed/unclear and the supporting source) come from the optional data/brewery-details.csv, matched by name and city so they carry across monthly permit lists. They are dated web research kept separate from the permit record. Render only HTTP(S) links. A missing file or unmatched brewery shows the permit record alone.

## 15. Brewery permit check

arb brews looks for a newer Arkansas ABC monthly permit list, saves its active brewery permits as data/ar-breweries-YYYY-MM.csv (business fields only, never owner names or phone numbers) and reports permits that are new, gone or changed against the previous saved month, matched by permit number. With no newer list it repeats the latest comparison and changes nothing. Reject an unrecognized layout or a list that lost more than half its brewery permits, leaving saved files untouched. The scheduled refresh also runs it (section 7.4). No model calls, history writes or footprint counts. A permit appearing or disappearing does not confirm an opening or closure.

## 16. Brewery database

data/breweries.sqlite3 is the maintained record of Arkansas breweries: one row per permit number with the latest permit fields, whether it is in the newest list, and dated research (description, open/closed/unclear, source), plus any number of links per brewery (website, Facebook, Instagram, X, TikTok, YouTube, Untappd, other) with how each was found. The monthly CSVs remain the raw state snapshots. arb brews syncs the database from the newest one when it saves a new list or the database is missing, without touching research or links, seeds research once from data/brewery-details.csv when present, and marks dropped permits inactive instead of deleting them. arb brews link <name> <url> records a link by hand and refuses an ambiguous name. Accept HTTP(S) links only. Every write also exports the database as diffable SQL text in data/breweries.sql, and a missing database is rebuilt from that file. The map reads active breweries and their links from the database, read-only, and replaces the CSV reading described in section 14.

Named backups include a consistent snapshot of the brewery database when it exists. A named restore validates it in preview and replaces it only after the rest of the restore has succeeded. Older snapshots, last-good recovery and history-only restores leave the current brewery database untouched. The safety copy taken before a restore includes it.
