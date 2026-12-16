"""Check the practice lineups against ignored, pinned Platinum facts offline."""

import argparse
import hashlib
import json
from pathlib import Path

from platinum.catalog import (
    MOVES,
    SPECIES,
    SPECIES_BASE_STATS,
    SPECIES_NAMES,
    SPECIES_SOURCE_REVISION,
)
from platinum.demos import SCENARIOS
from platinum.matchups import NATURES
from platinum.save_review import ABILITY_IDS, MOVE_IDS
from platinum.support import preflight

MACHINES = {
    "surf": "HM03",
    "cut": "HM01",
    "strength": "HM04",
    "earthquake": "TM26",
    "aerial-ace": "TM40",
    "brick-break": "TM31",
    "x-scissor": "TM81",
    "thief": "TM46",
}
# Move power/accuracy checks below cover the additions to the initial catalog.
ORIGINAL = {
    "pound",
    "scratch",
    "wing-attack",
    "vine-whip",
    "tackle",
    "tail-whip",
    "leer",
    "growl",
    "water-gun",
    "peck",
    "quick-attack",
    "harden",
    "withdraw",
    "splash",
}


def symbol(name: str) -> str:
    """Convert a catalog name to the spelling used by the reference constants."""
    return name.upper().replace("-", "_")


def validate(root: Path) -> None:
    """Verify identifiers, stats, move properties and learnsets against pinned data."""
    tree = json.loads((root / "data-source-tree.json").read_bytes())
    if tree["sha"] != SPECIES_SOURCE_REVISION or tree.get("truncated"):
        raise ValueError("Expected the complete pinned Platinum tree")
    blobs = {entry["path"]: entry["sha"] for entry in tree["tree"] if entry["type"] == "blob"}

    def read(path: str, local: str | None = None) -> str:
        """Verify the file's Git blob ID before decoding its contents."""
        raw = (root / (local or "practice-" + path.replace("/", "-"))).read_bytes()
        # Git includes the object type and byte count in the blob hash.
        blob = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
        if blob != blobs[path]:
            raise ValueError(f"Source blob mismatch for {path}")
        return raw.decode()

    for key, filename, slug, ids in (
        ("species", None, "SPECIES", SPECIES_NAMES),
        ("moves", "moves-ids.txt", "MOVE", MOVE_IDS),
        ("abilities", "abilities-ids.txt", "ABILITY", ABILITY_IDS),
        ("natures", "data-natures.txt", "NATURE", dict(enumerate(NATURES))),
    ):
        lines = read(f"generated/{key}.txt", filename).splitlines()
        for number, name in ids.items():
            if lines[number] != slug + "_" + symbol(name):
                raise ValueError(f"Unexpected {key} identifier at {number}: {name}")

    species = {}
    for number, name in SPECIES_NAMES.items():
        path = f"res/pokemon/{name.lower()}/data.json"
        local = name.lower() + ".json" if name in {"Magikarp", "Burmy"} else None
        fact = json.loads(read(path, local))
        types = tuple(dict.fromkeys(t.removeprefix("TYPE_").lower() for t in fact["types"]))
        if (
            types != SPECIES[number]
            or fact["base_stats"] != SPECIES_BASE_STATS[number].model_dump()
        ):
            raise ValueError(f"Incorrect base stats or types for {name}")
        species[number] = fact

    added = set(MOVE_IDS.values()) - ORIGINAL
    for name in sorted(added):
        move = MOVES[name]
        fact = json.loads(read(f"res/moves/{name.replace('-', '_')}/data.json"))
        expected = {
            "type": "TYPE_" + symbol(move.type),
            "class": "CLASS_" + symbol(move.category),
            "power": move.power,
            "accuracy": move.accuracy,
            "pp": move.pp,
            "priority": move.priority,
        }
        for field, value in expected.items():
            if fact[field] != value:
                raise ValueError(f"{name} {field} should be {fact[field]}")

    for index, demo in enumerate(SCENARIOS):
        preflight(demo.team, demo.trainer(index))
        for mon in demo.team + demo.opponents:
            fact = species[mon.species_id]
            if not mon.ability or "ABILITY_" + symbol(mon.ability) not in fact["abilities"]:
                raise ValueError(f"Invalid ability for {mon.id}")
            learnset = fact["learnset"]
            available = set(learnset.get("by_tutor", []))
            available.update(m for level, m in learnset["by_level"] if level <= mon.level)
            for slot in mon.moves:
                if (
                    "MOVE_" + symbol(slot.move) not in available
                    and MACHINES.get(slot.move) not in learnset["by_tm"]
                ):
                    raise ValueError(f"{mon.id} cannot learn {slot.move} at level {mon.level}")
    print(
        f"Verified {len(species)} species, {len(added)} added moves and {len(SCENARIOS)} lineups."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("research", type=Path)
    validate(parser.parse_args().research)
