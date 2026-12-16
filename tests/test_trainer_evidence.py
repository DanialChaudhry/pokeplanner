import json

import pytest

from platinum.domain import MoveSlot, Pokemon, Stats, Trainer, replace
from platinum.importers import import_trainers
from platinum.stats import calculate_stats, trainer_personality
from platinum.support import trainer_problems
from platinum.trainer_ai import TRAINER_POLICY_VERSION
from platinum.trainer_evidence import evidence


@pytest.fixture
def opening_rival():
    """Construct the opening rival from independently recorded trainer data."""
    return Trainer(
        id="pt-852",
        name="Rival",
        ai_flags=("Basic", "Evaluate Attack", "Prioritize Extremes"),
        provenance="original-factual-regression-case",
        major=True,
        location="Route 201",
        team=(
            Pokemon(
                id="rival-piplup",
                species_id=393,
                level=5,
                types=("water",),
                stats=Stats(
                    hp=20, attack=10, defense=10, speed=9, special_attack=11, special_defense=10
                ),
                hp=20,
                ability="torrent",
                personality=15941768,
                nature=18,
                status="healthy",
                moves=(MoveSlot(move="pound", pp=35), MoveSlot(move="growl", pp=40)),
            ),
        ),
    )


def test_source_reconstruction_matches_known_pid():
    """Verify the trainer personality calculation against an observed value."""
    assert trainer_personality(1, 396, 5, 0, 2) == 9229448
    assert trainer_personality(850, 387, 5, 0, 63) == 69256
    assert trainer_personality(851, 390, 5, 0, 63) == 16394120
    assert trainer_personality(852, 393, 5, 0, 63) == 15941768
    assert trainer_personality(3, 399, 5, 0, 3, True) == 10115192
    assert trainer_personality(345, 399, 6, 10, 61, True) == 6006392


# Numeric observed fixture outputs independently agree with primary construction;
# expected stats/PIDs are literals and do not call reconstruction helpers.
ROUTE_203_CASES = (
    (
        247,
        387,
        "grass",
        "overgrow",
        "tackle",
        "withdraw",
        4890760,
        1487752,
        (22, 10, 9, 14, 9, 9),
        (29, 18, 16, 9, 13, 15),
    ),
    (
        248,
        390,
        "fire",
        "blaze",
        "scratch",
        "leer",
        583304,
        1035656,
        (22, 13, 9, 13, 9, 8),
        (27, 15, 13, 16, 15, 13),
    ),
    (
        249,
        393,
        "water",
        "torrent",
        "pound",
        "growl",
        13053064,
        583304,
        (22, 12, 9, 14, 9, 8),
        (28, 15, 14, 12, 16, 13),
    ),
)


def route_203_fixture(case):
    """Build a two-member rival team from the expected Route 203 fixture values."""
    id_, species, type_, ability, move1, move2, pid1, pid2, stats1, stats2 = case
    fields = ("hp", "attack", "defense", "speed", "special_attack", "special_defense")
    return Trainer(
        id=f"pt-{id_}",
        provenance="route-203-regression-fixture",
        name="Rival",
        ai_flags=("Basic", "Evaluate Attack", "Prioritize Extremes"),
        team=(
            Pokemon(
                id=f"rival-{id_}-0",
                species_id=396,
                level=7,
                types=("normal", "flying"),
                stats=Stats(**dict(zip(fields, stats1, strict=True))),
                hp=stats1[0],
                personality=pid1,
                nature=pid1 % 25,
                ability="keen-eye",
                status="healthy",
                moves=(MoveSlot(move="quick-attack", pp=30), MoveSlot(move="growl", pp=40)),
            ),
            Pokemon(
                id=f"rival-{id_}-1",
                species_id=species,
                level=9,
                types=(type_,),
                stats=Stats(**dict(zip(fields, stats2, strict=True))),
                hp=stats2[0],
                personality=pid2,
                nature=pid2 % 25,
                ability=ability,
                status="healthy",
                moves=(
                    MoveSlot(move=move1, pp=35),
                    MoveSlot(move=move2, pp=40 if move2 != "leer" else 30),
                ),
            ),
        ),
    )


@pytest.mark.parametrize("case", ROUTE_203_CASES)
def test_primary_ordered_rival_team_evidence(case):
    """Check both party slots against the selected rival variant."""
    trainer = route_203_fixture(case)
    assert evidence(trainer)["status"] == "matched"
    assert evidence(trainer)["party_size"] == 2
    assert evidence(trainer)["path"].endswith(
        "rival_route_203_" + {247: "piplup", 248: "turtwig", 249: "chimchar"}[case[0]] + ".json"
    )
    assert evidence(replace(trainer, team=tuple(reversed(trainer.team))))["status"] == "mismatch"
    assert evidence(replace(trainer, team=trainer.team[:1]))["status"] == "mismatch"
    changed = replace(trainer.team[1], stats=replace(trainer.team[1].stats, attack=99))
    assert any(
        p.path == "trainer.team.1.stats"
        for p in trainer_problems(replace(trainer, team=(trainer.team[0], changed)))
    )


