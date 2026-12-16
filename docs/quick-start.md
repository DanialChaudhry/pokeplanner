# Your first PokePlanner battle

## On a Windows computer that already has PokePlanner set up

1. Open the project folder and double-click **Start PokePlanner.cmd**.
2. Leave the black window open. Once startup finishes, open
   [http://127.0.0.1:8000](http://127.0.0.1:8000) in a browser.
3. Choose **Try a demo → 5v5 · Medium**. No save file or run is required.
4. Compare Graveler’s Earthquake against Aipom, then click **Golbat** under
   **Your team**. Earthquake now shows **Immune**. Select Tackle on the
   opponent's side to inspect another move.
5. Choose **Jump to results and replay**. Compare **Strength** with **Switch
   to Golbat**. In the replay, choose either opening to see the same trial.
6. Return to the planner, choose Golbat and Wing Attack, then press **Simulate**.
   Your custom result appears. Leading with Golbat lets the trainer see it before
   picking an attack. Switching on turn one can catch an attack meant for Aipom.
7. To use a saved roster, open **Dashboard → demo-training → Battle** and
   choose **Synthetic sparring partner**. Expand **Matchup planner**, select
   Surf, choose **Set opening** and then **Simulate battle**.
8. In the planner, try changing Piplup’s HP from 32 to 3. Check the opponent’s
   Quick Attack and choose **Reset HP and stages** to restore saved values.
   The preview never edits your run. Use **Roster → Edit → Apply member →
   Save run** for a persistent change.
9. Press Ctrl+C in the server window to stop. Demo changes persist in
   `data/demo.db`. Only untouched copies of the old starter example get an
   updated full-health revision. Your edits and prior revisions are preserved.

## First setup on another computer

**With Docker Desktop** open a terminal in the extracted project folder and run
`docker compose -f compose.demo.yaml up --build`. Wait for the containers to
start and open [the demo on port 8080](http://127.0.0.1:8080). Follow steps
3–8. Ctrl+C stops it. This installation stores its own data in a Docker volume.

**Without Docker** install Python 3.12 and Node.js 24, with both available on
PATH. In File Explorer open the project, right-click empty space and choose
**Open in Terminal**. Run these PowerShell commands one line at a time.

```powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.lock
.venv/Scripts/python.exe -m pip install --no-deps -e .
npm.cmd install --global pnpm@11.25.0
cd frontend
pnpm.cmd install --frozen-lockfile
pnpm.cmd build
cd ..
.venv/Scripts/python.exe scripts/serve_local.py --demo
```

After this first setup, use the double-click launcher. For developer commands,
activate the environment with `.\.venv\Scripts\Activate.ps1` or use the
executable paths shown above. On macOS or Linux use `.venv/bin/python`,
`npm` and `pnpm` instead.

## Use a real trainer catalog

Get a permitted copy of `platinum_trainers.json` from the
[trainer repository](https://github.com/OttoTonsorialist/pkmn_gen_four_trainer_data).
Place the file in the ignored `data` folder. With the demo stopped, run these
commands from the project folder.

```powershell
.venv/Scripts/platinum.exe import-trainers data/platinum_trainers.json
.venv/Scripts/python.exe scripts/serve_local.py
```

Import writes `data/trainers.json` and `data/trainers.coverage.json`.
If you already imported the catalog, only the second command is needed.
Open [the app](http://127.0.0.1:8000). Your normal library is separate from the
demo and uses `data/platinum.db` unless you configure `DATABASE_URL`.

Choose **New run**, give it an ID, add members with their actual stats and PP,
review HP and living status, then save. Alternatively, open **Save review** with
a copy of a [supported raw layout](save-import.md). Keep your draft ID. Mark
each record for inclusion or exclusion. Verify all calculated fields, especially
boxed Pokémon. A stored death is permanent. Search **Battle** for `pt-1` to try
a supported trainer. The app will explain any unsupported parts of your team.

## PostgreSQL deployment for local use

After importing the catalog, copy `.env.example` to `.env` if it does not already
exist. Set a private alphanumeric `POSTGRES_PASSWORD` before the first startup.
Run `docker compose up --build` and open [port 8080](http://127.0.0.1:8080).
The API documentation is on [port 8000](http://127.0.0.1:8000/docs). Run
`docker compose down` to stop and keep the PostgreSQL volume. The demo, native
and PostgreSQL installations have separate libraries.

## If something goes wrong

- **The page cannot connect.** Leave the server open and check the port. If 8000
  is busy, run `.venv/Scripts/python.exe scripts/serve_local.py --demo --port 8001`.
- **The trainer list is empty.** Check the import report and restart the server
  after changing the trainer file. Clear the search and support filters.
- **A simulation times out.** Try fewer trials. For a turn limit, inspect the
  moves for a stalled matchup. The app discards partial results.
- **Another revision was saved.** Compare both versions before reapplying edits.
  Reloading the latest version discards unsaved changes.
- **The save is rejected.** Keep the original untouched. Use manual entry if its
  size, layout or checksums fail validation.
