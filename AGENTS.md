# AGENTS.md — The AR Brew

`spec.md` is the contract. Change the spec first, then the code.

- Operating intent: production-quality personal tool. Local, single user. No accounts, hosting or deployment unless Ryan asks. Short commands and low typing are requirements (`scripts/arb`, README).
- Gate: `uv run pytest -q`.
- `data/frontpage.json`, `data/seen.json`, `public/index.html`, `public/feed.xml` are generated. Do not hand-edit.
- Add a feed in `config/sources.yaml` (verify it returns items first; file order is rank). Pin or suppress a story in `config/overrides.yaml`.
- Private research lives in `data/history.sqlite3`. Use the reader lock and rollback journal. Never hand-edit, stage or send research notes to a provider. Watches, leads and private weekly exports must stay local. See `docs/history.md` and `docs/decision-desk.md`.
- Phases 5–6 research, ABC backfill and dashboard views are explicit and separate from wire refresh, except the filings source and scheduled `arb brews` (spec §2.3, §7.4). See `docs/research.md` and `docs/dashboard.md`. Keep private imports, snapshots and previews out of Git, logs and model inputs. Public Arkansas ABC monthly brewery snapshots (`data/ar-breweries-YYYY-MM.csv`), research seeds (`data/brewery-details.csv`) and the maintained brewery directory (`data/breweries.sqlite3`) are separate from private history and never hold owner names, phone numbers or private notes. Test offline with `uv run pytest -q tests/test_research.py tests/test_insights.py tests/test_brews.py tests/test_brewdb.py tests/test_filings.py`.
- Reader files (`config/me.yaml`, `data/feedback.json`, `data/hidden.json`) are Ryan's.
- `.env` holds the OpenRouter key. Never print or commit it.
- Engine ported from `../thenwareport`; the local `spec.md` governs all behavior. See README for offline recovery and privacy.

<!-- gitnexus:start -->
# GitNexus — Code Intelligence

This project is indexed by GitNexus as **thearbrew** (392 symbols, 1082 relationships, 33 execution flows).

> Index stale? Run `node .gitnexus/run.cjs analyze --index-only` from the project root — it auto-selects an available runner. No `.gitnexus/run.cjs` yet? Bootstrap with `npx`, `bunx`, or `pnpm dlx` — e.g. `bunx gitnexus@latest analyze` (npm 11 npx crash; #1939).

## Always Do

- **MUST run impact before editing.** Use `impact({target: "symbolName", direction: "upstream"})` or `node .gitnexus/run.cjs impact "symbolName" --direction upstream --repo .`; report callers, processes, and risk. Never substitute grep for graph analysis.
- **MUST analyze graph changes before committing.** Use `detect_changes({scope: "all"})` (MCP) or `node .gitnexus/run.cjs detect-changes --scope all --repo .` (CLI fallback). `partial: true` or `truncated: true` is not a clean check — a zero means unseen, not unaffected; re-run it. For regression review: `detect_changes({scope: "compare", base_ref: "main"})` or `node .gitnexus/run.cjs detect-changes --scope compare --base-ref "main" --repo .`.
- MUST warn on HIGH/CRITICAL `risk` pre-edit; never use `riskSharedAxes` to waive a HIGH/CRITICAL `risk` warning. Compare File/symbol: MCP File omits axes; Graph-RAG expands File.
- **MUST treat `risk: UNKNOWN` as unresolved, not as low.** An empty caller set is not evidence the symbol is unused — it can also mean the callers are not resolvable by the index (plain-object property access, dynamic dispatch, cross-language calls). `impact` pairs `UNKNOWN` with a `riskNote` saying so. Confirm with a text search before treating the symbol as safe to change or delete; do not proceed on the strength of a zero.
- **MUST use `query({search_query: "concept"})` for concepts/flows, `context({name: "symbolName"})` for a named symbol, or `impact` for blast radius, on read-only callers, dependencies, imports, or execution flow.** Graph first; text search only for empty/`UNKNOWN`/literals.
- For security review, `explain({target: "fileOrSymbol"})` lists taint findings (source→sink flows; needs `analyze --pdg`).

## Never Do

- NEVER edit a function, class, or method before MCP/CLI impact analysis.
- NEVER ignore HIGH or CRITICAL risk warnings from impact analysis, and never read `UNKNOWN` as an all-clear — it means the walk could not answer, which is the one verdict that requires confirming by other means.
- NEVER rename symbols with find-and-replace — use `rename` which understands the call graph.
- NEVER commit before MCP/CLI graph change analysis.

## Resources

| Resource | Use for |
| --- | --- |
| `gitnexus://repo/thearbrew/context` | Codebase overview, check index freshness |
| `gitnexus://repo/thearbrew/clusters` | All functional areas |
| `gitnexus://repo/thearbrew/processes` | All execution flows |
| `gitnexus://repo/thearbrew/process/{name}` | Step-by-step execution trace |

## CLI

| Task | Read this skill file |
| --- | --- |
| Understand architecture / "How does X work?" | `.claude/skills/gitnexus-exploring/SKILL.md` |
| Blast radius / "What breaks if I change X?" | `.claude/skills/gitnexus-impact-analysis/SKILL.md` |
| Trace bugs / "Why is X failing?" | `.claude/skills/gitnexus-debugging/SKILL.md` |
| Rename / extract / split / refactor | `.claude/skills/gitnexus-refactoring/SKILL.md` |
| Tools, resources, schema reference | `.claude/skills/gitnexus-guide/SKILL.md` |
| Index, status, clean, wiki CLI commands | `.claude/skills/gitnexus-cli/SKILL.md` |

<!-- gitnexus:end -->
