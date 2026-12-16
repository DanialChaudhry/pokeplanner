"""Validate and benchmark the supported real-data slice without bundling the dataset.

Usage: python scripts/validate_early_trainers.py path/to/platinum_trainers.json
Each report records provenance, fixture inputs and computed metrics for one party size.
"""

import argparse
import json
from pathlib import Path

from platinum.domain import MoveSlot, Pokemon, Stats
from platinum.importers import MAX_JSON, import_trainers
from platinum.simulation import Budget, simulate
from platinum.support import trainer_problems
from platinum.trainer_evidence import evidence

parser = argparse.ArgumentParser()
parser.add_argument("dataset", type=Path)
sizes = parser.add_mutually_exclusive_group()
sizes.add_argument("--two-opponent", action="store_true")
sizes.add_argument("--six-opponent", action="store_true")
args = parser.parse_args()
with args.dataset.open("rb") as stream:
    trainers, coverage = import_trainers(stream.read(MAX_JSON + 1))

# Original neutral level-five player fixture with stated, known stats.
player = Pokemon(
    id="validation-player",
    species_id=393,
    level=5,
    types=("water",),
    stats=Stats(hp=20, attack=10, defense=10, speed=9, special_attack=11, special_defense=10),
    hp=20,
    ability="torrent",
    status="healthy",
    nature=18,
    moves=(MoveSlot(move="pound", pp=35), MoveSlot(move="growl", pp=40)),
)
results = []
required_size = 6 if args.six_opponent else 2 if args.two_opponent else 1
if required_size > 1:
    player = Pokemon.model_validate(
        json.loads(Path("examples/battle.json").read_text())["player"][0]
    )
for trainer in trainers:
    checked = evidence(trainer)
    if len(trainer.team) != required_size or trainer_problems(trainer):
        continue
    if checked["status"] != "matched":
        continue
    result = simulate((player,), trainer, Budget(trials=256, seed=20261003, max_seconds=60))
    results.append(
        {
            "trainer_id": trainer.id,
            "evidence": checked,
            "player_fixture": player.model_dump(mode="json"),
            "analysis": result,
        }
    )
output = {
    "dataset_hash": coverage["source_hash"],
    "row_count": coverage["row_count"],
    "normalized": coverage["normalized"],
    "supported": coverage["supported"],
    "unused": coverage["unused"],
    "primary_matched": coverage["primary_matched"],
    "note": "Validation fixture, not a recommendation for every actual starter matchup",
    "results": results,
}
output_path = {
    1: "docs/early-trainer-validation.json",
    2: "docs/two-opponent-validation.json",
    6: "docs/six-opponent-validation.json",
}[required_size]
Path(output_path).write_text(json.dumps(output, indent=2), encoding="utf-8")
print(json.dumps({key: value for key, value in output.items() if key != "results"}, indent=2))
for row in results:
    result = row["analysis"]
    print(row["trainer_id"], result["deathless_win_probability"], result["runtime_seconds"])
