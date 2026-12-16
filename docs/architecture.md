# Architecture

```mermaid
flowchart TD
  Data[User supplied trainer JSON / raw save] --> Import[Validated adapters]
  Manual[Reviewed manual run] --> Domain[Immutable Pydantic domain contracts]
  Import --> Domain
  Domain --> Support[Central support preflight]
  Support --> Engine[Pure damage + explicit turn pipeline]
  AI[Source-derived opponent scoring] --> Engine
  Player[One-turn survival policy] --> Engine
  Engine --> Simulation[Seeded trials + trace aggregation]
  Simulation --> Search[Bounded team / campaign / encounter analysis]
  Search --> API[FastAPI / CLI]
  API --> Storage[SQLAlchemy immutable snapshots / results]
```

`domain.py` owns validation. `catalog.py` contains small original move/type facts;
bulk external teams are not embedded in source. `trainer_evidence.py` holds compact
original factual checks for 16 teams; `stats.py` reconstructs their stats and personality. `support.py` is the shared decision
boundary. Unknown effects are errors rather than neutral substitutions.

`mechanics.py` is pure arithmetic. `engine.step` accepts actions and an injected
RNG and returns a new state plus events. `run_battle` owns a seeded Python RNG and
the turn loop. `actions.py` owns legal actions, `trainer_ai.py` owns opponent
scoring and its marginal distribution, and `policy.py` owns player ranking.
`simulation.py` preflights once, derives independent trial seeds and aggregates.
`planning.py` bounds candidate count, roster shortlist, horizon and wall-clock time.

Adapters depend inward. Core modules do not import FastAPI, SQLAlchemy or Alembic.
Pydantic is a domain validation dependency, not a transport dependency. CLI/API
use the same calculations; API request envelopes are separate from domain types.

Run edits are new `(run_id, revision)` rows. Unique keys make concurrent revision
claims fail. Analysis rows store normalized request/result JSON, versions and seeds.
Library browsing selects only each run's latest revision and returns bounded
summaries with ID cursors. Historical snapshots remain immutable and separately
addressable; retrieving one does not change the current run or its death ledger.
PostgreSQL is the container target; SQLite permits verified native development
when Docker is unavailable. Neither adapter stores raw save uploads. Migration
0002 adds extracted save drafts and review audits. `save_review.py` maps known
numeric identities and requires a decision for every record. A conditional draft
claim and new-run snapshot commit together, preventing replay or partial imports.

## Request lifecycle

The React client uses same-origin HTTP. FastAPI verifies request shapes, resolves
the trainer and takes a snapshot of the input. Direct analysis endpoints finish
within a request. Simulations can also enter a bounded queue in `jobs.py`.
A single worker checks cancellation between trials via `work_control.py`. It
persists the complete analysis under a lock before publishing success. Live
handles expire on restart or eviction. The database keeps completed analyses.

Run one API process. The native launcher serves the Vite build alongside the API.
In Compose, nginx serves those assets and forwards `/api/` to FastAPI. Native
installations and the self-contained demo use SQLite. The regular Compose stack
uses PostgreSQL. The service assumes a single trusted local owner and has no
authentication. Keep it on loopback and avoid logging save contents.

See [ADR 0001](decisions/0001-scope-and-data.md) for scope and source decisions.
