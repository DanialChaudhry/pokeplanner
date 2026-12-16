"""Generate original synthetic fixtures; never packages external trainer data."""

import json
from pathlib import Path

from platinum.domain import MoveSlot, Pokemon, Run, Stats, Trainer

player = Pokemon(
    id="starter",
    species_id=393,
    level=10,
    types=("water",),
    stats=Stats(hp=32, attack=16, defense=17, special_attack=20, special_defense=18, speed=14),
    hp=32,
    ability="torrent",
    status="healthy",
    moves=(
        MoveSlot(move="pound", pp=35),
        MoveSlot(move="growl", pp=40),
        MoveSlot(move="surf", pp=15),
    ),
)
opponent = Pokemon(
    id="synthetic-enemy",
    species_id=396,
    level=5,
    types=("normal", "flying"),
    stats=Stats(hp=20, attack=10, defense=8, special_attack=7, special_defense=8, speed=10),
    hp=20,
    ability="keen-eye",
    status="healthy",
    moves=(
        MoveSlot(move="tackle", pp=35),
        MoveSlot(move="growl", pp=40),
        MoveSlot(move="quick-attack", pp=30),
    ),
)
trainer = Trainer(
    id="synthetic-1",
    name="Synthetic sparring partner",
    team=(opponent,),
    ai_flags=("Basic",),
    provenance="hand-authored-synthetic-v1",
)
run = Run(id="example", reviewed=True, roster=(player,))
Path("examples").mkdir(exist_ok=True)
Path("examples/battle.json").write_text(
    json.dumps(
        {
            "player": [player.model_dump(mode="json")],
            "trainer": trainer.model_dump(mode="json"),
            "run": run.model_dump(mode="json"),
        },
        indent=2,
    ),
    encoding="utf-8",
)
Path("examples/run.json").write_text(run.model_dump_json(indent=2), encoding="utf-8")
Path("examples/synthetic-trainers.json").write_text(
    json.dumps([trainer.model_dump(mode="json")], indent=2), encoding="utf-8"
)
