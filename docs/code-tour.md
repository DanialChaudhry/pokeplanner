# Code tour and learning guide

## Start here: 15 minutes

Read the README's scope warning (2 min), run the canonical CLI example (3 min),
read `src/platinum/domain.py` (5 min), then follow `simulation.simulate` into
`engine.run_battle` (5 min). The program answers a conditional question: what
happens with this reviewed team, supported trainer, implemented player policy
and seed distribution? It does not promise a cartridge-perfect recommendation.

An HTTP simulation enters `api.SimulationRequest`; Pydantic validates its shape.
The catalog resolves `trainer_id`. `simulation.simulate` checks support, hashes
normalized inputs and loops over trial seeds. `engine.run_battle` chooses both
sides' actions, then `step` returns the next immutable state. Aggregation produces
metrics; `storage.Repository.save_analysis` persists the request/result transaction.

## Repository map and reading order (15 min)

| Read | Module/directory | Owns | May depend on |
|---|---|---|---|
| 1 | `domain.py` | Immutable validated contracts | Pydantic, standard library |
| 2 | `catalog.py`, `support.py` | Original facts, fail-closed scope | Domain |
| 3 | `mechanics.py` | Pure integer damage/outcome distribution | Catalog/domain |
| 4 | `actions.py`, `trainer_ai.py`, `policy.py` | Legal actions, trainer modules, player ranking | Mechanics |
| 4a | `stats.py`, `trainer_evidence.py` | Primary-source team checks | Domain/catalog |
| 5 | `engine.py` | Turn ordering, transitions, seeded battles | Domain/policies |
| 5a | `matchups.py`, `demos.py` | Single-hit comparisons and synthetic scenarios | Mechanics, engine, support, simulation |
| 6 | `simulation.py` | Trials, provenance, uncertainty | Engine/support |
| 7 | `planning.py` | Team, horizon, counterfactual, encounter calculations | Simulation |
| 8 | `importers.py`, `raw_save.py`, `saves.py` | Untrusted input and drafts | Domain/support |
| 9 | `api.py`, `cli.py` | Transport envelopes and commands | Services/storage |
| 10 | `storage.py`, `migrations/` | Snapshots, analysis records, schema | SQLAlchemy/Alembic |
| 11 | `tests/`, `scripts/`, `examples/` | Evidence, quality, repeatable fixtures | Public interfaces |

Domain/engine modules must never import HTTP/database adapters. `replace` rebuilds
and validates immutable models; raw Pydantic `model_copy(update=...)` bypasses
validation and is intentionally avoided.

## Concepts in plain language (5 min)

A move definition says what Water Gun does. A Pokemon move slot says how much PP
that individual has left. A Run describes campaign ownership and permanent deaths;
a Battle describes temporary active slots, HP and stages. A policy chooses an
action; the engine determines what that action actually does. Trainer scoring
recreates selected opponent rules; simulation samples their consequences. The
player policy uses a survival objective. An adapter translates files/HTTP/database
rows into these same domain contracts.

## One turn walkthrough (10 min)

Open `examples/battle.json`. The synthetic player's Water Gun has power 40,
SpA 20 at level 10 against SpD 8. Base damage is 14; a roll of 85 gives 11,
then STAB gives 16. This order is regression-tested, including critical stage
handling. It is not an example copied from an external trainer dataset.

`trainer_scores` starts Tackle, Growl and Quick Attack at 100; no Basic condition
fires at neutral stages, so they tie. At player attack stage -6, Growl becomes 90.
`select_opponent` draws among the tied maximum actions, without maximizing damage.
`rank_player` ranks Water Gun first in the canonical state. If the opponent draws
Quick Attack, priority puts it first despite its lower speed.

`step` records speed ties, PP consumption through the resulting state, miss rolls,
damage roll/critical/HP, stat changes and faint events. A fainted actor loses its
pending action. A player switch resets departing stages and changes the target
before the opponent attack. Forced replacement occurs between turns. Use
`run_battle(player, trainer, seed)` in a Python session to inspect the entire trace.

## Follow a click through the app

Open `frontend/src/BattleDesk.jsx` and find `simulation.start`. The form sends
the chosen party in lead order, a trainer ID and a trial budget. The hook in
`useSimulationJob.js` remembers the job ID in the tab. Follow the server through
`api.py`, `jobs.py` and `simulate`. Inspect `control.check()` before and after a
battle to see where cancellation takes effect. On success the hook retrieves the
immutable request and result together. This keeps a saved analysis tied to the
right roster even if the editor changes. `Results.jsx` renders the server's
probabilities, confidence intervals and first losses.

For a concrete experiment, edit the training run to 3 HP, seed 42 and 256 trials. Expand
the first loss and follow the priority attack. Repeat at full HP. Compare the
one-turn ranking with the sampled battle outcome and explain why the prediction
can change even though the opponent's move distribution stays the same.

## Monte Carlo walkthrough (5 min)

`trial_seed` deterministically derives separate streams. Thirty trials and a fixed
base seed produce exactly the same aggregates and failure traces each time;
runtime differs. `wilson` reports intervals even when all trials win. More trials
reduce sampling uncertainty but cannot fix an incorrect mechanic. A turn limit is
censoring, so the request fails rather than counting it as a loss. See
`tests/test_analysis.py` and `docs/benchmark.json`.

## Optimization walkthrough (7 min)

`eligible` enforces review, living status and cap. `recommend_teams` reports
unsupported omissions, shortlists twelve, enumerates bounded combinations/leads,
simulates, then ranks component metrics lexicographically. The fixture in
`test_bounded_team_search_beats_fragile_baseline` demonstrates why a healthy
candidate beats an otherwise similar near-fainted one. This does not establish
optimality across every roster; early truncation and noisy rankings are disclosed.

