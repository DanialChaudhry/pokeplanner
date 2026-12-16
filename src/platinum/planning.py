"""Budgeted team/lead search and conditional campaign/encounter estimates."""

from itertools import combinations
from time import perf_counter
from typing import Annotated, cast

from pydantic import Field

from platinum.domain import Model, Pokemon, Run, Stages, Trainer, reject, replace
from platinum.engine import run_battle
from platinum.replacements import matchup_problems
from platinum.simulation import Budget, simulate, trial_seed, wilson
from platinum.support import pokemon_problems, preflight


class SearchBudget(Model):
    team_size: Annotated[int, Field(ge=1, le=6)] = 3
    max_candidates: Annotated[int, Field(ge=1, le=32)] = 8
    trials: Annotated[int, Field(ge=1, le=1000)] = 32
    seed: Annotated[int, Field(ge=0, le=2**63 - 1)] = 0
    max_seconds: Annotated[float, Field(gt=0, le=60)] = 30


def metrics_key(result: dict[str, object]) -> tuple[float, ...]:
    """Order candidates by wipe risk, deathless wins, total wins and expected losses."""
    return (
        cast(float, result["wipe_probability"]),
        -cast(float, result["deathless_win_probability"]),
        -cast(float, result["win_probability"]),
        cast(float, result["expected_deaths"]),
    )


def eligible(run: Run) -> tuple[Pokemon, ...]:
    """Select living members under the level cap from a reviewed roster."""
    if not run.reviewed:
        raise reject("REVIEW_REQUIRED", "Confirm run state before strategic analysis")
    return tuple(p for p in run.roster if p.eligible and p.level <= run.level_cap)


def recommend_teams(run: Run, trainer: Trainer, budget: SearchBudget) -> dict[str, object]:
    """Compare a bounded set of team and lead combinations on shared trial seeds."""
    start = perf_counter()
    pool = eligible(run)
    supported = tuple(
        p for p in pool if not pokemon_problems(p, p.id) and not matchup_problems((p,), trainer)
    )
    excluded = [p.id for p in pool if p not in supported]
    if not supported:
        raise reject("NO_ELIGIBLE_TEAM", "No supported, living Pokemon under the level cap")

    # Bound combinatorics before enumeration. Simple, deterministic feature ordering.
    ordered = sorted(
        supported,
        key=lambda p: (-(p.hp + p.stats.attack + p.stats.special_attack + p.stats.speed), p.id),
    )
    shortlist = ordered[:12]
    size = min(budget.team_size, len(shortlist))

    candidates: list[tuple[Pokemon, ...]] = []
    # Bench order stays fixed. Each lead counts against the shared candidate budget.
    for team in combinations(shortlist, size):
        for lead in team:
            candidates.append((lead,) + tuple(p for p in team if p.id != lead.id))
            if len(candidates) >= budget.max_candidates:
                break
        if len(candidates) >= budget.max_candidates:
            break

    ranked: list[dict[str, object]] = []
    for team in candidates:
        remaining = budget.max_seconds - (perf_counter() - start)
        if remaining <= 0:
            raise reject("BUDGET_EXCEEDED", "Team search exceeded request budget")
        result = simulate(
            team,
            trainer,
            Budget(trials=budget.trials, seed=budget.seed, max_seconds=min(60, remaining)),
        )
        ranked.append({"team": [p.id for p in team], "lead": team[0].id, "metrics": result})

    def rank_key(row: dict[str, object]) -> tuple[float, ...]:
        """Extract the simulation metrics used to order candidate teams."""
        metrics = row["metrics"]
        assert isinstance(metrics, dict)
        return metrics_key(metrics)

    ranked.sort(key=rank_key)
    return {
        "input": {
            "run": run.model_dump(mode="json"),
            "trainer": trainer.model_dump(mode="json"),
            "budget": budget.model_dump(),
        },
        "recommended": ranked[0],
        "alternatives": ranked[1:],
        "candidates_evaluated": len(ranked),
        "excluded_unsupported": excluded,
        "shortlist_omissions": [p.id for p in ordered[12:]],
        "runtime_seconds": perf_counter() - start,
        "assumptions": [
            "Bounded heuristic candidate subset; no global optimality claim",
            "Equal trial budgets and shared trial seeds for candidate comparison",
            "Ranking: wipe, deathless win, win, expected deaths",
            "Selection on noisy estimates; inspect overlapping confidence intervals",
        ],
    }


