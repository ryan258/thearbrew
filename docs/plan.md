> Historical port checklist. See [the current contract](../spec.md) and [operations guide](../README.md) for phases 1–6. See [sources and measurements](research.md) for Phase 5 and [historical research and source alerts](dashboard.md) for Phase 6. See the [decision desk](decision-desk.md) for Phase 4 workflows. See [industry history](history.md) for the SQLite migration.

# Plan: port the wire to The AR Brew

Spec: `../spec.md`. Executed inline, one session.

1. Copy engine, templates and tests from thenwareport. Not: data, pulse, review UI, calendars, git.
2. Delete SEC, Form D, BLS, meetings and indicators from code, template and tests.
3. Retarget: columns `board`/`rules`/`on_tap`, 14-day window, 72h lead window, prompt, titles, port 8788.
4. Add `outlet` (Google News publisher) with a test. Tests green.
5. `config/sources.yaml` from feeds verified live; first real build.
6. `arb` command (not `brew`: that is Homebrew), launchd server + refresh jobs, check the page in a browser.
