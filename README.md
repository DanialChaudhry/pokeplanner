# PokePlanner · Pokémon run planning, starting with Platinum

PokePlanner helps you plan a Nuzlocke beyond the next battle. Track encounters
and losses, compare teams, and see how a decision changes your chances across
up to five upcoming fights. The local app pairs a Python simulator with a React
interface.

The long-term goal is to plan a whole Pokémon run, from starter selection
through the final battle. Today the simulator covers selected Platinum singles.
Full-story progression, broader trainer coverage and other games are future work.

**Graveler is threatening Earthquake. Should Aipom use Brick Break or switch to Golbat?**

![Matchup planner comparing Aipom's Brick Break with Graveler's Earthquake](docs/demo.png)

Brick Break is super effective and takes about a third of Graveler's HP on a
normal hit. Switching brings in Golbat before Earthquake hits, and its Flying
type makes it immune. Across the same 64 trial seeds in the synthetic 5v5 Medium
demo, the switch led to more deathless wins.

| Opening | Wins | Deathless wins |
| --- | ---: | ---: |
| Aipom uses Brick Break | 40/64 | 30/64 (46.9%) |
| Switch from Aipom to Golbat | 54/64 | 49/64 (76.6%) |

<details>
<summary>See the two opening results</summary>

![Brick Break results with 62.5% wins and 46.9% deathless wins](docs/demo-brick-break.png)

![Golbat switch results with 84.4% wins and 76.6% deathless wins](docs/demo-golbat.png)

</details>

<details>
<summary>What if you could choose a different lead?</summary>

**Lead with Psyduck.** Comparing the whole party revealed an opening with
**60 deathless wins in 64 trials (93.8%)**, the most of all seven options
tested. The Psyduck lead won 61 trials overall. The fixed-roll search found
no guaranteed deathless line under the displayed settings.

![Psyduck lead results with 93.8% deathless wins and 4.7% wipe risk](docs/demo-psyduck.png)

</details>

## Try a decision

1. Choose **Try a demo → 5v5 · Medium**. Select Golbat on your team to see
   how the opponent's damage changes. Expand a move to inspect its rolls.
2. Choose **Simulate · Golbat with Wing Attack** to add your own lead and
   opening move to the comparison. Each plan uses the same 64 trial seeds.
   Every party member is tested as a lead. Choose a critical-hit setting
   to put proven deathless plans first, then sort by simulated wins.
3. Under **Turn-by-turn replay**, change openings on the same trial. A switch
   redirects an attack selected against Aipom. Leading with Golbat lets the
   trainer choose its attack against Golbat from the start.
4. Choose **View line** to see the fixed-roll search. A guaranteed sequence
   must survive every modeled trainer choice, accuracy check and speed tie.
   A possible line can depend on luck. Expand the AI scores on any turn.

The nine synthetic singles exercises cover 1v1, 2v2, 3v3, 4v3, 2v3 and medium
and hard variants of 5v5 and 6v6. All start at full HP. The first number is
your party size. Difficulty varies with levels, team composition and moves.
For a saved run, choose **Battle**, select a trainer and expand **Matchup planner**.

## Try it locally

With Docker Compose installed, run this from the project folder.

```sh
docker compose -f compose.demo.yaml up --build
```

Open [PokePlanner](http://127.0.0.1:8080). Choose **demo-training** in the run
library, then **Battle → Synthetic sparring partner → Simulate battle**.
The demo uses SQLite, synthetic inputs and the real analysis API. Stop with
Ctrl+C. Use `docker compose -f compose.demo.yaml down` to remove the containers
while keeping the data volume.

For a native installation, follow the [Windows walkthrough](docs/quick-start.md).
It includes the full-HP comparison, a one-click launcher after setup, trainer
import, troubleshooting and the PostgreSQL stack. No ROM or save file is required.

## What you can do

- Track party, box and permanent deaths. Save revisions, set a level cap and
  duplicate-species rule, and record encounters and completed battles.
- Start manually or review an experimental 512 KiB raw save import. Confirm
  uncertain fields before creating a run.
- Search trainers, inspect their AI rules, compare opening actions and simulate
  supported battles. Cancel a live simulation or revisit a completed analysis.
- Compare teams and leads, carry HP, PP and losses through up to five fights,
  estimate the effect of losing a member and rank user-supplied encounter tables.

## Scope and evidence

The engine supports a limited subset of Generation IV singles. On the pinned
928-row trainer dataset, 16 teams matched the source checks and 10 passed trainer
mechanics checks. The selected player team must pass a separate check. Gym and
Elite Four coverage, held items, weather and non-healthy statuses remain unsupported.

The player policy ranks one turn at a time. Trials measure its performance.
Confidence intervals describe sampling uncertainty. They cannot establish game
accuracy or guarantee survival. Unsupported matchups and incomplete simulations
return errors. See the [support matrix](docs/mechanics-support.md),
[trainer AI evidence](docs/ai-coverage.md) and [save limitations](docs/save-import.md).

## How it works

| Layer | Where to start |
| --- | --- |
| Validated state and support checks | [Domain](src/platinum/domain.py) and [preflight](src/platinum/support.py) |
| Turn order, damage and AI decisions | [Battle runner](src/platinum/engine.py), [trainer AI](src/platinum/trainer_ai.py) and [player ranking](src/platinum/policy.py) |
| Interactive matchup planner | [Single-hit preview](src/platinum/matchups.py), [practice teams](src/platinum/demos.py) and [two-sided comparison](frontend/src/Matchup.jsx) |
| Reproducible experiments | [Monte Carlo trials](src/platinum/simulation.py) and [planning](src/platinum/planning.py) |
| FastAPI and persistence | [Routes](src/platinum/api.py), [job queue](src/platinum/jobs.py) and [SQLAlchemy repository](src/platinum/storage.py) |
| React client | [Application](frontend/src/main.jsx), [battle screen](frontend/src/BattleDesk.jsx) and [job polling](frontend/src/useSimulationJob.js) |

The [code tour](docs/code-tour.md) follows a turn and an HTTP request.
The [architecture](docs/architecture.md), [algorithms](docs/algorithms.md),
[API guide](docs/api.md) and [frontend guide](docs/frontend.md) cover design
decisions and development commands.

## Reproduce the checks

After [native setup](docs/quick-start.md), with the Python environment activated,
run these commands from the repository root.

```sh
platinum simulate examples/battle.json --trials 1000 --seed 20261003
python scripts/compare_demos.py
python scripts/quality.py
python frontend/scripts/contracts.py --check
python scripts/smoke_http.py
cd frontend
pnpm format:check
pnpm test
pnpm build
pnpm exec playwright install chromium
pnpm test:e2e
cd ..
python scripts/smoke_launcher.py
```

The [CLI example](examples/battle.json) and new training runs start at full HP. [Local results and remaining validation](docs/project-status.md) distinguish
completed checks from the [CI workflow](.github/workflows/quality.yml).
See also the [benchmark](docs/benchmark.json) and [contributing guide](CONTRIBUTING.md).

## Data and licensing

Original code is available under the [MIT license](LICENSE). External trainer
files, personal saves and game assets are excluded. The [source guide](docs/data-sources.md)
records the pinned revisions and project-specific trainer data permission.
This independent fan project runs on localhost without authentication. Keep the
service private and use copies of saves.
