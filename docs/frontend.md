# PokePlanner frontend

The browser is a React client for FastAPI. Vite builds static assets. The native
launcher serves those files on the API origin. In Compose, nginx serves the
interface and proxies `/api/` to the internal API.

## Reading order

1. `main.jsx` owns navigation, the run library, editable and saved snapshots, and
   conflict recovery. `RunDesk.jsx` shows revision history and roster filters.
2. `PokemonForm.jsx` and `SaveImport.jsx` share manual and imported record editing.
   The API supplies the verified catalog. Source identity fields are locked for
   imported records. Users opt into derived boxed stats and supply current health.
3. `AnalysisControls.jsx` supplies the trainer search and budget fields.
   `BattleDesk.jsx` sends party order and controls to the API.
   `useSimulationJob.js` polls the server, handles cancellation and can reconnect
   using a job ID stored in the browser tab.
4. `Matchup.jsx` serves both the saved-run battle screen and `Practice.jsx`.
   It sends pairs to the preview API, cancels stale calculations and keeps
   temporary HP, stat stages and notes local. Only a chosen lead and move
   can be applied to the original team. `Replay.jsx` loads individual trials.
5. `Results.jsx` presents returned probabilities, intervals, versions and traces.
   `Planning.jsx` handles both campaign modes, counterfactuals and encounters.
   All battle calculations and eligibility decisions are checked on the server.

Shared labels, alerts, empty states and expandable evidence live in
`components.jsx`. The stylesheet defines the dark surface, mint primary actions,
amber warnings, focus outlines, grids and narrow-screen table labels. A percentage
is always available as text alongside a visual bar.

## Development

Install the Python project and frontend dependencies using the
[quick start](quick-start.md). From the root, run the disposable development API.

```powershell
.venv/Scripts/python.exe frontend/scripts/test_api.py
```

In another terminal run `cd frontend`, then `pnpm dev`. Open
[port 5173](http://127.0.0.1:5173). The development proxy points to the temporary
server on 8011. Stop both processes before running Playwright. The browser suite
starts its own servers and refuses to reuse an existing one.

```sh
pnpm format:check
pnpm test
pnpm build
pnpm exec playwright install chromium
pnpm test:e2e
```

Vitest and Testing Library cover input validation, derived values, API errors,
uncertainty and 64-bit trial seeds. Playwright uses real HTTP and migrated SQLite
for manual entry, concurrent edits, jobs, team search, planning, save review and
the full-health and low-HP comparison, switches and custom replays. Screenshots are saved under `frontend/.artifacts/`. The axe
scan covers the battle and matchup interfaces and does not replace keyboard or screen-reader review.

## Changing contracts

From the repository root with the Python environment active, run
`python frontend/scripts/contracts.py` after changing request models. Commit the
generated JSON schema snapshot alongside the code. Verify with
`python frontend/scripts/contracts.py --check`. Prettier skips generated files.
Runtime validation remains authoritative in the backend.