def _consecutive_battles(
    run: Run, trainers: tuple[Trainer, ...], budget: SearchBudget
) -> dict[str, object]:
    """Sample whole paths with a fixed party. Only survivors enter the next fight."""
    deadline = perf_counter() + budget.max_seconds
    party = tuple(p for p in eligible(run) if p.location == "party")
    if not party:
        raise reject("NO_ELIGIBLE_TEAM", "Add a living party member under the level cap")
    for trainer in trainers:
        preflight(party, trainer)

    wins = [0] * len(trainers)
    deathless = 0
    for trial in range(budget.trials):
        survivors = party
        for index, trainer in enumerate(trainers):
            # A fixed stride keeps earlier fights reproducible when the horizon grows.
            seed = trial_seed(budget.seed, trial * 5 + index)
            state, _, outcome = run_battle(survivors, trainer, seed)
            if perf_counter() > deadline:
                raise reject("BUDGET_EXCEEDED", "Campaign exceeded the total time budget")
            if outcome == "timeout":
                raise reject("CENSORED_BATTLE", "A campaign battle reached the turn limit")
            if outcome == "wipe":
                break

            # A wipe breaks the loop, so this counts paths that cleared every fight
            # through this one. The denominator includes trials that ended earlier.
            wins[index] += 1
            survivors = tuple(replace(p, stages=Stages()) for p in state.player if p.hp)
        else:
            deathless += len(survivors) == len(party)

    return {
        "mode": "consecutive",
        "input": {
            "run": run.model_dump(mode="json"),
            "trainers": [trainer.model_dump(mode="json") for trainer in trainers],
            "budget": budget.model_dump(),
        },
        "trials": budget.trials,
        "party": [p.id for p in party],
        "battles": [
            {
                "trainer": trainer.id,
                "name": trainer.name,
                "reached": wins[i - 1] if i else budget.trials,
                "cleared": wins[i],
                "cumulative_probability": wins[i] / budget.trials,
                "ci95": wilson(wins[i], budget.trials),
            }
            for i, trainer in enumerate(trainers)
        ],
        "joint_campaign_probability": wins[-1] / budget.trials,
        "deathless_probability": deathless / budget.trials,
        "assumptions": [
            "Living party members under the level cap start in roster order. No box swaps.",
            "HP and PP carry over. Fainted members leave permanently. Stages reset between fights.",
            "No healing or leveling. A wipe ends the trial. Saved runs stay intact.",
        ],
    }


def campaign(
    run: Run, trainers: tuple[Trainer, ...], budget: SearchBudget, *, consecutive: bool = False
) -> dict[str, object]:
    """Compare independent team choices or follow one party through consecutive fights."""
    if not 1 <= len(trainers) <= 5:
        raise reject("INVALID_HORIZON", "Choose one to five battles")
    if consecutive:
        return _consecutive_battles(run, trainers, budget)

    start = perf_counter()
    battles: list[dict[str, object]] = []
    for trainer in trainers:
        remaining = budget.max_seconds - (perf_counter() - start)
        if remaining <= 0:
            raise reject("BUDGET_EXCEEDED", "Campaign exceeded total request budget")
        # Each matchup starts from the same snapshot and may pick a different team.
        # Only the consecutive mode follows one roster across fights.
        battles.append(
            {
                "trainer": trainer.id,
                "analysis": recommend_teams(run, trainer, replace(budget, max_seconds=remaining)),
            }
        )

    return {
        "battles": battles,
        "joint_campaign_probability": None,
        "assumptions": [
            "Each battle uses the supplied initial HP/PP/roster independently",
            "No assumed healing, leveling, item replenishment or death propagation",
            "Per-battle conditional estimates are not a campaign success probability",
        ],
    }


