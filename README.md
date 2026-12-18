# The AR Brew

**What changed in Arkansas beer?** Run `arb` to open [the local wire](http://localhost:8788/) or `arb map` to see the edition on [an Arkansas map](http://localhost:8788/map). Run `arb status` to check the last refresh. Use `arb doctor` if anything looks wrong.

[Research dashboard and backfill](docs/dashboard.md) · [Sources and measurements](docs/research.md) · [Decision desk guide](docs/decision-desk.md) · [Research guide](docs/history.md) · [Editorial rules](public/about.html) · [Contract](spec.md) · [Review and roadmap](docs/review-2026-12-18.md) · [Prior review](docs/review-2026-12-16.md) · [Original review](docs/professional-review.md) · [Port history](docs/plan.md)

## Daily use

Use `arb sources` to review [source leads](http://localhost:8788/sources) or capture a public record. Run `arb sync` when you want fresh research, `arb brews` to check for a newer Arkansas ABC monthly brewery permit list (updating the brewery database and the blue permitted-breweries layer on [the map](http://localhost:8788/map)), or `arb backfill --preview` to inspect older ABC links. Run `arb backfill` to stage a batch. Open [the research dashboard](http://localhost:8788/dashboard) with `arb dashboard` for source freshness alerts, county coverage, market trends and pairwise identity review. The scheduled refresh also runs `arb brews` and puts brewery filings (new ABC brewery permit applications and permit-list changes) on The Board with a double-underlined **Filing** label, without model calls. A filing is not an opening. Other imports run separately from the scheduled wire, require curl and use Poppler’s pdftotext for PDFs. See [sources and measurements](docs/research.md) and [historical research and alerts](docs/dashboard.md).

Open [the decision desk](http://localhost:8788/desk) with `arb desk`. Due tasks and regulatory deadlines come first. Follow a development or use **Check tomorrow** to queue a verification without typing. The desk uses local evidence and keeps your watchlist separate from reading preferences. [Weekly brief](http://localhost:8788/week) groups changes for planning and provides a private text download. [See the full workflow](docs/decision-desk.md).

The Board follows competitive changes. The Rules follows regulatory developments. On Tap covers releases, festivals and brewery culture. Each item shows its publisher, Central publication date and editorial status. **Reported** means attributed to a source. Check the governing document before relying on a rule. A past-event label uses recognizable dates in the headline. Unmarked events can also have passed.

**Less** hides that event. **More** expresses interest. Numbered buttons support dictation. Undo is available immediately and in Settings for the newest 40 taps. The server refuses to remove the last eligible lead. A disabled source or suppression still applies after Undo. Interests and recent examples help break ranking ties. They do not train model weights.

The saved edition time is independent of the latest refresh attempt. Settings shows feed counts, failures, the current model and the call ceiling. A partial result can have missing feeds, invalid items or unanswered batches. A feed that has failed three refreshes in a row is named next to the edition status. An edition older than 24 hours is stale. An old edition without a recorded refresh shows unknown coverage.

## Remember the industry

Open [Changes](http://localhost:8788/changes) to pick up where you left off. **Caught up** is manual and reversible. A visit alone leaves your place intact. On the wire, **Save 1** bookmarks the lead. **Review 1** opens its evidence, timeline, private note and correction form.

[History](http://localhost:8788/history) remains searchable after the wire rolls over. [Saved](http://localhost:8788/saved) keeps bookmarks and a resume link. The [Directory](http://localhost:8788/directory) groups the organizations and sites in your records. It is incomplete by design. A reported expansion starts unreviewed. See the [research guide](docs/history.md) for linking coverage, confirming sites and correcting the wire.

## Short commands

| Command | What happens |
|---|---|
| `arb` | Open the saved edition. Opening it does not refresh it. Page-opening commands check that the local server answers first and print `arb restart` if it is down. |
| `arb map` | See this edition's stories placed on an Arkansas map by the towns they name. |
| `arb brews` | Check for a new state permit list and see which brewery permits are new, gone or changed. No model calls. |
| `arb brews link polk <url>` | Record a brewery's website or social account. Any part of the name works if it's unique. |
| `arb desk` | Open the decision desk, due checks and unresolved questions. |
| `arb footprint` | Compare dated, cited site activity against the preceding period. |
| `arb sources` | Search the inbox, add public evidence and pause or resume connectors. |
| `arb sync` / `arb sync applications` | Check all active research sources or a single source. No model calls. |
| `arb backfill` / `arb backfill --preview` | Stage older ABC reports or preview links without importing. Use `--limit 1..8` per source and `--retry` for failures. |
| `arb dashboard` | Open the offline research dashboard (workload, alerts, latest measures and archive status). |
| `arb alerts` | Inspect source check freshness, reporting-period limits and ABC archive attempts. |
| `arb coverage` | Compare archived ABC applications and permit actions by county and month. |
| `arb trends` | View individual market series plots with explicit missing/unavailable gaps. |
| `arb matches` | Review and record possible organization identity matches (same, different, or undo). |
| `arb permits` / `arb breweries` | Inspect ABC applications or brewery directory leads. |
| `arb market` | Compare Arkansas tax collections, TTB barrel measures and BLS indices with prior years and derived KPIs. |
| `arb business` | View private supply, sell-through and packaging figures. |
| `arb import file.csv` | Preview private totals. Repeat with `--apply` to replace. Use `arb import undo` once to reverse. |
| `arb rules` | Review regulatory developments and deadlines. |
| `arb distribution` | Inspect documented brand, distributor and territory relationships. |
| `arb watch` | Follow events, companies, places, distributors or subjects. |
| `arb leads` / `arb opportunities` | Schedule, snooze, complete and reopen follow-ups. |
| `arb week` | Read or print the weekly brief and download private text. |
| `arb changes` | Review new reports, updated evidence and corrections since Caught up. |
| `arb saved` | Resume saved research and private notes. |
| `arb history` | Search the local archive. |
| `arb directory` | Browse organizations, brands, owners, locations and reviewed openings. |
| `arb migrate` | Rehearse importing an existing edition on a temporary copy. |
| `arb history-off` / `arb history-on` | Pause history without deleting it, or import the current edition and resume. |
| `arb sample` | Open the fictional, read-only sample on the running server. |
| `arb status` | Show edition time, latest attempt, model usage and feed checks. |
| `arb doctor` | Check configuration, key presence, storage, launch jobs and recovery snapshot. |
| `arb render` | Regenerate HTML and RSS from a valid saved edition, without fetching or paying. |
| `arb build` | Run the full refresh (daily snapshot, `arb brews`, ABC filings and enabled feeds). New feed items may incur OpenRouter charges. |
| `arb rerate` | Fetch and reconsider the 45-day window including saved off-feed stories, through the same refresh as the schedule. May cost more. |
| `arb backup` | Save a private local snapshot, including the brewery database. Warns and still saves healthy history and brewery data if the edition is unreadable or missing. |
| `arb restore` | List backup IDs. Preview or apply as described below. |
| `arb log` / `arb slog` | Read the scheduled refresh or server log. |
| `arb serve` | Start in the foreground. Stop with Control-C. |
| `arb restart` | Restart the installed server after code or .env changes. |
| `arb test` | Run the full local pytest gate. |

## First run

Use macOS, uv and the pinned Python version. From this directory, install dependencies and the short command once. The symlink command leaves an existing command untouched.

```sh
brew install poppler   # pdftotext, for ABC filings and research PDFs
uv sync --locked
mkdir -p ~/.local/bin
ln -s "$PWD/scripts/arb" ~/.local/bin/arb
```

Keep `~/.local/bin` on PATH. For an offline reading demonstration after setup, run `scripts/arb serve` and visit [the sample](http://localhost:8788/sample). No API key or live edition is required. If the installed server is already running, just use `arb sample`.

For actual refreshes, create a private .env from .env.example only if missing. Set OPENROUTER_API_KEY locally and restrict the file to your user. OPENROUTER_MODEL overrides the default in scripts/ingest.py. Restart the server after editing .env. Use Settings → Refresh now or `arb build` when ready for a paid request.

## Privacy and costs

Refreshes contact enabled publishers, Google News and dfa.arkansas.gov (the ABC filings page, up to six weekly PDFs and the monthly permit list), pausing briefly between feeds on the same host and retrying once on HTTP 429. OpenRouter receives titles, source names, short feed summaries, existing headlines and IDs, and, when present, your interests and up to 40 recent vote examples. Keep private business notes out of interests. The server binds only to 127.0.0.1, rejects requests whose `Host` header is not `localhost` or `127.0.0.1` on the serving port, and forbids framing on every response (`X-Frame-Options: DENY` and `Content-Security-Policy: frame-ancestors 'none'`).

Each classification request handles up to 40 items. At most one retry per item. ARB_MAX_CALLS defaults to 12 per run including retries, with a range of 0–100. Zero or invalid input disables model calls. This limits requests. Dollar cost depends on the model, input and output. Missing usage costs are shown as unavailable. Turning on a source requests a refresh. Scheduled jobs run independently of the browser.

History, desk and dashboard actions run locally. Watches, tasks, backfill logs, identity decisions and regulatory/distribution review fields stay in the private archive. Private business CSV figures stay out of the wire, weekly brief, dashboard and trends. Weekly downloads include watch matches and task details. Keep them private. Notes, review reasons, manually entered identity fields and research evidence URLs stay out of model requests. A corrected headline is explicitly displayed in local HTML and RSS. The server omits search query strings from request logs. Private data remains unencrypted on disk.

## Recovery

| Symptom | First action |
|---|---|
| Missing page but saved JSON exists | `arb render` |
| Missing or damaged edition | `arb restore good` previews the last-good edition |
| Bad settings or lost reader decisions | `arb restore` lists local snapshots |
| Missing key or server | `arb doctor`, then check .env and the installed service |
| Partial or failed refresh | Check Settings or `arb status` for failed sources, model limits and last edition. Retry with `arb build` when appropriate. |
| Partial · no reported lead | A quiet news day: nothing new to lead with, so the previous page stays up. No action and no failure notification. |
| ABC filings failing | `arb log` names the skipped list. Check that `pdftotext` is installed (`brew install poppler`) and that dfa.arkansas.gov answers. The rest of the wire still runs. |
| No eligible lead | Check pins, hidden items, enabled feeds and age. An older edition remains available; classified stories, seen IDs and history from the run are still saved (`data/held.json`) so items are not billed twice. |
| Notification: Refresh failed | `arb status`, then `arb log`. You get one more notification when it works again. |
| Notification: Backup failed | `arb log` names the reason, usually a disconnected drive. The refresh itself still ran. |
| Interrupted write | The next cooperating read or write rolls back the journal. Preserve data/.journal.json if recovery reports an error. |

`arb restore good` preserves current reader decisions and the brewery database. Run `arb restore good --apply` to apply it. For a named backup, `arb restore ID` validates and previews, then prints the exact apply command. A named restore replaces preferences, votes, hidden stories, the saved edition and seen IDs. If the snapshot includes SQLite history or the brewery database (`data/breweries.sqlite3`), it validates and replaces those too, including watchlists, follow-ups and brewery links. Legacy snapshots, last-good recovery and `--history-only` restores preserve the current brewery database; legacy snapshots and last-good recovery also preserve current research. Each apply saves a safety copy first (including the brewery database when present) and rebuilds HTML and RSS with current eligibility rules. If the snapshot has no eligible lead, the restore rolls back. A safety copy of already damaged data may itself be unreadable.

For an expired edition, preview `arb restore ID --history-only`. Add `--apply` to replace just the research archive, preserving the current wire and reader preferences. This replaces newer research too. Use the printed safety copy to undo. Older snapshots without SQLite cannot restore research.

The first refresh of each day saves an automatic snapshot (its ID ends in `-auto`) and keeps the newest 30. Manual and safety snapshots are never pruned. To also keep a copy off this disk, create a folder on an external drive or in iCloud Drive and add it to .env, for example `ARB_BACKUP_DIR="/Volumes/Backup/arbrew"`. If the folder is missing, you get a notification and nothing is created. The brewery database is also exported as text to `data/breweries.sql` on every change and is rebuilt from it if the database file goes missing.

Snapshots live in data/backups/ with owner-only file permissions. They contain private data and are unencrypted. They omit .env, code, source definitions, overrides, logs and generated public files. Copy snapshots and your separately maintained source and override configurations to protected external storage for disk-loss recovery. Place an exported snapshot back in data/backups/ under its original ID to preview it. Local snapshots alone cannot cover a lost disk.

## Start and stop

The supplied launchd jobs target Ryan's current macOS paths and require .env for the installed server. Check the paths before using them on another machine. Install once for login startup and refreshes at 06:30, 12:30 and 17:30 local time. Installation enables scheduled provider usage.

```sh
mkdir -p ~/Library/LaunchAgents
cp scripts/com.ryanjohnson.thearbrew.*.plist ~/Library/LaunchAgents/
for j in server refresh; do
  launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.ryanjohnson.thearbrew.$j.plist
done
```

Stop both jobs for this login with the following command.

```sh
for j in server refresh; do
  launchctl bootout gui/$(id -u)/com.ryanjohnson.thearbrew.$j
done
```

## Maintenance

Change [spec.md](spec.md) before code. Verify a new RSS feed returns useful items before adding it to config/sources.yaml. Order determines source preference. Set pin_top_lead or suppress in config/overrides.yaml. Keep names unique and within 40 characters. Generated files and private reader state are ignored by Git.

The pipeline in scripts/ingest.py uses models.py for validation, reader.py for preferences and locks, storage.py for rollback and snapshots, health.py for refresh diagnostics and ops.py for offline maintenance. scripts/history.py owns the private SQLite event history, revisions and reading position. scripts/desk.py derives the decision views and handles local watches and tasks. scripts/connectors.py reads public source formats. scripts/research.py handles intake, archive versions, comparisons and private imports. scripts/backfill.py stages bounded historical ABC PDFs. scripts/insights.py derives the offline research dashboard, source alerts, county coverage, market trends and pairwise identity review. scripts/filings.py turns ABC brewery filings into wire entries. scripts/brews.py checks the Arkansas ABC monthly permit list for brewery changes and scripts/brewdb.py maintains data/breweries.sqlite3 (with diffable SQL export in data/breweries.sql). scripts/places.py renders the offline Arkansas map view for the current edition and active brewery permits. scripts/server.py serves the local interface. Scheduled, web and command-line builds share one build lock. Test recovery, scripts and research in isolation with `uv run pytest -q tests/test_recovery.py tests/test_scripts.py tests/test_history.py tests/test_desk.py tests/test_research.py tests/test_insights.py tests/test_places.py tests/test_brews.py tests/test_brewdb.py tests/test_filings.py`.
