# API v1

Start with `platinum init-db` then `platinum serve`; native binding is localhost:8000.
The catalog path is `TRAINER_PATH` (default `data/trainers.json`). Catalog changes
require restart. Interactive schemas and examples are at `/docs`; OpenAPI `/openapi.json`.

| Route | Purpose |
|---|---|
| GET `/api/v1/health` | Process health/version |
| GET `/api/v1/ready` | Database schema readable, loaded trainer count |
| GET `/api/v1/support` | Scope and central support registry |
| GET `/api/v1/metadata` | Small canonical species/move/ability catalog for entry and review |
| GET `/api/v1/trainers?supported_only=true&major_only=true&query=rival` | Search by name, ID, location or species; support and computed source evidence |
| GET `/api/v1/trainers/{id}` | Normalized trainer and provenance |
| PUT `/api/v1/runs/{id}` | Create revision 1, or append latest revision + 1 |
| GET `/api/v1/runs/{id}` | Latest run snapshot |
| GET `/api/v1/runs?limit=25&after={id}` | Latest-run summaries, stable ID order, `next_after` cursor |
| GET `/api/v1/runs/{id}/revisions?limit=25&before={revision}` | Saved revision summaries, newest first, `next_before` cursor |
| GET `/api/v1/runs/{id}/revisions/{revision}` | Immutable historical snapshot |
| POST `/api/v1/imports/saves` | Raw bytes to persistent extracted draft with suggestions and missing fields |
| GET `/api/v1/imports/saves/{draft_id}` | Reopen draft and inspect review audit |
| POST `/api/v1/imports/saves/{draft_id}/review` | Explicit per-record decisions, atomically create a new reviewed run |
| POST `/api/v1/trainer-actions/score` | Source-derived score trace |
| POST `/api/v1/player-actions/recommend` | Ranked legal actions and component risks |
| POST `/api/v1/battles/simulate` | Seeded Monte Carlo, persisted result |
| POST `/api/v1/teams/recommend` | Bounded team/lead comparison |
| POST `/api/v1/campaigns/analyze` | Conditional horizon comparisons |
| POST `/api/v1/counterfactuals/analyze` | Compare loss of a living member |
| POST `/api/v1/encounters/evaluate` | Conditional expected capture value |
| GET `/api/v1/analyses/{id}` | Stored request/result and reproducibility metadata |

## End-to-end example (PowerShell)

```powershell
$env:TRAINER_PATH = 'examples/synthetic-trainers.json'
# In one terminal: .venv/Scripts/platinum serve
$run = Get-Content examples/run.json -Raw
Invoke-RestMethod http://127.0.0.1:8000/api/v1/runs/example -Method Put -ContentType application/json -Body $run
$battle = Get-Content examples/battle.json -Raw | ConvertFrom-Json
$request = @{ player=$battle.player; trainer_id='synthetic-1'; budget=@{ trials=100; seed=42 } } | ConvertTo-Json -Depth 20
Invoke-RestMethod http://127.0.0.1:8000/api/v1/battles/simulate -Method Post -ContentType application/json -Body $request
```

Decision requests contain `player` and `trainer_id`; simulation adds `budget`.
Team requests contain `run_id`, `trainer_id`, and optional `SearchBudget`.
Campaign substitutes `trainer_ids` and accepts `consecutive` (default false); counterfactual adds `pokemon_id`. Encounters
adds `routes` (id/method/time/weighted Pokemon slots) and optional `duplicate_clause`. An omitted or null override inherits the saved run rule.
Schemas reject extra fields and non-finite/range-invalid values.

Application errors: `{"problems":[{"code":"UNSUPPORTED_ITEM","path":"...","message":"..."}]}`.
Validation/support/censor errors are 422, missing records 404, revision conflicts
409, body limit 413. The raw body cap is 2 MiB even without Content-Length.
FastAPI schema errors use its standard `detail` shape.

