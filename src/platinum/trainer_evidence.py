"""Original factual cross-checks for the supported early trainer records.

Source: pret/pokeplatinum c248fb3f8cc9934ded800e489567c5c0eeee92eb.
These compact facts and reconstruction rules are not bundled source/assets.
"""

import re
from dataclasses import dataclass

from platinum.catalog import MOVES, SPECIES, SPECIES_BASE_STATS
from platinum.domain import Pokemon, Problem, Stats, Trainer
from platinum.stats import STAT_ORDER, calculate_stats, trainer_personality

SOURCE_REVISION = "c248fb3f8cc9934ded800e489567c5c0eeee92eb"


@dataclass(frozen=True)
class TrainerFact:
    species: int
    level: int
    iv_scale: int
    trainer_class: int
    base: tuple[int, int, int, int, int, int]  # HP, Atk, Def, Spe, SpA, SpD
    ability: str
    moves: tuple[str, ...]
    flags: tuple[str, ...]
    source_name: str
    female_class: bool = False
    items: tuple[str, ...] = ()


RIVAL_FLAGS = ("Basic", "Evaluate Attack", "Prioritize Extremes")
FACTS = {
    1: TrainerFact(
        396,
        5,
        0,
        2,
        (40, 55, 30, 60, 30, 30),
        "keen-eye",
        ("tackle", "growl", "quick-attack"),
        ("Basic",),
        "youngster_tristan",
    ),
    2: TrainerFact(
        412,
        5,
        0,
        2,
        (40, 29, 45, 36, 29, 45),
        "shed-skin",
        ("tackle",),
        ("Basic",),
        "youngster_logan",
    ),
    10: TrainerFact(
        129,
        8,
        10,
        2,
        (20, 10, 55, 80, 15, 20),
        "swift-swim",
        ("splash",),
        ("Basic",),
        "youngster_tyler",
    ),
    # Source filenames name the player's starter, not the rival's species.
    850: TrainerFact(
        387,
        5,
        0,
        63,
        (55, 68, 64, 31, 45, 55),
        "overgrow",
        ("tackle", "withdraw"),
        RIVAL_FLAGS,
        "rival_route_201_piplup",
    ),
    851: TrainerFact(
        390,
        5,
        0,
        63,
        (44, 58, 44, 61, 58, 44),
        "blaze",
        ("scratch", "leer"),
        RIVAL_FLAGS,
        "rival_route_201_turtwig",
    ),
    852: TrainerFact(
        393,
        5,
        0,
        63,
        (53, 51, 53, 40, 61, 56),
        "torrent",
        ("pound", "growl"),
        RIVAL_FLAGS,
        "rival_route_201_chimchar",
    ),
}

# Same pinned source construction, now including ordered multi-member parties.
# Filename suffix names the player's starter. Each member is independently seeded.
TEAM_FACTS: dict[int, tuple[TrainerFact, ...]] = {id_: (fact,) for id_, fact in FACTS.items()}
_moves: tuple[str, ...]
for _id, _starter, _ability, _moves, _source in (
    (247, 387, "overgrow", ("tackle", "withdraw"), "rival_route_203_piplup"),
    (248, 390, "blaze", ("scratch", "leer"), "rival_route_203_turtwig"),
    (249, 393, "torrent", ("pound", "growl"), "rival_route_203_chimchar"),
):
    TEAM_FACTS[_id] = (
        TrainerFact(
            396,
            7,
            30,
            63,
            (40, 55, 30, 60, 30, 30),
            "keen-eye",
            ("quick-attack", "growl"),
            RIVAL_FLAGS,
            _source,
        ),
        TrainerFact(
            _starter,
            9,
            30,
            63,
            tuple(getattr(SPECIES_BASE_STATS[_starter], field) for field in STAT_ORDER),
            _ability,
            _moves,
            RIVAL_FLAGS,
            _source,
        ),
    )

