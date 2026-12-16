"""Versioned local HTTP adapter. Domain errors remain identical across interfaces."""

import asyncio
import os
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import FastAPI, Query, Request
from fastapi.responses import JSONResponse, Response
from pydantic import Field

from platinum import ENGINE_VERSION
from platinum.catalog import SPECIES_NAMES
from platinum.demos import DEMO_BUDGET, SCENARIOS, scenarios
from platinum.domain import Action, Battle, Identifier, Model, Pokemon, Run, Trainer, reject
from platinum.engine import run_battle
from platinum.importers import read_json
from platinum.jobs import JobManager, JobSnapshot
from platinum.matchups import MatchupRequest, preview
from platinum.planning import (
    Route,
    SearchBudget,
    campaign,
    death_counterfactual,
    encounters,
    recommend_teams,
)
from platinum.policy import rank_player, trainer_decision
from platinum.save_review import SaveReview, metadata, prepare_draft, reviewed_run
from platinum.simulation import Budget, simulate, simulation_versions, trial_seed
from platinum.storage import Repository, database_engine
from platinum.stress import best_opening, guaranteed_line
from platinum.support import preflight, registry, trainer_problems
from platinum.trainer_evidence import evidence


class DecisionRequest(Model):
    player: Annotated[tuple[Pokemon, ...], Field(min_length=1, max_length=6)]
    trainer_id: str


class SimulationRequest(DecisionRequest):
    opening: Action | None = None
    budget: Budget = Budget()


class DemoOpening(Model):
    lead: Identifier
    move: Annotated[int, Field(ge=0, le=3)]


class TeamRequest(Model):
    run_id: str
    trainer_id: str
    budget: SearchBudget = SearchBudget()


class CampaignRequest(Model):
    run_id: str
    consecutive: bool = False
    trainer_ids: Annotated[tuple[str, ...], Field(min_length=1, max_length=5)]
    budget: SearchBudget = SearchBudget()


class EncounterRequest(TeamRequest):
    routes: Annotated[tuple[Route, ...], Field(min_length=1, max_length=5)]
    duplicate_clause: bool | None = None


class CounterfactualRequest(TeamRequest):
    pokemon_id: str