def death_counterfactual(
    run: Run, pokemon_id: str, trainer: Trainer, budget: SearchBudget
) -> dict[str, object]:
    """Value of removing a living member. Never resurrects a dead Pokemon."""
    if pokemon_id not in {p.id for p in eligible(run)}:
        raise reject("INVALID_COUNTERFACTUAL", "Choose a living, eligible Pokemon")

    baseline = recommend_teams(run, trainer, replace(budget, max_seconds=budget.max_seconds / 2))
    depleted = replace(
        run,
        roster=tuple(
            replace(p, hp=0, location="dead") if p.id == pokemon_id else p for p in run.roster
        ),
    )

    if not eligible(depleted):
        alternative: dict[str, object] = {"no_eligible_team": True}
    else:
        alternative = recommend_teams(
            depleted, trainer, replace(budget, max_seconds=budget.max_seconds / 2)
        )

    return {
        "label": "COUNTERFACTUAL: loss of a currently living Pokemon",
        "pokemon": pokemon_id,
        "available": baseline,
        "unavailable": alternative,
        "assumptions": ["Compare conditional estimates; not a causal whole-campaign probability"],
    }


class EncounterSlot(Model):
    pokemon: Pokemon
    probability: Annotated[float, Field(gt=0, le=1)]


class Route(Model):
    id: str
    method: str
    time: str
    slots: Annotated[tuple[EncounterSlot, ...], Field(min_length=1, max_length=20)]


def encounters(
    run: Run,
    routes: tuple[Route, ...],
    trainer: Trainer,
    budget: SearchBudget,
    duplicate_clause: bool = False,
) -> dict[str, object]:
    """Expected marginal deathless-win improvement, conditional on successful capture."""
    if not 1 <= len(routes) <= 5 or sum(len(r.slots) for r in routes) > 20:
        raise reject("ENCOUNTER_BUDGET", "At most five routes and twenty slots")
    start = perf_counter()

    def evaluate(candidate: Run) -> float:
        """Estimate the recommended team's deathless win rate within the remaining time."""
        remaining = budget.max_seconds - (perf_counter() - start)
        if remaining <= 0:
            raise reject("BUDGET_EXCEEDED", "Encounter analysis exceeded request budget")
        result = recommend_teams(candidate, trainer, replace(budget, max_seconds=remaining))
        best = result["recommended"]
        assert isinstance(best, dict)
        return float(best["metrics"]["deathless_win_probability"])

    base = evaluate(run)
    owned = {p.species_id for p in run.roster}
    ranking: list[dict[str, object]] = []

    for route in routes:
        if abs(sum(s.probability for s in route.slots) - 1) > 1e-8:
            raise reject("INVALID_ENCOUNTERS", "Route probabilities must sum to one")
        if route.id in run.consumed_encounters:
            continue

        slots = [
            s for s in route.slots if not duplicate_clause or s.pokemon.species_id not in owned
        ]
        # With duplicate rerolls, the remaining slots share all the probability.
        # Keep their original total so callers can see how often a reroll is needed.
        total = sum(s.probability for s in slots)
        value = 0.0
        if slots and len(run.roster) >= 546:
            raise reject("ROSTER_FULL", "No free slot for another capture")

        for slot in slots:
            if slot.pokemon.id in {p.id for p in run.roster}:
                raise reject("DUPLICATE_ID", "Encounter Pokemon needs a new unique ID")
            if not slot.pokemon.eligible:
                raise reject(
                    "INELIGIBLE_ENCOUNTER", "Capture candidate must be living and reviewed"
                )
            if slot.pokemon.level > run.level_cap:
                raise reject("INELIGIBLE_ENCOUNTER", "Capture candidate exceeds the level cap")
            preflight((slot.pokemon,), trainer)

            # Add the capture to the box so the search can decide whether to bring it.
            candidate = replace(run, roster=run.roster + (replace(slot.pokemon, location="box"),))
            value += slot.probability / total * (evaluate(candidate) - base)
        ranking.append(
            {
                "route": route.id,
                "expected_deathless_improvement": value,
                "eligible_probability_mass": total,
            }
        )

    ranking.sort(key=lambda r: -cast(float, r["expected_deathless_improvement"]))
    return {
        "duplicate_clause": duplicate_clause,
        "routes": ranking,
        "baseline": base,
        "assumptions": [
            "Conditional on successful capture at supplied level/stats/moves",
            "Reroll owned species until an eligible encounter appears"
            if duplicate_clause
            else "Already owned species remain eligible",
            "Species-only duplicates; evolution-family clauses unsupported",
            "Available routes/progression are caller supplied; simulation noise applies",
        ],
    }
