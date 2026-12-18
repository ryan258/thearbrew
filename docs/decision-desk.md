# Decision desk · Phase 4

[Operating guide](../README.md) · [Research and corrections](history.md) · [Contract](../spec.md)

Use [Sources](research.md) to check permits and capture official or company evidence. Only promoted inbox leads and wire stories (including ABC `Filing` items from The Board, which enter history Unreviewed and never count toward footprint totals until reviewed) reach the desk. Private operating figures stay separate.

## A short daily routine

1. Open [the desk](http://localhost:8788/desk) with `arb desk`. Check the latest refresh result. Read due items and rule deadlines first. A quiet queue says only that nothing recorded is due.
2. Open a source before acting. **Review evidence** shows its original report and timeline. **Follow event** watches that development, including linked coverage. **Check tomorrow** creates an editable check immediately. **Add follow-up** lets you set the account, reason, date and task before saving.
3. Open `arb leads` to resume. Use **Done**, **Snooze 7 days** or **Reopen**. For a recorded outcome, edit the follow-up and save the outcome before marking it done. Completing research never changes a business stage.
4. Use `arb week` for a planning review. Print from your browser or download the private text brief. Continue to use `arb changes` for the separate Caught up cursor.

The desk reads existing research. It never contacts a prospect, fetches a source, runs a model, schedules notifications or clears a reading position. Follow-ups are visible when you open the tool. A source link opens the original external site when you choose it.

## Competitive footprint

[Footprint](http://localhost:8788/footprint) compares two inclusive periods using Central calendar dates. Choose From and Through. The previous period has the same length and ends the day before From. The default is seven dates through today. Open a count to see the supporting events for both periods. Archived edition days reflect saved edition timestamps, which cannot establish complete coverage.

| Category | Required review | Counting unit per period |
|---|---|---|
| Opening or expansion | Operating | Distinct site |
| Closure | Closed | Distinct site |
| Relocation | Confirmed | Distinct site |
| Temporary pause | Confirmed | Distinct site |
| Ownership | Confirmed | Independent event with organization or site |

Every counted record needs an occurrence date and review citation. Linked reports use the main event. Repeat reports for a qualifying site are listed together. A site may appear in separate categories or periods. An undated announcement or unreviewed Board item belongs among the leads below the counts. That section includes all dates. Treat a kitchen tenant separately from a host brewery. Corrections can change both periods because the comparison uses the latest reviewed facts.

Use city, county, territory, organization, channel, stage and citation filters to narrow records. Search also checks headlines, source text and structured fields. A place filter requires recorded geography. Use text search for a town named only in a headline. An empty result can mean coverage is missing. These figures cannot measure total statewide activity, profitability or market share.

## Regulatory monitoring

[Rules](http://localhost:8788/rules) includes unclassified reports from The Rules and reviewed Rule events. Select **Review evidence**, choose **Rule**, and record the jurisdiction, procedural step, document number, affected activity, exceptions, deadline, official URL, effective date and next check when supported. Save with a reason. The timeline and Undo retain prior review values.

For example, keep a council resolution separate from evidence of when an ordinance takes effect. Leave unsupported dates empty. Enter a dated follow-up to find the governing text. A deadline stays visible when its associated task is snoozed or completed. Clear a resolved deadline in Review, or update the stage when justified. Withdrawn and closed records leave the deadline queue. Official URLs are entered by the reader. The tool does not independently verify legal effect.

## Distribution

[Distribution](http://localhost:8788/distribution) surfaces reviewed Distribution records, entered distributors and possible distribution headlines. Use one development per documented relationship. Record the brewery, brands, distributor, territory, channel, start and end dates. Set exclusivity only with supporting evidence. Unspecified exclusivity remains unknown.

Current coverage requires a Distribution event, Confirmed stage, citation, brand, distributor, territory, channel and start date. Future starts are upcoming. End dates are inclusive. A past end is ended. A missing end date means no end was recorded. Disputed and withdrawn relationships are flagged. Missing information stays unverified. A single store sighting cannot establish statewide availability.

## Watchlist and opportunities

- [Watchlist](http://localhost:8788/watch) accepts an event, organization, distributor, place or keyword. A research page can follow its recorded organization in one action. Matches use case-insensitive whole words or phrases in the corresponding fields and source text, including linked reports, never fragments of a word. They explain the field or source match. Similar names need review. Unfollow disables a watch. Restore enables it again. Watches do not affect impact, ranking or Caught up.
- [Follow-ups](http://localhost:8788/opportunities) gives each event one editable task. Choose an event in the queue or use **Plan follow-up** on the research page. The original evidence and current event stage stay linked. An account can be a prospect, partnership or research subject. A change in stage is visible on the same task. There is no automatic conversion or outreach.
- Tasks sort by due date with completed items last. Snooze advances seven days from the later of today and the existing due date. A snoozed task returns to Open when due. Reopen sets today as the due date. Changes from a stale form are rejected. Saving a task sets the research resume point.

## Weekly brief

[Weekly brief](http://localhost:8788/week) groups updates by event over seven Central dates. Previous seven days steps back one period. The change section uses the date evidence or a review entered the archive. A newly imported article may have been published earlier. The footprint section uses occurrence dates. Pending decisions, active deadlines, watches and review values reflect current state even on an earlier brief. A corrected headline appears with the event's current evidence. For the original record, open the timeline.

The text download contains source links, local research links, matched watch terms and open task details. Keep it private. Free-form research notes and review reasons are excluded. Browser printing uses the same HTML brief with controls hidden. No brief file is written to the public directory.

## Storage and recovery

Rules and territory fields share the existing event review JSON and revision history. Watches and tasks use private settings in data/history.sqlite3. Old events work with empty optional fields. History snapshots include the new state. Restoring an older history snapshot replaces later watches and tasks too. Preview first and preserve the safety copy. Pausing history also pauses the desk. See [backup and restore](../README.md#recovery).

The decision tools use local evidence only. See [sources and measurements](research.md) for Phase 5 external research sources and quantitative indicators, and [historical research and source alerts](dashboard.md) for Phase 6 ABC archive backfill and the offline research dashboard. Run the focused tests with `uv run pytest -q tests/test_desk.py`.