def create_app(
    repository: Repository | None = None, trainers: tuple[Trainer, ...] | None = None
) -> FastAPI:
    """Build the local API around a trainer catalog, a repository and one job queue."""
    from platinum.domain import AnalysisError

    repo = repository or Repository(database_engine())
    if trainers is None:
        path = Path(os.environ.get("TRAINER_PATH", "data/trainers.json"))
        rows = read_json(path) if path.exists() else []
        if not isinstance(rows, list):
            raise reject("INVALID_CATALOG", "Trainer catalog must be a JSON array")
        trainers = tuple(Trainer.model_validate(row) for row in rows)

    catalog = {t.id: t for t in trainers}
    jobs = JobManager(repo)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        """Stop background work before releasing database resources owned by the app."""
        try:
            yield
        finally:
            await asyncio.to_thread(jobs.close)
            if repository is None:
                repo.engine.dispose()

    app = FastAPI(
        title="PokePlanner - Pokémon Platinum",
        version=ENGINE_VERSION,
        lifespan=lifespan,
        description="Local, support-gated Gen IV analysis. "
        "Narrow source-derived subset; inspect /api/v1/support.",
    )

    @app.exception_handler(AnalysisError)
    async def analysis_error(request: Request, exc: AnalysisError) -> JSONResponse:
        """Map domain failures to HTTP status codes while preserving field-level details."""
        codes = {p.code for p in exc.problems}
        status = (
            404
            if "NOT_FOUND" in codes
            else 409
            if codes & {"REVISION_CONFLICT", "IMPORT_ALREADY_REVIEWED"}
            else 429
            if "JOB_QUEUE_FULL" in codes
            else 503
            if "JOB_SERVICE_CLOSED" in codes
            else 422
        )
        return JSONResponse(
            status_code=status, content={"problems": [p.model_dump() for p in exc.problems]}
        )

    @app.middleware("http")
    async def limit_body(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        """Enforce the upload limit and make the buffered body available to the route."""
        # Buffer only up to the cap, including requests without Content-Length.
        body = bytearray()
        async for chunk in request.stream():
            body.extend(chunk)
            if len(body) > 2 * 1024 * 1024:
                return JSONResponse(status_code=413, content={"code": "INPUT_TOO_LARGE"})

        request._body = bytes(body)
        return await call_next(request)

    def trainer(id_: str) -> Trainer:
        """Resolve a catalog ID or report that the trainer has not been imported."""
        if id_ not in catalog:
            raise reject("NOT_FOUND", "Trainer not imported")
        return catalog[id_]

    def persist(kind: str, request: Model, result: dict[str, object]) -> dict[str, object]:
        """Save the request and result together, including the opponent needed for replay."""
        snapshot = request.model_dump(mode="json")
        if isinstance(request, SimulationRequest):
            snapshot["trainer"] = trainer(request.trainer_id).model_dump(mode="json")
        return {
            **result,
            "analysis_id": repo.save_analysis(kind, snapshot, result),
        }

    @app.post("/api/v1/matchups/preview")
    def preview_matchup(request: MatchupRequest) -> dict[str, object]:
        """Calculate move ranges and turn order for a hypothetical pair of combatants."""
        return preview(request)

    @app.get("/api/v1/demos")
    def demos() -> list[dict[str, object]]:
        """List the practice teams and opening decisions available for comparison."""
        return scenarios()

    @app.post("/api/v1/demos/{index}")
    def compare(index: int) -> list[dict[str, object]]:
        """Compare all built-in openings for one practice battle using shared trial seeds."""
        return run_demo(index)

    @app.post("/api/v1/demos/{index}/plan")
    def plan_demo(index: int, custom: DemoOpening) -> list[dict[str, object]]:
        """Simulate a specific lead and first move from the selected practice team."""
        return run_demo(index, custom)

    def run_demo(index: int, custom: DemoOpening | None = None) -> list[dict[str, object]]:
        """Run paired trials, check both damage scenarios and rank the saved openings."""
        if not 0 <= index < len(SCENARIOS):
            raise reject("NOT_FOUND", "Unknown practice matchup")

        scenario = SCENARIOS[index]
        rival = scenario.trainer(index)
        output: list[dict[str, Any]] = []
        analyses = []
        choices = (
            [scenario.custom_opening(custom.lead, custom.move)] if custom else scenario.choices()
        )

        for label, player, opening in choices:
            result = simulate(player, rival, DEMO_BUDGET, opening)
            request = SimulationRequest(
                player=player, trainer_id=rival.id, opening=opening, budget=DEMO_BUDGET
            )
            snapshot = {**request.model_dump(mode="json"), "trainer": rival.model_dump(mode="json")}
            analyses.append(("simulation", snapshot, result))

            # Even a perfect sample can miss a rare reply. Only the separate search
            # can establish a deathless line for the chosen damage settings.
            guarantees = {
                mode: guaranteed_line(
                    player, rival, DEMO_BUDGET.max_turns, mode == "crits", opening
                )
                is not None
                for mode in ("crits", "no-crits")
            }
            output.append(
                {
                    "move": label,
                    "lead": player[0].id,
                    "guarantees": guarantees,
                    "custom": bool(custom),
                    **result,
                }
            )

        for row, key in zip(output, repo.save_analyses(analyses), strict=True):
            row["analysis_id"] = key

        # A deathless plan that covers enemy critical hits ranks ahead of sampled win rates.
        return sorted(
            output,
            key=lambda r: (
                r["guarantees"]["crits"],
                r["win_probability"],
                r["deathless_win_probability"],
            ),
            reverse=True,
        )

    @app.get("/api/v1/analyses/{analysis_id}/trials/{index}")
    def replay(
        analysis_id: str, index: int, mode: Literal["trial", "crits", "no-crits"] = "trial"
    ) -> dict[str, object]:
        """Recreate a seeded trial or search for a win under fixed damage rolls."""
        record = repo.get_analysis(analysis_id)
        snapshot = record["request"]
        if record["kind"] != "simulation" or "trainer" not in snapshot:
            raise reject(
                "REPLAY_UNAVAILABLE", "Run a new simulation to capture the trainer for replay"
            )

        # Replays regenerate events from a seed. A policy or mechanics change
        # can alter which random draws get consumed, even for the same teams.
        if record["result"]["versions"] != simulation_versions():
            raise reject("REPLAY_UNAVAILABLE", "Run a new simulation using the current engine")

        rival = Trainer.model_validate(snapshot["trainer"])
        request = SimulationRequest.model_validate(
            {k: v for k, v in snapshot.items() if k != "trainer"}
        )
        if not 0 <= index < request.budget.trials:
            raise reject("NOT_FOUND", "Choose a trial from this simulation")
        preflight(request.player, rival)

        seed = trial_seed(request.budget.seed, index)
        recommendation = None
        line = None
        if mode == "trial":
            final, events, outcome = run_battle(
                request.player,
                rival,
                seed,
                request.budget.max_turns,
                request.opening,
                detailed=True,
            )
        else:
            line = guaranteed_line(
                request.player, rival, request.budget.max_turns, mode == "crits", request.opening
            )
            final, events, outcome, recommendation = best_opening(
                request.player,
                rival,
                request.budget.max_turns,
                mode == "crits",
                line,
                request.opening,
            )

        # Replacements happen between turns. Group each one with the next
        # turn's commands so the replay shows who is active before they act.
        for event in events:
            if event["event"] == "replacement":
                turn = event["turn"]
                assert isinstance(turn, int)
                event["turn"] = turn + 1

        return {
            "seed": str(seed) if mode == "trial" else None,
            "recommendation": recommendation,
            "guaranteed": line is not None,
            "player": request.player,
            "opponent": rival.team,
            "names": {
                p.id: SPECIES_NAMES.get(p.species_id, p.id) for p in request.player + rival.team
            },
            "events": events,
            "outcome": outcome,
            "turns": final.turn,
            "survivors": [p.id for p in final.player if p.hp],
        }

    @app.get("/api/v1/health")
    def health() -> dict[str, object]:
        """Report the engine version so callers can check that the API is running."""
        return {"status": "ok", "version": ENGINE_VERSION}

    @app.get("/api/v1/ready")
    def ready() -> dict[str, object]:
        """Check access to the migrated database and report the trainer count."""
        return {"database": repo.ready(), "trainers": len(catalog)}

    @app.get("/api/v1/support")
    def support() -> dict[str, object]:
        """Describe supported mechanics and the lifetime of background jobs."""
        return {
            **registry(),
            "analysis_jobs": {
                "kinds": ["simulation"],
                "cancellation": "between_trials",
                "live_status_durable": False,
            },
        }

    @app.post("/api/v1/jobs/simulations", status_code=202)
    def submit_simulation(request: SimulationRequest) -> JobSnapshot:
        """Validate the matchup before reserving a slot in the simulation queue."""
        t = trainer(request.trainer_id)
        preflight(request.player, t)

        snapshot = {**request.model_dump(mode="json"), "trainer": t.model_dump(mode="json")}
        return jobs.submit(
            snapshot,
            request.budget.trials,
            lambda control: simulate(
                request.player, t, request.budget, request.opening, control=control
            ),
        )

    @app.get("/api/v1/jobs/{job_id}")
    def get_job(job_id: str) -> JobSnapshot:
        """Return the latest progress, errors or saved result ID for a live job."""
        return jobs.get(job_id)

    @app.post("/api/v1/jobs/{job_id}/cancel")
    def cancel_job(job_id: str) -> JobSnapshot:
        """Request cancellation and return the job status at the time of the request."""
        return jobs.cancel(job_id)

    @app.get("/api/v1/metadata")
    def canonical_metadata() -> dict[str, object]:
        """Supply the reference data used by the roster and import forms."""
        return metadata()

    @app.get("/api/v1/trainers")
    def list_trainers(
        supported_only: bool = False, query: str = "", major_only: bool = False
    ) -> list[dict[str, object]]:
        """Search trainer summaries and flag matchups that need a player-specific check."""
        return [
            {
                "id": t.id,
                "name": t.name,
                "location": t.location,
                "major": t.major,
                "team_summary": [
                    {
                        "species_id": p.species_id,
                        "name": SPECIES_NAMES.get(p.species_id, str(p.species_id)),
                        "level": p.level,
                    }
                    for p in t.team
                ],
                "primary_evidence": evidence(t),
                "supported": not trainer_problems(t),
                "matchup_check_required": len(t.team) > 1,
                "problems": [p.model_dump() for p in trainer_problems(t)],
            }
            for t in catalog.values()
            if (not supported_only or not trainer_problems(t))
            and (not major_only or t.major)
            and query.casefold()
            in (
                t.id
                + " "
                + t.name
                + " "
                + (t.location or "")
                + " "
                + " ".join(SPECIES_NAMES.get(p.species_id, "") for p in t.team)
            ).casefold()
        ]

    @app.get("/api/v1/trainers/{trainer_id}")
    def get_trainer(trainer_id: str) -> Trainer:
        """Load the full opposing team for a selected trainer."""
        return trainer(trainer_id)

    @app.put("/api/v1/runs/{run_id}")
    def save_run(run_id: str, run: Run) -> Run:
        """Append a run revision after checking that its ID matches the URL."""
        if run_id != run.id:
            raise reject("ID_MISMATCH", "URL and run ID differ")
        repo.save_run(run)
        return run

    @app.get("/api/v1/runs")
    def list_runs(
        limit: Annotated[int, Query(ge=1, le=100)] = 25,
        after: Identifier | None = None,
    ) -> dict[str, object]:
        """Page through the latest saved version of each run."""
        return repo.list_runs(limit, after)

    @app.get("/api/v1/runs/{run_id}/revisions")
    def list_revisions(
        run_id: str,
        limit: Annotated[int, Query(ge=1, le=100)] = 25,
        before: Annotated[int | None, Query(ge=1)] = None,
    ) -> dict[str, object]:
        """Browse one run's revision history from newest to oldest."""
        return repo.list_revisions(run_id, limit, before)

    @app.get("/api/v1/runs/{run_id}/revisions/{revision}")
    def get_revision(run_id: str, revision: int) -> Run:
        """Retrieve a historical roster and ruleset by revision number."""
        return repo.get_run(run_id, revision)

    @app.get("/api/v1/runs/{run_id}")
    def get_run(run_id: str) -> Run:
        """Open the most recent snapshot of a saved run."""
        return repo.get_run(run_id)

    @app.post("/api/v1/trainer-actions/score")
    def score(request: DecisionRequest) -> dict[str, object]:
        """Explain the opponent's opening scores, ties and move probabilities."""
        t = trainer(request.trainer_id)
        preflight(request.player, t)
        return trainer_decision(Battle(player=request.player, opponent=t.team), t)

    @app.post("/api/v1/player-actions/recommend")
    def recommend(request: DecisionRequest) -> dict[str, object]:
        """Rank the player's legal opening actions by immediate risk and damage."""
        t = trainer(request.trainer_id)
        preflight(request.player, t)
        return {"actions": rank_player(Battle(player=request.player, opponent=t.team), t)}

    @app.post("/api/v1/battles/simulate")
    def simulation(request: SimulationRequest) -> dict[str, object]:
        """Run a synchronous battle simulation and store its inputs for replay."""
        return persist(
            "simulation",
            request,
            simulate(request.player, trainer(request.trainer_id), request.budget, request.opening),
        )

    @app.post("/api/v1/teams/recommend")
    def teams(request: TeamRequest) -> dict[str, object]:
        """Compare eligible teams and leads from the saved roster."""
        return persist(
            "teams",
            request,
            recommend_teams(
                repo.get_run(request.run_id), trainer(request.trainer_id), request.budget
            ),
        )

    @app.post("/api/v1/campaigns/analyze")
    def campaigns(request: CampaignRequest) -> dict[str, object]:
        """Evaluate a sequence of trainers independently or carry survivors forward."""
        return persist(
            "campaign",
            request,
            campaign(
                repo.get_run(request.run_id),
                tuple(trainer(t) for t in request.trainer_ids),
                request.budget,
                consecutive=request.consecutive,
            ),
        )

    @app.post("/api/v1/counterfactuals/analyze")
    def counterfactuals(request: CounterfactualRequest) -> dict[str, object]:
        """Compare team recommendations before and after a hypothetical loss."""
        return persist(
            "counterfactual",
            request,
            death_counterfactual(
                repo.get_run(request.run_id),
                request.pokemon_id,
                trainer(request.trainer_id),
                request.budget,
            ),
        )

    @app.post("/api/v1/encounters/evaluate")
    def evaluate_encounters(request: EncounterRequest) -> dict[str, object]:
        """Estimate how a capture on each route could change deathless win odds."""
        run = repo.get_run(request.run_id)
        reroll = (
            run.duplicate_clause if request.duplicate_clause is None else request.duplicate_clause
        )

        return persist(
            "encounters",
            request,
            encounters(
                run,
                request.routes,
                trainer(request.trainer_id),
                request.budget,
                reroll,
            ),
        )

    @app.post("/api/v1/imports/saves")
    async def import_save(request: Request) -> dict[str, object]:
        """Parse an uploaded save into a draft that requires review before use."""
        from platinum.raw_save import extract_save

        # Persist the extracted review draft. The uploaded save bytes are only
        # needed while parsing this request.
        draft = prepare_draft(extract_save(await request.body()))
        return {**draft, "draft_id": repo.save_import(draft), "reviewed_run_id": None}

    @app.get("/api/v1/imports/saves/{draft_id}")
    def get_import(draft_id: str) -> dict[str, object]:
        """Reopen a draft with any recorded review and resulting run ID."""
        return repo.get_import(draft_id)

    @app.post("/api/v1/imports/saves/{draft_id}/review")
    def review_import(draft_id: str, request: SaveReview) -> dict[str, object]:
        """Validate the decisions, then save the review and new run together."""
        draft = repo.get_import(draft_id)
        if draft["reviewed_run_id"] is not None:
            raise reject("IMPORT_ALREADY_REVIEWED", "Draft already has a reviewed run")

        run, problems = reviewed_run(draft, request)
        repo.commit_import(draft_id, run, request.model_dump(mode="json"))

        return {
            "run": run.model_dump(mode="json"),
            "draft_id": draft_id,
            "support_problems": problems,
            "warnings": [
                "Review does not imply mechanics support or verified retail-save compatibility"
            ],
        }

    @app.get("/api/v1/analyses/{analysis_id}")
    def analysis(analysis_id: str) -> dict[str, object]:
        """Retrieve a saved analysis together with the request that produced it."""
        return repo.get_analysis(analysis_id)

    return app
