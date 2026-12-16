# Implementation and verification

PokePlanner is a local planner for a restricted subset of Platinum singles. The
native demo runs without external trainer files. The imported catalog supports
selected early fights. No full-story or competitive accuracy claim is made.

## Local verification on December 16, 2026

| Check | Evidence |
| --- | --- |
| Python 3.12 | Ruff formatting and lint, strict mypy, 344 tests passed with 91% statement coverage |
| React client | Frozen pnpm install, 8 Vitest tests, production Vite build, matching API schemas |
| Browser | 10 Playwright tests passed across 1440×1000 and 390×844 Chromium viewports, including axe scans of the battle screen and matchup planner |
| Startup | Fresh SQLite migrations, local HTTP, run revisions, simulation retrieval, demo launcher and built frontend passed |
| Trainer input | 928 rows, 200 unused, 17 normalized, 16 matched, 10 trainer checks passed |
| Save data | Synthetic decoder/review tests and [pinned source checks](save-fact-verification.json) |
| Performance | [1,000 trials](benchmark.json) in about 0.62 seconds on the small full-HP synthetic example |

A clean copy of the earlier 119-file build passed a frozen offline frontend
install and build, both startup checks and all Python tests using the existing
Python environment. Starlette emitted one test-client deprecation warning.

Read the [single-opponent](early-trainer-validation.json),
[two-opponent](two-opponent-validation.json) and [six-opponent](six-opponent-validation.json)
reports for 256 trials per supported trainer with the documented test parties.
The reports exercise integration. They cannot validate cartridge accuracy by
themselves. The benchmark's team search examines one candidate and cannot be
extrapolated to large rosters.

## What works

- Manual roster editing, permanent deaths, review decisions, immutable run
  history, duplicate-species settings, encounter tracking and level caps.
- Nine full-health practice matchups using 32 species and 31 moves, all-lead
  opening comparisons, custom lead and move trials and full seeded turn replays.
- A two-sided matchup planner for practice teams and saved runs with HP and
  stage adjustments, move order, damage rolls and one-hit KO probabilities.
- Trainer search, source evidence, guarded replacement logic, ranked actions,
  team and lead search and a cancellable simulation queue.
- Seeded outcomes, Wilson intervals, first-loss summaries, trace examples and
  versioned inputs for investigating unexpected results.
- Independent team comparisons or consecutive fixed-party campaigns, hypothetical
  loss of a living member and conditional encounter value.

## Outstanding verification and limits

1. Run the [workflow](../.github/workflows/quality.yml) on a clean Linux runner.
   PostgreSQL, both Compose stacks and the hosted workflow are unverified locally.
2. Compare permitted, sanitized retail saves with an independent reference before
   expanding the [experimental import claim](save-import.md).
3. Extend move, ability, trainer and item coverage with independent expected
   results. Most trainers, late bosses, status, weather and general switching
   remain outside the [support matrix](mechanics-support.md).
4. The player policy is a one-turn heuristic. Search is bounded and the campaign
   model has no automatic progression, healing or leveling. Encounter tables
   are entered by the user. Only battle simulations have live cancellation.

See [quick start](quick-start.md) for setup and [code tour](code-tour.md) for
the path from a user action to a stored result.
