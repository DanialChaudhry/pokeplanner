"""Reproducible benchmark; writes measured results, including environment."""

import json
import platform
from pathlib import Path
from time import perf_counter

from platinum.domain import Pokemon, Run, Trainer
from platinum.importers import read_json
from platinum.planning import SearchBudget, recommend_teams
from platinum.simulation import Budget, simulate

data = read_json(Path("examples/battle.json"))
assert isinstance(data, dict)
player = tuple(Pokemon.model_validate(p) for p in data["player"])
trainer = Trainer.model_validate(data["trainer"])
start = perf_counter()
simulation = simulate(player, trainer, Budget(trials=1000, seed=20261003, max_seconds=60))
elapsed = perf_counter() - start
search = recommend_teams(
    Run.model_validate(data["run"]), trainer, SearchBudget(trials=64, seed=20261003)
)
result = {
    "python": platform.python_version(),
    "platform": platform.platform(),
    "scenario": "examples/battle.json (synthetic)",
    "trials": 1000,
    "seed": 20261003,
    "simulation_seconds": elapsed,
    "battles_per_second": 1000 / elapsed,
    "team_search_seconds": search["runtime_seconds"],
    "team_candidates": search["candidates_evaluated"],
    "simulation": simulation,
}
Path("docs/benchmark.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
print(json.dumps({k: v for k, v in result.items() if k != "simulation"}, indent=2))