TEAM_FACTS[22] = tuple(
    TrainerFact(
        129,
        level,
        0,
        11,
        (20, 10, 55, 80, 15, 20),
        "swift-swim",
        ("splash", "tackle") if level >= 15 else ("splash",),
        ("Basic",),
        "fisherman_andrew",
    )
    for level in (8, 10, 12, 12, 14, 16)
)
for _id, _species, _level, _scale, _class, _ability, _moves, _flags, _source, _female, _items in (
    (3, 399, 5, 0, 3, "simple", ("tackle", "growl"), ("Basic", "Expert"), "lass_natalie", True, ()),
    (12, 403, 7, 0, 3, "rivalry", ("tackle", "leer"), ("Basic", "Expert"), "lass_sarah", True, ()),
    (
        342,
        396,
        6,
        10,
        60,
        "keen-eye",
        ("quick-attack",),
        ("Basic", "Expert"),
        "school_kid_harrison",
        False,
        ("x-attack",),
    ),
    (
        345,
        399,
        6,
        10,
        61,
        "simple",
        ("tackle", "growl"),
        ("Basic", "Expert"),
        "school_kid_christine",
        True,
        ("potion",),
    ),
    (355, 403, 8, 0, 2, "rivalry", ("tackle", "leer"), ("Basic",), "youngster_dallas", False, ()),
):
    TEAM_FACTS[_id] = (
        TrainerFact(
            _species,
            _level,
            _scale,
            _class,
            tuple(getattr(SPECIES_BASE_STATS[_species], field) for field in STAT_ORDER),
            _ability,
            _moves,
            _flags,
            _source,
            _female,
            _items,
        ),
    )
TEAM_FACTS[265] = (
    TrainerFact(
        396,
        7,
        0,
        4,
        (40, 55, 30, 60, 30, 30),
        "keen-eye",
        ("tackle", "growl", "quick-attack"),
        ("Basic", "Evaluate Attack", "Expert"),
        "camper_curtis",
    ),
    TrainerFact(
        403,
        7,
        0,
        4,
        (45, 65, 34, 45, 40, 34),
        "rivalry",
        ("tackle", "leer"),
        ("Basic", "Evaluate Attack", "Expert"),
        "camper_curtis",
    ),
)

# IDs marked NONE/DUMMY/UNUSED in the pinned generated/trainers.txt, not inferred
# from display names or a repeated team. Exclude these from playable coverage.
UNUSED_IDS = frozenset(
    (
        0,
        5,
        6,
        7,
        8,
        9,
        50,
        51,
        52,
        54,
        58,
        59,
        60,
        61,
        62,
        63,
        64,
        77,
        86,
        87,
        97,
        98,
        100,
        101,
        109,
        112,
        115,
        116,
        117,
        118,
        122,
        123,
        124,
        125,
        126,
        131,
        149,
        150,
        151,
        152,
        155,
        156,
        157,
        158,
        165,
        169,
        176,
        177,
        178,
        179,
        181,
        182,
        197,
        198,
        199,
        200,
        207,
        208,
        209,
        210,
        211,
        212,
        213,
        214,
        215,
        216,
        217,
        218,
        219,
        220,
        221,
        222,
        223,
        238,
        239,
        241,
        242,
        243,
        251,
        252,
        253,
        254,
        255,
        291,
        321,
        334,
        336,
        347,
        349,
        350,
        351,
        352,
        353,
        354,
        363,
        364,
        365,
        368,
        369,
        370,
        371,
        374,
        375,
        376,
        384,
        385,
        387,
        391,
        402,
        411,
        413,
        424,
        429,
        431,
        432,
        433,
        434,
        435,
        436,
        437,
        438,
        439,
        440,
        441,
        448,
        449,
        460,
        461,
        462,
        463,
        464,
        465,
        466,
        467,
        468,
        469,
        484,
        485,
        487,
        493,
        495,
        501,
        502,
        511,
        605,
        651,
        652,
        778,
        779,
        780,
        781,
        782,
        783,
        784,
        785,
        786,
        787,
        788,
        789,
        790,
        791,
        792,
        793,
        794,
        795,
        796,
        797,
        798,
        799,
        800,
        801,
        802,
        803,
        804,
        805,
        806,
        807,
        808,
        809,
        810,
        811,
        812,
        813,
        814,
        815,
        816,
        817,
        818,
        819,
        820,
        821,
        822,
        823,
        824,
        825,
        833,
        834,
        840,
        841,
        842,
    )
)


