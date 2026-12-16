# The AR Brew | Project review and professional roadmap

16 December 2026 · Historical assessment before the first commit

> The original findings below describe the pre-implementation snapshot. The [current contract](../spec.md) and [operating guide](../README.md) cover phases 1–6. The [research guide](history.md) describes the implemented history workflow. The [decision desk guide](decision-desk.md) documents the Phase 4 pilot. [Phase 5 coverage](research.md) distinguishes live imports, manual capture and private measurements, and [Phase 6 coverage](dashboard.md) covers bounded ABC archive backfill and the offline research dashboard.

**Keep the three-column wire. Give important developments a memory.** The first question a reader can answer today is “What got coverage?” The higher-value questions are “What changed for this brewery, location or territory since I last looked? How do we know? What should I check next?” Start with one reliable answer to those questions before widening coverage.

[Current system](#current-system) · [Edition audit](#edition-audit) · [Corrections](#corrections-in-priority-order) · [Professional workflows](#professional-workflows) · [Sources](#source-plan) · [Delivery](#delivery-and-acceptance) · [Verification](#verification-and-limits)

## Current system

[Local contract](../spec.md) · [Commands](../README.md) · [Port plan](plan.md) · [Editorial page](../public/about.html)

Ryan chose a statewide competitive news wire. The audience can include brewery professionals while the software remains a personal, local tool. Keep the no-JavaScript front page, short commands, reader controls and single-user design. V1 explicitly excludes scrapers, a scoreboard, calendars, voice/review pages and deployment. Later proposals that cross these boundaries need a spec decision first.

| Step | What actually happens | Consequence |
|---|---|---|
| Start | [arb](../scripts/arb) opens localhost on 8788. Separate [server](../scripts/com.ryanjohnson.thearbrew.server.plist) and [refresh](../scripts/com.ryanjohnson.thearbrew.refresh.plist) jobs use fixed macOS paths. Refresh runs at 06:30, 12:30 and 17:30 local time. | Opening the page does not fetch. The command needs an existing server. |
| Discover | [11 enabled feeds](../config/sources.yaml) comprise four Arkansas outlets, five Google News queries and two trade feeds. [Ingest](../scripts/ingest.py#L146) fetches sequentially, cleans text, strips publisher suffixes, clips snippets at 600 characters and clamps future dates. | The program sees headlines and summaries. No article-body or public-record verification occurs. |
| Remember | [Build](../scripts/ingest.py#L677) loads the 14-day page, hashes normalized URLs, excludes seen, suppressed and hidden IDs, and respects source settings. | The last page doubles as working storage. Other decisions usually survive as IDs and dates only. |
| Classify | [Prompt and calls](../scripts/ingest.py#L223) send up to 40 new items at a time to OpenRouter with existing headlines and, when available, interests and the newest 40 votes. One retry for missing or invalid results. | Local operation includes external processing. Preferences can change both inclusion and impact. |
| Validate | [Models](../scripts/models.py) constrain URLs, status, impact, lengths and style. [Additional checks](../scripts/ingest.py#L385) compare numbers and some capitalized words. | These controls validate structure and catch some inventions. They cannot establish truth or legal effect. |
| Select | [Clustering](../scripts/ingest.py#L454) uses model-proposed event links. Existing parents generally win, then source order and earliest time. A report can replace a proposal. Up to three related links. | The lead is the highest-impact reported item in 72 hours, then 14 days, unless pinned. Columns select by impact, limit routine filler, cap at ten, then display newest first. |
| Deliver | [Jinja and XML](../scripts/ingest.py#L555) generate HTML and RSS. Full builds trim the fullest column until HTML fits 50,000 bytes. | A failed lead selection preserves the prior edition. A fresh masthead alone cannot show coverage quality. |
| Respond | [Server](../scripts/server.py#L93) handles forms on loopback. [Reader](../scripts/reader.py) saves interests, source switches, votes and hidden stories. Less immediately hides, More influences future ratings, Undo can restore. | These are preference examples sent in prompts. No model weights are trained. Re-rate fetches again and revisits saved stories, even after feed removal. |

**Keep** the small Python dependency set, uv lock, Pydantic contracts, escaped HTML, generated RSS, local form posts, origin checks, 44px voting controls, stable story anchors, explicit rollback for the last lead, separate build and reader locks, and fixture-driven tests. Much of the plumbing already serves the intended reader well.

### Git and operational baseline

- Before this report, main had no commits, no tracked or staged files, no configured remote and 37 non-ignored untracked files. An empty diff has no comparative value. Treat the entire snapshot as an initial import. The sibling project is a design reference, not a Git ancestor established here.
- Inventory of 37 files: six GitNexus skill files, three environment/ignore/version files, four root Markdown files, two YAML configs, two generated JSON files, one plan, three public files, two dependency files, eight scripts/job files, two templates and four test modules.
- Preserve source, templates, hand-written About, configs with safe defaults, tests, lockfile and reproducible operating instructions. Decide explicitly whether project-specific GitNexus instructions belong in the initial baseline. The index is excluded via local Git metadata, which will not travel with a clone.
- Keep personal preferences, feedback, hidden history, logs, backups, local secrets and future business imports private. Prefer a sanitized sample edition for setup and tests. If live generated files stay local, implement the first-run page before relying on a clean checkout. No files need to be deleted to make this distinction.
- The installed arb symlink resolves here. Both installed jobs matched the workspace templates byte for byte at inspection. The server was running with a prior exit code of 1. The refresh job was loaded with zero runs and no refresh log yet. This does not establish an outage or scheduled success. Observe a scheduled completion and persist its result.

## Edition audit

The [saved edition](../data/frontpage.json) was generated Dec 16 at 12:58 p.m. Central. Seven parent stories, one related link, all seven marked reported, two explanations, five Google-routed stories, 178 seen IDs, 9,658 HTML bytes. The 178 include different kinds of decisions. They cannot measure precision, recall or even the number rejected.

| Item | Reading risk or missed value | Better presentation |
|---|---|---|
| SQZBX expansion | A Dec 14 impact-3 lead correctly beats older impact-4 reports under the recency rule. No explanation accompanies the lead. | Preserve brand casing when supported. Identify Hot Springs, distinguish an announced site from an operating one, and show the next milestone to check. |
| Ol’Bart at Diamond Bear | A venue, kitchen tenant and brewery can have different operating statuses. | Attach closure to the named business at that location. Leave the host brewery unchanged without separate evidence. |
| Congressional funding and hemp | A funding action and a restriction taking effect can be related developments. | Present a shared topic timeline with distinct dated actions. Merge only duplicate accounts of the same action. |
| Federal THC limit | A categorical applicability statement appears alongside a related URL on a newsletter subscriber path. | Require a supporting document and scope for an operational claim. Quarantine subscriber-specific links pending a stable article URL. |
| Pine Bluff resolution | The headline says a resolution was approved. The explanation adds a selling day for retailers and distributors. The stored record cannot establish that inference. | Show “Council approved a resolution. Effective date and affected sellers unconfirmed.” Link the governing text before offering an operational interpretation. |
| University beverage science investment | An investment appears as routine On Tap filler. A beer-specific connection is unclear from the headline. | Require a supported brewing, training or supplier connection. Move substantiated capacity news to The Board. Otherwise omit. |
| Rogers fundraiser | A Dec 13 event remains visible Dec 16 under a publication-date window. | Distinguish publication date from event date. Move confirmed past listings out of upcoming coverage and retain any later results separately. |

These are evaluations of what the saved records support. They do not independently adjudicate the underlying stories.

## Corrections in priority order

P0 protects decisions or private data. P1 protects routine operation. P2 improves clarity and maintainability. Each proposed check describes an acceptance test, including cases the existing suite does not cover.

| ID | Evidence and consequence | Proposed solution and proof |
|---|---|---|
| P0.1 | [Word checks](../scripts/ingest.py#L204) skip the first word and cannot detect a changed verb, negation, unit or legal stage. Both a substituted first city and “considers” becoming “approves” passed local probes. | Store original title, short supporting excerpt, attribution and source date. Separate reported action, interpretation and unknowns. Withhold unsupported claims, especially effective dates, closures and territory changes. Test both probes plus denial, delay and partial closure. |
| P0.2 | [Prompt](../scripts/ingest.py#L278) can reduce a disliked subject to irrelevant or raise a favorite to statewide importance. “Less” also hides the current event. | Separate market impact, personal priority and explicit hide. Keep material watchlist changes in a review list independent of preferences. Verify repeated More never converts a release to statewide impact. |
| P0.3 | [Fetch](../scripts/ingest.py#L146) permits partial failure. [Footer](../templates/index.html.j2#L122) lists enabled feeds. A nearly blind refresh can look current. No reported lead can leave old news indefinitely. | Record last attempt, last good edition, per-source success, item count and failure reason. Show partial, stale, no eligible reports and never built separately. Simulate ten failed feeds, valid empty feeds, all failed, and day 15 without a lead. |
| P0.4 | [Ignore rules](../.gitignore) omit me.yaml and feedback.json. Generated output exposes reader selection and at least one subscriber-shaped URL. README suggests copying the entire directory, including any local secret. | Exclude private files before staging. Back up private state separately with restrictive permissions and a tested restore. Use a safe sample. Check the prospective file list and output URLs with dummy private data. |
| P0.5 | [Output writes](../scripts/ingest.py#L647) replace files sequentially. [Render only](../scripts/ingest.py#L792) skips both locks and size fitting, sharing temporary names. Votes and hidden state can be saved before rendering fails. | Serialize all writers in a consistent order, use unique staging paths, validate one edition and switch a single pointer or use a recoverable journal. Roll back reader actions on failure. Interrupt after every replacement, then restart and compare all generation IDs. |
| P1.1 | [Reassembly](../scripts/ingest.py#L766) does not reapply enabled sources, suppressions, skip patterns or the age window to all candidates. Reproduced Less → disable source → Undo restoring a disabled item. | Use one eligibility function for every path. Undo the preference but explain any remaining exclusion. Test expired, suppressed, disabled and restored items, including related coverage. |
| P1.2 | [Final reconciliation](../scripts/ingest.py#L737) settles IDs before reader changes are applied. A new item from a feed disabled mid-build can become seen without being displayed or stashed. [Source enable](../scripts/server.py#L144) ignores a busy build. | Reconcile latest settings before settling or retain full candidates. Queue one follow-up if needed. Verify toggling during a blocked fetch eventually shows eligible items without paid re-rate. |
| P1.3 | [State reads](../scripts/ingest.py#L616) can discard unreadable frontpage data while seen IDs still block reconstruction. A timezone-free seen value raised TypeError. [Hidden state](../scripts/reader.py#L188) only checks shallow structure. | Validate timestamps, link lists and IDs individually. Preserve dated recovery copies and rebuild from last good storage. Test corrupt page plus intact cache, one naive date, malformed links and failed backup. |
| P1.4 | [Carry-over](../scripts/ingest.py#L703) ignores changed content at the same URL. Capped items stay settled after space opens. Re-rate may use a prior rewrite and no snippet. | Keep a bounded candidate archive with content hash, first/last observation and disposition. Revisit substantive corrections only. Replay ranking locally and record why items left. Verify a corrected closure supersedes the original without duplicate counts. |
| P1.5 | [Batch handling](../scripts/ingest.py#L367) resends all earlier titles, accepts duplicate IDs by overwrite and counts an empty answer as a successful call. [Settings](../templates/settings.html.j2#L70) promises today's items and a few cents. | Bound items, context, calls, retries and spend per run/day. Validate response completeness and expose partial status. Preview scope, model and estimated cost when known. Test empty, duplicate, unknown and missing IDs with mocked usage. |
| P1.6 | [Reader profile](../scripts/reader.py#L172) sends interests and up to 40 examples. Settings offers Undo for 20. Raw provider errors can reach logs. | Explain outbound fields at entry. Offer local-only ranking, clear/export history and review every active example. Never send business notes or sales imports by default. Redact logs and test the actual serialized request. |
| P1.7 | [Feed parsing](../scripts/ingest.py#L163) handles transport failures per feed but normalizes entries outside that guard. Full responses are buffered. A bad link or time can stop a run. | Bound bytes, entries and duration. Validate each entry independently, quarantine dates far ahead, and expose skip counts. A malformed sibling must leave valid stories intact. |
| P1.8 | [Related links](../scripts/ingest.py#L495) inherit primary status from feed tier. Aggregator labels lose feed identity. [RSS](../scripts/ingest.py#L591) uses the search name instead of publisher. | Keep publisher, discovery channel, document type and canonical URL separately. Apply evidence status per document. Match RSS and HTML attribution and filter disabled related sources. |
| P1.9 | [Server](../scripts/server.py#L189) assumes index exists. Settings tracks only its own subprocess. A fresh setup or failed scheduled job can be difficult to diagnose. | Serve a first-run/recovery view with last attempt and one retry control. Add arb status and arb doctor for paths, jobs, key presence only, config, storage, latest build and stale sources. Test without .env or generated files. |
| P1.10 | [Source keys](../scripts/reader.py#L122) truncate to 40 characters while settings posts full names. Config has no typed schema. Source order puts trade feeds below searches despite the direct-feed comment. | Introduce stable IDs and migrate existing names safely. Validate uniqueness, patterns, status, tier, URLs and overrides offline. Explicitly test the desired direct versus aggregator priority. |
| P1.11 | [Front page](../templates/index.html.j2#L82) omits per-story dates and uses a legend for status. Repeated Less/More buttons are difficult to dictate uniquely. [Banner](../scripts/server.py#L233) can cover content. | Show date, plain status, geography and numbered actions. Add skip links, clear visible focus, larger reading mode, “Save 2” and “Undo last”. Retain no-JS forms and prevent fixed notices covering controls. Verify keyboard, dictation, narrow width and zoom with permission. |
| P1.12 | [Server state](../scripts/server.py#L77) shares the next banner and anchor across tabs. [POST handler](../scripts/server.py#L207) parses length without handling invalid integers. | Associate results with the redirecting action, handle malformed requests cleanly, limit idle reads and preserve origin checks. Test two tabs, repeat submits and interrupted requests. |
| P2.1 | [README](../README.md) skips first install, alias wiring, key/model setup, what leaves the machine, failure recovery and restore. The port plan documents history. | Write a five-minute quick start, daily card and troubleshooting table. Include one-command setup checks, start/stop, render versus build versus re-rate, logs, backup and a no-spend demonstration. |
| P2.2 | [Spec](../spec.md) delegates to a changing sibling with different windows, sources and publishing behavior. Code references missing sections. [Models](../scripts/models.py#L101) still describe Northwest Arkansas. Ignore comment says 72 hours. | Make AR rules self-contained. Preserve a dated upstream reference and a short divergence table. Align About, Settings, comments and spec with the 14-day window and the limits of verification. |
| P2.3 | [Ingest](../scripts/ingest.py) combines IO, prompt design, editorial policy, persistence and rendering in 817 lines. The server imports both policy and state from it. | Extract the shared selection policy first, then storage and build results. Keep one CLI and one local process model. Compare rendered fixture bytes before and after each extraction. |
| P2.4 | [Pipeline fixtures](../tests/test_pipeline.py#L29) default to relevant, reported, impact 3. This verifies plumbing but cannot quantify editorial accuracy. | Maintain a human-labeled Arkansas sample and frozen model responses. Score relevance, event identity, geography, status, impact and unsupported explanations separately. Require explicit approval for any live scoring run. |

## Professional workflows

**Proposed positioning** — Arkansas beer market intelligence for owners, brewers, taproom managers and sales teams. Lead with “What changed in Arkansas beer?” Reserve claims of growth or distress for measurable evidence. Use selectable views on the same local data. No accounts required.

### The daily read

1. **Since my last visit** shows new, changed, corrected and unresolved developments. Keep a manual “Caught up” control so opening the page by accident never discards the reading position.
2. **Needs a decision** holds a short list with a reason, deadline, source and one concrete next check. Explicitly say when nothing needs action. Keep interrupted tasks until Done or Snooze.
3. **The Board / The Rules / On Tap** remain the full wire. Add local filters for county, brewery, distributor, market segment and confidence. A “Why here?” disclosure explains rank and personalization.
4. **Saved and following** persists beyond 14 days. One tap follows an entity or event. One tap undoes a mistake. Offer a local text digest and print view for the weekly planning meeting.

**Illustrative card using the saved Pine Bluff headline**

> **Pine Bluff · Council resolution reported · Dec 8 publication**  
> The council approved a Sunday alcohol sales resolution, according to the Pine Bluff Commercial.  
> **Still unknown** — final effect, start date and which sellers are covered.  
> **Next check** — find the adopted text and any further procedural step.  
> **Actions** — Open report · Follow Pine Bluff · Save check · Snooze

Use the same card in the digest, timeline and detail view. Any unsupported field stays unknown. A confidence label should describe the evidence available, never the model's self-assessed certainty.

### Feature backlog by decision

| Priority and audience | Question | Product proposal | Proof of value |
|---|---|---|---|
| First · owner | Who changed footprint near me? | Brewery and location records, aliases, parent companies, tenants, event histories and county filters. | The same expansion covered three times counts once. A kitchen closing leaves its host open. |
| First · management | What changed since last week? | Compare two dates. Show documented openings, closures, moves, ownership changes and announced plans separately. | Every count expands to dated events and sources. Missing coverage is visible. |
| First · rules | Does this affect my location or sales channel? | Track jurisdiction, document number, stage, affected activity, effective date, exceptions, next check and official link. | An application, vote or resolution cannot silently become permission to operate. |
| First · sales | Which account warrants follow-up? | Follow retailer, venue, brand, distributor and territory changes. Save a dated lead with source, reason and next check. | An application stays a prospect. A confirmed opening updates that same prospect. No automatic outreach. |
| First · all | Can I correct this? | Separate Wrong, Duplicate, Stale, Wrong location and Hide from preference votes. Keep original and corrected values, reason and undo. | A correction survives re-rate and propagates to RSS, history and counts. |
| Next · distribution | Where is a brand newly available? | Record brand × distributor × territory × channel, start/end dates and evidence. Mark exclusivity unknown unless documented. | A one-store sighting cannot become statewide distribution. |
| Next · taproom | Which local dates matter? | Track confirmed event times, city, overlap, cancellations, deadlines and past results. Offer optional local calendar export after scope approval. | A moved festival updates its existing listing. Past promotions leave the upcoming view. |
| Next · brewer | Which product or process trends deserve attention? | Tag style, package, ABV when stated, collaborations, medals, training and supplier changes. Separate releases from repeat promotions. | A release count is labeled as announcements. No sales or demand inference from publicity. |
| Next · sales/owner | What are comparable price points? | Dated, manually sourced observations by SKU, pack, ounces, channel, geography, promotion and deposit treatment. Normalize only comparable units. | A taproom pint and wholesale case never appear in the same comparison by default. |
| Next · finance | How is Arkansas moving relative to a baseline? | Dated state series with units, reporting lag, vintage, comparison period, revisions and missing values. | A partial quarter or revised series is labeled. Tax collections never masquerade as brewery revenue. |
| Later · operations | Should I revisit a production or purchasing assumption? | Optional local-only import of the reader's own aggregate sales, inventory and lead times. Show days of supply, sell-through and packaging costs using explicit formulas. | Validate units, distinguish missing from zero, preview imports, reconcile totals and undo. No inferred competitor production. |
| Later · owner | Which opportunities actually converted? | Weekly review of saved leads, outcomes and unresolved assumptions. Export evidence-linked CSV or Markdown. | Resume the last unfinished review and trace each conclusion back to source records. |

### Minimal durable design

Start with a small local store when persistent history is approved. SQLite through Python's standard library is a reasonable fit for transactions, searchable history and backups. Adding a database solely to render seven links would have little benefit.

| Record | Minimum content |
|---|---|
| Source and run | Stable source ID, channel, rank, geography, last attempt/success, counts, failure class, fetch time, prompt/model version, actual usage when available. |
| Observation | Original URL and publisher, normalized ID, source title, small supporting excerpt, published and observed dates, content hash, disposition and reason. |
| Entity and site | Stable IDs for organization, brand and physical site, aliases, city/county, relationships with validity dates. Require review for ambiguous name matches. |
| Event and evidence | Event ID, affected entity/site, action, stage, event and effective dates, jurisdiction, source observations, uncertainty, conflicting evidence and superseded version. |
| Reader action | Follow, save, hide, preference, correction, due date, completion, review cursor and undo history. Keep sensitive notes outside prompts and public outputs. |
| Edition | Generation ID, included event versions, ranks, reason codes, health and output hashes. Treat HTML and RSS as rebuildable views. |

**Migration** — snapshot existing files, import a copy, preserve URL IDs and reader keys, label missing original evidence unknown, reconcile counts, compare outputs, rehearse rollback and only then change the authoritative store. Seen IDs cannot recreate lost articles. Start longitudinal claims from the first reliable observation date.

**Counting policy** — count a site opening once when operation is evidenced. Keep proposed sites, relocations, temporary pauses, owner changes and permanent closures in different groups. Calculate net confirmed site change only for a defined region, period and documented coverage. A brewery's market share, profitability and financial distress require separate defensible evidence. No leaderboard based on mentions.

## Source plan

This table preserves the original proposals. See the [current connector list](research.md) for implemented coverage and limits.

| Source | Use | Initial integration and limit |
|---|---|---|
| [Arkansas ABC weekly application example](https://www.dfa.arkansas.gov/wp-content/uploads/20250117_ABC.pdf) | Business name, application number, county, permit category and location. | Use the historical sample to design a manual import. Confirm an ongoing official publication path before automation. Retain business fields only. Follow through to disposition separately. |
| [Arkansas General Assembly bill search](https://arkleg.state.ar.us/Bills/Search) | Locate official bill records and amendments. | Save session and bill ID with dated status. Link adopted text and subsequent changes. City and county questions need their own local records. |
| City clerks, councils and county election offices | Resolve local votes, ordinances and dates. | Begin with a single jurisdiction from the wire. Save the agenda item, result and adopted instrument separately. Flag unanswered questions. |
| Brewery, distributor and venue announcements | Verify a particular site, event or brand relationship. | Allow a quick source-link capture. Distinguish a company statement from independent reporting. Record conflicting dates without overwriting either. |
| [TTB Beer Reports](https://www.ttb.gov/regulated-commodities/beverage-alcohol/beer/statistics) | National reports, state quarterly reporting and brewery counts. | Inspect definitions, periods, revisions and reporting changes before comparisons. Display lag. Keep state aggregates separate from individual businesses. |
| [Arkansas DFA historical beer revenue example](https://www.dfa.arkansas.gov/wp-content/uploads/beerRevenueFYE2025_3.pdf) | Fiscal-period collections context. | Check complete periods, line definitions and adjustments. Preserve blanks. Do not equate collections with barrel volume or retail demand. |

**Coverage discipline** — build a matrix by region and decision type. Include the Delta, River Valley, central, southern, northeastern and northwestern Arkansas. Compare actual accepted items, sources and misses. A statewide search query alone cannot establish statewide coverage. Track independent publishers separately from discovery feeds. Pilot a missing region and a distributor watchlist before adding more broad feeds. For any new RSS source, verify it returns usable items first and review rank, attribution, dates and duplicates.

## Delivery and acceptance

| Order | Deliverable | Exit condition |
|---|---|---|
| 1. Trust the edition | Update the local spec, align copy, protect private state, show story dates and publisher, withhold unsupported implications, report source health and costs. | The seven-story sample makes the Pine Bluff uncertainty, expired Rogers event, publisher and edition freshness unambiguous. |
| 2. Recover reliably | Shared eligibility, consistent writes, first-run view, last-good restore, actionable build status, backup and restore commands. | Fault injection cannot leave mixed generations. Undo respects source state. A clean setup can open a sample without a model call. |
| 3. Remember changes | Evidence records, organization/site identities, event history, correction workflow, saved items and “Caught up”. | Follow SQZBX through a hypothetical announcement, duplicate, opening and correction. One site, one opening, complete history after restart. |
| 4. Prove professional usefulness | Pilot rules, footprint and territory views with a weekly digest and follow-up queue. | In one short session the reader can name the change, inspect its evidence, save a next check and resume where interrupted. |
| 5. Expand selectively | After a spec decision, add primary-record imports and comparable state series, then optional private metrics. | Each new source resolves a documented blind spot, has a visible failure state and can be removed without losing reader work. |

**Proposed short commands** — arb status, arb doctor, arb saved, arb week, arb backup and arb restore. Preserve the current commands. Provide matching large controls and numbered choices so remembering commands is optional. Use a restore preview and keep the previous snapshot.

**Quality measures** — maintain a dated, hand-reviewed set including false positives and known misses. Track relevant items shown, known material events missed, incorrect merges, unsupported operational statements, stale listings, sources overdue, attempts per successful build, cost per useful event and time to resume. Report counts and denominators. Require zero unsupported effective-date or closure claims on the regression set. Measure field performance before promising broader accuracy.

## Verification and limits

- GitNexus repository thearbrew, indexed Dec 16 at 13:31 local. The original installed runner reported current, a separate cached runner reported identity drift. With no commit hash, file inspection supplied the baseline. The graph has no target for this new report and could not establish upstream impact for the spec. No existing contract or implementation was edited.
- Twelve targeted offline pipeline cases passed, covering publisher handling, RSS structure, re-rate preservation, overlapping builds, failure preservation, size, source changes, hidden events and lead selection. In-memory rendering from the saved JSON matched both public outputs byte for byte.
- Independent temporary-copy probes reproduced the disabled-source Undo issue and the timezone-free seen-cache failure. In-memory probes demonstrated the first-word and verb gaps. Remaining failure scenarios above are code-review findings or proposed tests.
- No full suite, browser, assistive technology, live feed refresh, paid model run, scheduled execution observation, live restore or verification of the seven articles. Official source examples establish possible inputs only. No publication, staging or deployment.
