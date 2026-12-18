# Industry history · Phase 3

[Decision desk](decision-desk.md) · [Sources](research.md) · [Dashboard](dashboard.md) · [Daily commands](../README.md) · [Contract](../spec.md) · [Review and roadmap](review-2026-12-18.md) · [Original roadmap](professional-review.md)

## A short daily review

1. Run `arb changes`. Read the oldest outstanding batch, up to 50 changes. A new report, additional coverage, a changed feed entry or a review creates a timeline entry.
2. Open an event. **Save research** keeps a bookmark. **Save note and bookmark** stores your dictated note privately. **Resume here** sets a return point without requiring a note. Saving, removing a bookmark or reviewing also sets the return point.
3. Return to Changes and choose **Caught up** when ready. Only changes through the displayed sequence are acknowledged. If more arrived in the meantime they remain waiting. **Undo caught up** restores the preceding position.
4. Run `arb saved` to resume. Removing a bookmark leaves the evidence and note in History. Clear a note by saving its empty field. Old backups can still hold earlier copies.

Opening pages never advances the cursor. The initial import appears as new research. Receipt of coverage does not prove a new business event.

## Review a business development

The following process uses a fictional example. No opening is asserted.

- An expansion announcement arrives. Open **Review**. Check the name, physical site, city and source. Use **Announced** and record a short reason.
- Another publisher reports the same development. The wire can group this automatically. For a separate record, choose the original under **Link as coverage of another event**, then save the review. Original evidence remains available on each record. Clear that selection to separate them again.
- A later source documents operations. Link the new report and update the original event. Choose **Opening** or **Expansion**, then **Operating**. Enter the supporting URL, site and city. Only record dates supported by the evidence.
- For an incorrect headline, enter a neutral replacement of 15–95 characters and the reason. The local HTML and RSS show the correction for matching coverage. Original feed wording and prior review values remain available. **Undo last review** steps back one review per use, restoring the preceding values and recording the reversal.
- Use the event's note for private hypotheses. A corrected headline is visible on the wire. A review does not automatically change an article's source status or remove a duplicate from the current wire.

## How to read the directory

An organization has a stable identity based on its case-insensitive name with normalized spaces. A site adds the site name or address and city. Reuse the suggested values. Use a distinguishing name for similarly named operators, and separate addresses for distinct branches. Correcting an identity associates the event with the corresponding key. Prior associations remain in the timeline.

Aliases, owner, brands, county and jurisdiction are recorded per event. They describe the evidence at that time. No automatic ownership transfer or closure is inferred. Clear brewery expansion wording can seed a tentative identity. [Source inbox](research.md) promotions can also seed organization and location from structured records. Verify them before counting a site. Most events require manual assignment. Use History to find unassigned reports. Mark a kitchen tenant separately from a host brewery.

Directory totals count distinct sites with an evidenced, reviewed operating opening or expansion among matching independent records. A later closure does not erase the historical opening. These are neither active brewery totals nor estimates of market share. A supplied URL is a reader citation. The tool does not fetch or independently verify it.

## From research to a decision

Use **Follow event** or **Follow organization** to monitor developments. **Plan follow-up** opens a dated task with an editable reason and next step. The review form now includes regulatory details, distribution terms and a next verification step. These follow the same correction and undo rules. The [decision desk guide](decision-desk.md) explains evidence thresholds and weekly reports.

## Storage and privacy

The private data/history.sqlite3 archive contains organization and site identities, events, reports keyed by original URL IDs or source-specific research IDs, timestamped observations, review revisions, edition membership and hashes, bookmarks, notes, resume point and review cursor. News eligibility still uses the existing reader and JSON files. The archive survives expiry, source switches and Less. Search covers headlines, publishers, source evidence, research fields and notes. Earlier feed text may be unavailable.

Fresh builds capture eligible clustered coverage before column trimming, including ABC `Filing` stories from The Board (which start Unreviewed and never count toward directory or footprint totals until a review confirms a stage). A changed title or excerpt at a known URL is logged as evidence for review. The current headline remains subject to normal carry-over and editorial corrections. The archive does not reconstruct discarded articles from seen hashes. It does not store full article bodies. All review actions work without a model call.

SQLite images are loaded in memory and atomically replaced under the existing state lock. The rollback journal includes the database and pause flag. This design favors recovery and simplicity for one reader. Disk writes, temporary space and memory grow with the archive. Do not edit the database from a separate SQLite client.

## Migration and recovery

- On a new installation the first successful build starts history. For an existing edition, run `arb migrate` for an isolated rehearsal. `arb migrate --apply` creates a safety copy, imports and checks the edition IDs and reader files, and activates the resulting database and derived views. Repeating the import preserves existing research.
- `arb history-off` pauses collection and correction display, retaining the database. `arb history-on` imports the saved edition and resumes. Items that left feeds and the edition during a pause cannot be reconstructed.
- `arb doctor` checks database integrity. `arb backup` exports a named private snapshot (warning if the current edition is unreadable or missing so healthy history and brewery data are still saved). The first scheduled refresh of each local day also saves an automatic `-auto` snapshot (keeping the newest 30, with an optional `ARB_BACKUP_DIR` off-disk copy). Store a copy separately for disk-loss protection. Snapshots use checksums, not encryption. Use only your own trusted backups.
- `arb restore ID` previews the scope. `arb restore ID --history-only` previews just research (preserving the current wire, reader files and `data/breweries.sqlite3`) and still works if the current edition is unreadable or missing. Add `--apply` only for the intended replacement. The operation saves a safety copy and reimports current edition references when a readable edition exists. `arb restore good` preserves research and the brewery database.
- Keep the database, snapshots and journal outside Git. If the database is damaged, preserve a copy before attempting recovery. The last-good edition by itself cannot reconstruct research.
