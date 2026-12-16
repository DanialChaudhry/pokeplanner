"""Bounded Monte Carlo, independent reproducible seeds and honest censoring."""

import hashlib
import json
import math
from collections import Counter
from time import perf_counter
from typing import Annotated

from pydantic import Field

from platinum import ENGINE_VERSION, POLICY_VERSION, RULESET
from platinum.catalog import DATA_VERSION
from platinum.domain import Action, Model, Pokemon, Trainer, reject
from platinum.engine import run_battle
from platinum.support import preflight
from platinum.trainer_ai import TRAINER_POLICY_VERSION
from platinum.work_control import WorkControl


class Budget(Model):
    trials: Annotated[int, Field(ge=1, le=10000)] = 100
    seed: Annotated[int, Field(ge=0, le=2**63 - 1)] = 0
    max_turns: Annotated[int, Field(ge=1, le=500)] = 200
    max_seconds: Annotated[float, Field(gt=0, le=60)] = 15


def trial_seed(base: int, index: int) -> int:
    """Derive a reproducible 64-bit seed from a base seed and trial index."""
    # Give each trial its own random stream. A long fight in one strategy
    # then has no effect on the starting seed for the next comparison.
    return int.from_bytes(hashlib.sha256(f"platinum-v1:{base}:{index}".encode()).digest()[:8])


def wilson(successes: int, count: int) -> list[float]:
    """Compute the 95% Wilson confidence interval for a binary outcome."""
    if count < 1 or not 0 <= successes <= count:
        raise ValueError("invalid binomial counts")

    # The 95% Wilson interval still has width when every trial wins or loses.
    z = 1.959963984540054
    p = successes / count
    center = (p + z * z / (2 * count)) / (1 + z * z / count)
    radius = z * math.sqrt(p * (1 - p) / count + z * z / (4 * count * count)) / (1 + z * z / count)
    return [max(0, center - radius), min(1, center + radius)]


def first_loss(
    trace: list[dict[str, object]], player_ids: set[str]
) -> tuple[str, str, bool] | None:
    """Identify the first player casualty and its cause so a wipe counts only once."""
    for event in trace:
        if event.get("hp_after") != 0:
            continue
        if event["event"] == "recoil" and event["pokemon"] in player_ids:
            return str(event["pokemon"]), "struggle-recoil", False
        if event["event"] == "damage" and event["target"] in player_ids:
            return str(event["target"]), str(event["move"]), bool(event["critical"])
    return None


def simulation_versions() -> dict[str, str]:
    """Identify the engine, policies and data needed to reproduce a simulation."""
    return {
        "engine": ENGINE_VERSION,
        "trainer_policy": TRAINER_POLICY_VERSION,
        "player_policy": POLICY_VERSION,
        "data": DATA_VERSION,
        "ruleset": RULESET,
    }


def simulate(
    player: tuple[Pokemon, ...],
    trainer: Trainer,
    budget: Budget,
    opening: Action | None = None,
    *,
    control: WorkControl | None = None,
) -> dict[str, object]:
    """Run seeded battles and summarize wins, losses and individual survival rates."""
    preflight(player, trainer)
    if control is not None:
        control.report(0, budget.trials)

    start = perf_counter()
    counts: Counter[str] = Counter()
    deaths: list[int] = []
    survival: Counter[str] = Counter()
    player_ids = {p.id for p in player}
    scenarios: Counter[tuple[str, str, bool]] = Counter()
    outcomes: list[str] = []
    examples: dict[str, int] = {}
    failures: list[dict[str, object]] = []

    request = {
        "player": [p.model_dump(mode="json") for p in player],
        "trainer": trainer.model_dump(mode="json"),
        "budget": budget.model_dump(),
        "opening": opening.model_dump() if opening else None,
    }

    for i in range(budget.trials):
        if control is not None:
            control.check()
        if perf_counter() - start > budget.max_seconds:
            raise reject(
                "BUDGET_EXCEEDED",
                "Simulation exceeded wall-clock budget; no partial probabilities published",
            )

        state, trace, result = run_battle(
            player, trainer, trial_seed(budget.seed, i), budget.max_turns, opening
        )

        # The last trial can finish after the deadline even if it started on time.
        if control is not None:
            control.check()
        if perf_counter() - start > budget.max_seconds:
            raise reject(
                "BUDGET_EXCEEDED",
                "Simulation exceeded wall-clock budget; no partial result published",
            )

        # Dropping unfinished battles would bias the estimate toward short fights.
        if result == "timeout":
            raise reject(
                "CENSORED_BATTLE",
                "Turn limit reached; probabilities are invalid. "
                "Increase max_turns or resolve non-progressing policy",
            )

        lost = sum(p.hp == 0 for p in state.player)
        label = "wipe" if result == "wipe" else "win_with_loss" if lost else "deathless_win"
        outcomes.append(label)
        examples.setdefault(label, i)
        counts[result] += 1
        counts["deathless_win"] += result == "win" and lost == 0
        deaths.append(lost)
        survival.update(p.id for p in state.player if p.hp > 0)
        if control is not None:
            control.report(i + 1, budget.trials)

        # Count every first loss. Keep the last 20 events from just three examples.
        if lost and (cause := first_loss(trace, player_ids)):
            scenarios[cause] += 1
        if lost and len(failures) < 3:
            failures.append(
                {
                    "trial": i,
                    "seed": trial_seed(budget.seed, i),
                    # A 64-bit seed can exceed JavaScript's exact integer range.
                    "seed_text": str(trial_seed(budget.seed, i)),
                    "outcome": result,
                    "trace": trace[-20:],
                }
            )

    n = budget.trials
    mean = sum(deaths) / n
    return {
        "win_probability": counts["win"] / n,
        "deathless_win_probability": counts["deathless_win"] / n,
        "wipe_probability": counts["wipe"] / n,
        "expected_deaths": mean,
        "expected_deaths_standard_error": math.sqrt(
            sum((x - mean) ** 2 for x in deaths) / (n * (n - 1))
        )
        if n > 1
        else None,
        "survival": {
            p.id: {"probability": survival[p.id] / n, "ci95": wilson(survival[p.id], n)}
            for p in player
        },
        "ci95": {k: wilson(counts[k], n) for k in ("win", "deathless_win", "wipe")},
        "trials": n,
        "seed": budget.seed,
        "seed_strategy": "sha256(platinum-v1:base:trial)[:8] big-endian",
        "input_hash": hashlib.sha256(json.dumps(request, sort_keys=True).encode()).hexdigest(),
        "versions": simulation_versions(),
        "runtime_seconds": perf_counter() - start,
        "trial_outcomes": outcomes,
        "example_trials": examples,
        "failure_paths": failures,
        "failure_scenarios": [
            {
                "member_id": member,
                "move": move,
                "critical": critical,
                "trials": count,
                "probability": count / n,
            }
            for (member, move, critical), count in scenarios.most_common()
        ],
        "warnings": [
            "Set battle style: no free player switch after an opponent faints",
            "Confidence intervals describe sampling error, not mechanics/model uncertainty",
            "Python RNG with uniform draws; not a cartridge PRNG replay",
        ],
    }