## Campaign and encounters (7 min)

`campaign` has two modes. Conditional analysis searches for a team for each
trainer from the same starting roster. It leaves the joint probability blank.
Follow `_consecutive_battles` to see how a second mode samples a single party
across an ordered series, removing losses and carrying current HP and PP.
Each trial uses five seed positions so adding a fight never changes earlier draws. `death_counterfactual` marks one currently living
member dead in an immutable copy. `encounters` evaluates weighted marginal
deathless-win improvement after adding each potential capture, removes consumed
routes and optionally renormalizes duplicate species. Capture success and supplied
stats are assumptions, not measured encounter probabilities.

## Save import (8 min)

`raw_save.extract_save` rejects wrong sizes, checks footer identity/CRC, selects
coherent latest blocks and scans party plus PC. `decode_pk4` decrypts with checksum
and personality streams, verifies the Pokemon checksum and reverses block order.
It extracts numeric identifiers and known party stats. Unknown boxed stats remain
null. The returned records are unreviewed and cannot be passed to simulation as a
Run. The HTTP adapter adds canonical suggestions and unresolved fields through
`save_review.py`. Explicit per-record decisions become a new Run through an
atomic database transaction; missing metadata still needs manual completion. Read
[save-import](save-import.md) before adding format coverage or using a real save.

## API, database and containers (8 min)

API request models are in `api.py`; calculations reside elsewhere. Run PUT appends
a revision; a unique composite database key protects concurrent writes. A dead
member cannot disappear or return alive in a subsequent snapshot. Analysis records
include request and computed evidence; team results retain the full input snapshot.
Alembic defines the run, analysis and save import tables, independent of SQLite/PostgreSQL dialect.

Compose starts PostgreSQL, waits for readiness, runs migrations and starts Uvicorn
as a non-root user. Localhost API exposure is deliberate. No Docker runtime was
available for local verification. See [API guide](api.md) for actual requests.

## Testing tour (8 min)

Run `python scripts/quality.py`. Unit/regression cases are in
`test_domain_engine.py`; Hypothesis checks stage and untrusted-input bounds.
`test_analysis.py` checks deterministic aggregates/uncertainty; `test_adapters.py`
checks HTTP/storage/migrations. `test_raw_save.py` writes independent synthetic
binary fixtures. `test_more_invariants.py` covers failures, planning and CLI.

To add a regression, first write the smallest state that triggers the bug, freeze
its seed if random, and assert the rule/outcome that should hold. Attach a pinned
source location or independent hand calculation. Do not freeze an output merely
because the current implementation produced it.

## Support/failure model (4 min)

Check a trainer's coverage report, then check all actual player state with preflight.
An accepted move alone does not make an unsupported ability safe. Errors preserve
machine-readable code/path/message. Search explicitly lists candidates it omits.
Unsupported inputs, budgets and censoring never yield plausible-looking probabilities.

## Safe modification recipes (10 min)

1. **Move effect:** verify primary Gen IV behavior; add a catalog definition, pure
   arithmetic/transition handler, support conditions and boundary tests. Only then
   allow preflight to accept it. Update the matrix and source map.
2. **AI rule:** cite the pinned script label; construct an isolated qualifying and
   nonqualifying state; add score deltas and random-distribution tests. Do not
   enable a whole module based on one handler.
3. **Trainer field:** add an explicit domain field, validate source shape, retain
   unknown values, and add malformed/unsupported importer fixtures.
4. **Endpoint:** define a request envelope; call an existing application function;
   add TestClient success/error coverage and document response provenance.
5. **Policy priority:** edit `rank_player` or `metrics_key`, bump policy version,
   compare against the old canonical fixture and document strategy changes.
6. **Save format:** implement an isolated parser, size/layout/integrity checks,
   independent legal fixtures and mandatory review. Never infer a dead-box mapping.

## Debugging cookbook (5 min)

- Reproduce with the stored normalized inputs, versions and base seed; derive a
  failure's trial seed with `trial_seed` or use the reported seed directly.
- Inspect `trainer_scores` before blaming mechanics. Inspect `step` with fixed
  actions before blaming policy. Read the first divergent event, not only final HP.
- Query `/api/v1/analyses/{id}` for persisted requests/results. Poll live simulations at `/api/v1/jobs/{id}`.
- A 409 means reload the run and increment its revision. A support error means
  implement/verify the missing effect, not delete its guard.
- Database readiness failures: verify DATABASE_URL, migrations and file directory
  for SQLite; for containers use `docker compose logs db api` and health status.
- API has Uvicorn access logs; traces are the detailed engine diagnostic. Do not
  add raw save logging to debug imports.

## Glossary and exercises (10–20 min)

STAB: same-type attack bonus. PP: remaining move uses. Stage: temporary stat multiplier.
Deathless win: victory with no selected team member fainted. Wipe: all selected
members fainted. Counterfactual: separately labeled changed-roster comparison.
Monte Carlo: repeated random trials. Wilson interval: binomial sampling interval.
Censoring: a trial stopped before its outcome. Adapter: I/O translation boundary.
Provenance: where data came from and how to reproduce its use.

Exercises: (1) Change only the seed and predict which fields remain identical.
(2) Set attack stage -6 and verify only Growl's Basic score changes.
(3) Give an unsupported item and verify no probability is emitted.
(4) Add a dead roster member and verify recommendations never contain its ID.
(5) Flip a synthetic save byte and identify which checksum rejects it.
(6) Add one meaningful critical-rounding regression with a hand-calculated result.