def primary_problems(trainer: Trainer) -> list[Problem]:
    """Compare a known trainer's ordered party and battle settings with pinned facts."""
    from platinum.trainer_ai import canonical_flags

    if not trainer.id.startswith("pt-") or not trainer.id[3:].isdigit():
        return []
    id_ = int(trainer.id[3:])
    if id_ in UNUSED_IDS:
        return [
            Problem(
                code="UNUSED_TRAINER",
                path="trainer.id",
                message="Primary source marks this trainer slot unused/dummy",
            )
        ]
    if id_ not in TEAM_FACTS:
        return []

    facts = TEAM_FACTS[id_]
    problems: list[Problem] = []
    if len(trainer.team) != len(facts):
        return [
            Problem(
                code="SOURCE_MISMATCH",
                path="trainer.team",
                message=f"Primary team has {len(facts)} Pokemon",
            )
        ]

    for slot, (p, fact) in enumerate(zip(trainer.team, facts, strict=True)):
        problems.extend(_member_problems(p, fact, id_, slot))

    if (
        canonical_flags(trainer.ai_flags) != facts[0].flags
        or tuple(re.sub(r"[^a-z0-9]+", "-", item.lower()).strip("-") for item in trainer.items)
        != facts[0].items
        or trainer.battle_type != "Singles"
    ):
        problems.append(
            Problem(
                code="SOURCE_MISMATCH",
                path="trainer",
                message="AI flags/items/battle type disagree with primary source",
            )
        )

    return problems


def _member_problems(p: Pokemon, fact: TrainerFact, id_: int, slot: int) -> list[Problem]:
    """Reconstruct the expected stats and moves for one slot in the trainer's party."""
    problems: list[Problem] = []
    base = Stats(
        hp=fact.base[0],
        attack=fact.base[1],
        defense=fact.base[2],
        speed=fact.base[3],
        special_attack=fact.base[4],
        special_defense=fact.base[5],
    )

    personality = trainer_personality(
        id_, fact.species, fact.level, fact.iv_scale, fact.trainer_class, fact.female_class
    )
    expected_stats = calculate_stats(
        base, fact.level, (fact.iv_scale * 31 // 255,) * 6, (0,) * 6, personality % 25
    )

    expected: dict[str, object] = {
        "species_id": fact.species,
        "level": fact.level,
        "form": 0,
        "ability": fact.ability,
        "held_item": None,
        "personality": personality,
        "nature": personality % 25,
        "stats": expected_stats,
        "types": SPECIES[fact.species],
        "hp": expected_stats.hp,
    }

    for field, value in expected.items():
        if getattr(p, field) != value:
            problems.append(
                Problem(
                    code="SOURCE_MISMATCH",
                    path=f"trainer.team.{slot}.{field}",
                    message=f"Field disagrees with pinned primary source: {field}",
                )
            )

    if tuple(m.move for m in p.moves) != fact.moves or any(
        m.move not in MOVES or m.pp != MOVES[m.move].pp for m in p.moves
    ):
        problems.append(
            Problem(
                code="SOURCE_MISMATCH",
                path=f"trainer.team.{slot}.moves",
                message="Move order, identities or starting PP disagree with primary source",
            )
        )

    return problems


def evidence(trainer: Trainer) -> dict[str, object]:
    """Report whether the imported team matches the available reference records."""
    if trainer.id.startswith("pt-") and trainer.id[3:].isdigit():
        facts = TEAM_FACTS.get(int(trainer.id[3:]))
        if facts is not None:
            return {
                "status": "matched" if not primary_problems(trainer) else "mismatch",
                "revision": SOURCE_REVISION,
                "path": f"res/trainers/data/{facts[0].source_name}.json",
                "party_size": len(facts),
                "fields": [
                    "species",
                    "form",
                    "level",
                    "moves",
                    "starting PP",
                    "types",
                    "starting HP",
                    "ability",
                    "held_item",
                    "AI flags",
                    "trainer items",
                    "battle type",
                    "personality",
                    "nature",
                    "stats",
                    "party order",
                ],
                "method": "Trainer LCRNG construction + IV scale + zero EVs + species base stats",
            }
    return {"status": "not_cross_checked"}
