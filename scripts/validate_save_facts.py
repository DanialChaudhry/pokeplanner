"""Compare original save rules with pinned primary research files, offline.

Research files are ignored and never executed or bundled. The downloaded Git
tree authenticates each source blob against the pinned revision. Prints a small
factual verification report; it does not redistribute source files or saves.
"""

import argparse
import csv
import hashlib
import json
import re
from pathlib import Path
from typing import Any

from platinum.catalog import (
    SPECIES,
    SPECIES_BASE_STATS,
    SPECIES_GROWTH,
    SPECIES_SOURCE_PATHS,
    SPECIES_SOURCE_REVISION,
)
from platinum.domain import Stats
from platinum.raw_save import shuffle_order
from platinum.stats import (
    GROWTH_FAMILIES,
    calculate_stats,
    experience_at_level,
    level_for_experience,
)

SOURCE_FILES = {
    "src/pokemon.c": "data-pokemon.c",
    "res/pokemon/.shared/exp_tables.csv": "data-exp-tables.csv",
    "generated/natures.txt": "data-natures.txt",
    "res/pokemon/magikarp/data.json": "magikarp.json",
    "res/pokemon/turtwig/data.json": "turtwig.json",
    "res/pokemon/chimchar/data.json": "chimchar.json",
    "res/pokemon/piplup/data.json": "piplup.json",
    "res/pokemon/starly/data.json": "starly.json",
    "res/pokemon/bidoof/data.json": "data-bidoof.json",
    "res/pokemon/shinx/data.json": "data-shinx.json",
    "res/pokemon/burmy/data.json": "burmy.json",
}


def validate(research: Path) -> dict[str, Any]:
    """Check the save interpretation rules against a pinned local research snapshot."""
    tree = json.loads((research / "data-source-tree.json").read_bytes())
    if tree["sha"] != SPECIES_SOURCE_REVISION or tree.get("truncated"):
        raise ValueError("Research tree must be complete and at the pinned source revision")
    blobs = {entry["path"]: entry["sha"] for entry in tree["tree"] if entry["type"] == "blob"}
    sources = []
    texts = {}
    for source_path, filename in SOURCE_FILES.items():
        raw = (research / filename).read_bytes()
        blob = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
        if blob != blobs[source_path]:
            raise ValueError(f"Research bytes do not match pinned primary blob: {source_path}")
        sources.append(
            {"path": source_path, "git_blob": blob, "sha256": hashlib.sha256(raw).hexdigest()}
        )
        texts[source_path] = raw.decode("utf-8")
    for id_, path in SPECIES_SOURCE_PATHS.items():
        fact = json.loads(texts[path])
        if fact["base_stats"] != SPECIES_BASE_STATS[id_].model_dump():
            raise ValueError(f"Base stats disagree for species {id_}")
        if (
            fact["exp_rate"].removeprefix("EXP_RATE_").lower().replace("_", "-")
            != SPECIES_GROWTH[id_]
        ):
            raise ValueError(f"Growth family disagrees for species {id_}")
        types = tuple(dict.fromkeys(t.removeprefix("TYPE_").lower() for t in fact["types"]))
        if types != SPECIES[id_]:
            raise ValueError(f"Types disagree for species {id_}")
    rows = list(csv.DictReader(texts["res/pokemon/.shared/exp_tables.csv"].splitlines()))
    threshold_checks = 0
    boundary_checks = 0
    for growth in sorted(GROWTH_FAMILIES):
        column = growth.replace("-", "_")
        for row in rows[1:]:  # Level zero is not a usable Pokemon level.
            level, exp = int(row["level"]), int(row[column])
            if experience_at_level(level, growth) != exp:
                raise ValueError(f"Growth threshold disagrees: {growth}/{level}")
            threshold_checks += 1
            if level_for_experience(exp, growth) != level:
                raise ValueError(f"Level threshold disagrees: {growth}/{level}")
            boundary_checks += 1
            if level > 1:
                if level_for_experience(exp - 1, growth) != level - 1:
                    raise ValueError(f"Level lower boundary disagrees: {growth}/{level}")
                boundary_checks += 1
            if level < 100:
                if level_for_experience(exp + 1, growth) != level:
                    raise ValueError(f"Level upper boundary disagrees: {growth}/{level}")
                boundary_checks += 1
    pokemon = texts["src/pokemon.c"]
    switch = pokemon[
        pokemon.index(
            "static void *BoxPokemon_GetDataBlock(BoxPokemon *boxMon, u32 personality, "
            "enum PokemonDataBlockID dataBlockID)\n{"
        ) :
    ]
    position_cases = re.findall(
        r"((?:\s*case \d+:)+)\s*DATA_BLOCK_SHUFFLE_CASE\((\d), (\d), (\d), (\d)\)", switch
    )
    selectors = set()
    for cases, *positions in position_cases:
        for case in re.findall(r"case (\d+):", cases):
            selector = int(case)
            order = shuffle_order(selector << 13)
            if tuple(order.index(i) for i in range(4)) != tuple(map(int, positions)):
                raise ValueError(f"PK4 block positions disagree at index {selector}")
            selectors.add(selector)
    if selectors != set(range(32)):
        raise ValueError("Primary shuffle parser must cover all 32 indices")
    nature_names = texts["generated/natures.txt"].splitlines()[:25]
    affinity_table = pokemon.split("static const s8 sNatureStatAffinities[][5] = {", 1)[1].split(
        "};", 1
    )[0]
    enum_fields = {
        "STAT_ATTACK": "attack",
        "STAT_DEFENSE": "defense",
        "STAT_SPEED": "speed",
        "STAT_SPECIAL_ATTACK": "special_attack",
        "STAT_SPECIAL_DEFENSE": "special_defense",
    }
    uniform_base = Stats(
        hp=50, attack=50, defense=50, speed=50, special_attack=50, special_defense=50
    )
    nature_checks = 0
    for nature, name in enumerate(nature_names):
        body = affinity_table.split(f"[{name}] = {{", 1)[1].split("}", 1)[0]
        expected = {"hp": 210}
        for enum, field in enum_fields.items():
            match = re.search(r"\[" + enum + r" - 1\] = (-?\d+)", body)
            if match is None:
                raise ValueError(f"Missing primary nature affinity: {name}/{enum}")
            affinity = int(match[1])
            expected[field] = {0: 105, 1: 115, -1: 94}[affinity]
        if calculate_stats(uniform_base, 100, (0,) * 6, (0,) * 6, nature).model_dump() != expected:
            raise ValueError(f"Nature affinity disagrees: {name}")
        nature_checks += 1
    return {
        "revision": SPECIES_SOURCE_REVISION,
        "catalog_species_verified": len(SPECIES_SOURCE_PATHS),
        "growth_families_verified": sorted(GROWTH_FAMILIES),
        "growth_threshold_checks": threshold_checks,
        "growth_boundary_checks": boundary_checks,
        "primary_shuffle_indices_verified": len(selectors),
        "primary_nature_affinities_verified": nature_checks,
        "sources": sources,
        "retail_save_compatibility": "unverified; no retail save used",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "research", type=Path, help="Ignored directory containing pinned research files"
    )
    args = parser.parse_args()
    print(json.dumps(validate(args.research), indent=2))