Run/history pages contain `items` and a nullable next cursor. Page sizes are 1–100;
an empty library returns an empty page, while history of a missing run returns 404.
Summaries include current revision, review status, cap, ruleset, roster-location
counts and UTC save time. Browsing does not lock the library: new runs before the
current cursor appear after refreshing from the start. Revision history has an
immutable descending cursor. To recover from a 409, fetch the latest snapshot,
reconcile the user's edits, and submit latest revision + 1. Reading an old snapshot
never grants permission to revive or remove a previously recorded dead Pokemon.

Analyses have a time budget of at most 60 seconds. The service stores completed
analyses and excludes partial results, cancellations and one-turn rankings.
Readiness reports database status and the number of loaded trainers. An empty
catalog still permits run editing.

Trainer listings include `matchup_check_required`. For a multi-member opponent,
`supported` describes trainer-only checks; every analysis also checks the actual
player team and may return `UNSUPPORTED_SWITCH_MATCHUP`. See [scope](opponent-teams.md).

## Asynchronous simulation jobs

1. POST the same body as a synchronous battle to `/api/v1/jobs/simulations`.
   A 202 response includes an `id`, a status and `progress` with completed and total trials.
2. Poll `GET /api/v1/jobs/{id}`. Expect queued, running or cancelling until
   the job reaches succeeded, failed or cancelled. Failures include `problems`.
3. To stop early, use `POST /api/v1/jobs/{id}/cancel`. Check the returned
   state because a completed result can win the race with cancellation.
4. On success, use `GET /api/v1/analyses/{analysis_id}` to load the persisted
   request and result. `failure_scenarios` aggregates first losses across trials.
   `failure_paths` keeps up to three example trace tails. Use `seed_text` for
   exact 64-bit trial seeds in JavaScript.

Run one API worker. Up to eight jobs can be pending, including the running job.
A full queue returns 429. The process keeps up to 128 handles, evicting completed
ones as needed. Restarted or expired jobs return 404. Planning is synchronous.

## Practice and replay

`GET /api/v1/demos` lists synthetic matchups. `POST /api/v1/demos/{index}`
runs every lead plus scenario-specific openings for 64 trials each with base seed 42 and stores the results
in one transaction. Each result includes an analysis ID, ordered trial outcomes
and an example index for each observed result category.

Use `POST /api/v1/demos/{index}/plan` with `{"lead":"golbat","move":0}`
for a custom lead and zero-based move slot in demo 5. The server resolves
the member from the practice lineup and returns one replayable result in
an array. No team data from the browser replaces the original scenario.

`POST /api/v1/matchups/preview` accepts `player` and `opponent` as individual
Pokémon objects. It validates each combatant and returns legal moves, 16
normal rolls, critical rolls when possible, and KO probability at current HP.
The damage percentages use maximum HP. The `order` matrix uses returned move
indices, player first. Values are `player`, `opponent` or `tie`. This isolated
exchange does not simulate trainer AI or certify the rest of the team.
The endpoint writes no analysis or run.

For regular simulations, optionally include `"opening":{"kind":"move","slot":0}`
or a switch with a zero-based team slot. The policy resumes after turn one.
`GET /api/v1/analyses/{analysis_id}/trials/{index}` reconstructs a single trial
from its stored teams, opening, budget and derived seed. Replay requires
matching engine, policy, ruleset and data versions and a saved trainer snapshot.
The API returns actions in execution order, including skipped moves. Forced
replacements appear at the start of the next turn.

### Worst-roll replay

Use `?mode=crits` or `?mode=no-crits` on the trial URL. The chosen lead
and any explicit opening are preserved. The player rolls 85 without crits
and enemy hits roll 100 with crits whenever allowed or none, respectively.
The proof search applies a single sequence of moves and switches to every
reachable trainer choice, speed order and accuracy outcome. A single death
disqualifies that sequence. The search retains five plans per turn, up to
24 ongoing states per plan, 1,400 transitions and 40 turns. Dropping a plan
cannot certify it. The guarantee applies only to those fixed damage conditions.

If no proof is found, a separate search keeps 14 states per turn for up to
60 turns. Victories rank by survivors, likelihood of the particular sequence
of random events, then remaining HP. This heuristic can miss better lines.
A replay shows one branch. The odds on each turn are conditional on reaching
that state. They are not a probability of winning the whole battle.