def test_importer_multi_member_flag_and_primary_report():
    """Check the matchup warning and source agreement for an imported rival battle."""
    trainer = route_203_fixture(ROUTE_203_CASES[0])
    row = {
        "rom_id": 247,
        "trainer_name": "Rival",
        "double_battle": False,
        "battle_type": "Singles",
        "ai_flags": ["Basic", "Evaluate Attack", "Damage Priority"],
        "items": [],
        "pokemon": [
            {
                "species_id": p.species_id,
                "level": p.level,
                "hp": p.hp,
                "atk": p.stats.attack,
                "def": p.stats.defense,
                "spe": p.stats.speed,
                "spa": p.stats.special_attack,
                "spd": p.stats.special_defense,
                "ability": p.ability,
                "moves": [slot.move for slot in p.moves],
                "nature_id": p.nature,
                "personality": p.personality,
            }
            for p in trainer.team
        ],
    }
    _, report = import_trainers(json.dumps({"trainers": [row]}).encode())
    assert report["primary_matched"] == 1
    assert report["trainers"][0]["matchup_check_required"] is True


def test_stats_with_nature_and_ev_rounding():
    """Preserve the order of EV rounding and nature modifiers."""
    base = Stats(hp=53, attack=51, defense=53, speed=40, special_attack=61, special_defense=56)
    # Bashful (18) is neutral. Six independent floors at level 5.
    assert calculate_stats(base, 5, (0,) * 6, (0,) * 6, 18) == Stats(
        hp=20, attack=10, defense=10, speed=9, special_attack=11, special_defense=10
    )
    # Adamant boosts attack / reduces SpA, after base stat calculation.
    result = calculate_stats(base, 100, (31,) * 6, (4, 0, 0, 0, 0, 0), 3)
    assert result.hp == 248
    assert result.attack == 151
    assert result.special_attack == 142
    with pytest.raises(ValueError):
        calculate_stats(base, 5, (32,) * 6, (0,) * 6, 18)


def test_primary_evidence_is_computed_not_trusted(opening_rival):
    """Recheck the actual team even when the supplied provenance claims a match."""
    assert not trainer_problems(opening_rival)
    assert evidence(opening_rival)["status"] == "matched"
    assert evidence(opening_rival)["path"].endswith("rival_route_201_chimchar.json")
    altered = replace(opening_rival, team=(replace(opening_rival.team[0], nature=0),))
    assert evidence(altered)["status"] == "mismatch"
    assert any(p.code == "SOURCE_MISMATCH" for p in trainer_problems(altered))


@pytest.mark.parametrize(
    "field,value",
    [
        ("level", 6),
        ("personality", 1),
        ("ability", "overgrow"),
        ("held_item", "oran-berry"),
        ("species_id", 390),
    ],
)
def test_tampered_source_fields_fail_closed(opening_rival, field, value):
    """Reject changes to fields covered by the reference records."""
    altered = replace(opening_rival, team=(replace(opening_rival.team[0], **{field: value}),))
    assert any(p.code == "SOURCE_MISMATCH" for p in trainer_problems(altered))


def test_unused_record_is_not_a_playable_trainer(opening_rival):
    """Exclude trainer IDs reserved for unused game data."""
    assert any(
        p.code == "UNUSED_TRAINER" for p in trainer_problems(replace(opening_rival, id="pt-5"))
    )
    trainers, report = import_trainers(json.dumps({"trainers": [{"rom_id": 5}]}).encode())
    assert trainers == ()
    assert report["unused"] == 1
    assert report["trainers"][0]["id"] == "pt-5"


def test_unknown_synthetic_data_does_not_claim_source_verification(trainer):
    """Distinguish synthetic fixtures from teams checked against the reference."""
    assert evidence(trainer) == {"status": "not_cross_checked"}


def test_major_search_and_seeded_simulation(opening_rival, player, tmp_path):
    """Exercise trainer filtering and repeatable simulation on a known encounter."""
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine

    from platinum.api import create_app
    from platinum.storage import Base, Repository

    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}")
    Base.metadata.create_all(engine)
    with TestClient(create_app(Repository(engine), (opening_rival,))) as client:
        listed = client.get(
            "/api/v1/trainers",
            params={"query": "piplup", "major_only": True, "supported_only": True},
        ).json()
        assert listed[0]["primary_evidence"]["status"] == "matched"
        assert listed[0]["location"] == "Route 201"
        assert client.get("/api/v1/trainers?query=missing").json() == []
        response = client.post(
            "/api/v1/battles/simulate",
            json={
                "player": [player.model_dump(mode="json")],
                "trainer_id": opening_rival.id,
                "budget": {"trials": 12, "seed": 912},
            },
        )
        assert response.status_code == 200, response.text
        assert response.json()["versions"]["trainer_policy"] == TRAINER_POLICY_VERSION
    engine.dispose()
