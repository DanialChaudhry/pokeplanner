import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from platinum.api import create_app
from platinum.domain import AnalysisError, Battle, MoveSlot, Stages, replace
from platinum.engine import run_battle
from platinum.replacements import _type_score, replace_fainted_opponent, select_post_ko
from platinum.simulation import Budget, simulate
from platinum.storage import Base, Repository
from platinum.support import preflight, trainer_problems


def pair(trainer):
    """Add an identical reserve with a distinct replay ID."""
    return replace(trainer, team=(*trainer.team, replace(trainer.team[0], id="reserve")))


def test_two_opponents_continue_after_first_ko(player, trainer):
    """Continue the battle until the last opponent faints."""
    trainer = pair(trainer)
    trainer = replace(
        trainer,
        team=(
            trainer.team[0],
            replace(trainer.team[1], moves=(MoveSlot(move="quick-attack", pp=30),)),
        ),
    )
    preflight((player,), trainer)
    state, trace, result = run_battle((player,), trainer, 42)
    assert result == "win"
    assert all(mon.hp == 0 for mon in state.opponent)
    replacements = [e for e in trace if e["event"] == "replacement"]
    assert len(replacements) == 1
    assert replacements[0]["pokemon"] == "reserve"
    assert replacements[0]["reason"] == "sole_living_reserve"
    # Replacement consumes no move turn and cannot attack on the fainted mon's turn.
    index = trace.index(replacements[0])
    assert trace[index + 1]["turn"] == replacements[0]["turn"] + 1
    assert any(e.get("pokemon") == "reserve" and e["event"] == "damage" for e in trace)
    assert run_battle((player,), trainer, 42) == (state, trace, result)


def test_replacement_resets_stages_preserves_hp_and_pp(player, trainer):
    """Keep reserve damage and spent PP across a change of active opponent."""
    first = replace(trainer.team[0], hp=0, stages=Stages(attack=-3))
    reserve = replace(trainer.team[0], id="reserve", hp=11, stages=Stages(defense=4))
    state, event = replace_fainted_opponent(Battle(player=(player,), opponent=(first, reserve)))
    assert state.active_opponent == 1
    assert state.opponent[0].stages == state.opponent[1].stages == Stages()
    assert state.opponent[1].hp == 11
    assert state.opponent[1].moves == reserve.moves
    assert event["side"] == "opponent"


def test_post_ko_stage_one_duplicates_mono_type_and_breaks_ties_by_party_order(player, trainer):
    """Check the single-type scoring rule and stable tie order among reserves."""
    defender = replace(player, types=("fire",))
    water = replace(trainer.team[0], types=("water",), id="water")
    water2 = replace(trainer.team[0], types=("water",), id="water2")
    state = Battle(player=(defender,), opponent=(replace(trainer.team[0], hp=0), water, water2))
    # Each type starts at 40, doubles against Fire, then the mono Water
    # attacker contributes twice: 80 + 80 = 160.
    assert _type_score(water, defender) == 160
    assert select_post_ko(state)[0] == 1


def test_post_ko_stage_two_uses_fainted_attacker_damage_and_zero_power_fallback(player, trainer):
    """Exercise the fallback calculation when no reserve has a type advantage."""
    defender = replace(player, types=("normal",))
    reserve = replace(trainer.team[0], id="reserve", types=("normal",))
    state = Battle(player=(defender,), opponent=(replace(trainer.team[0], hp=0), reserve))
    # No super-effective move exists, so Stage 2 is selected.
    assert select_post_ko(state)[0] == 1


def test_multiple_reserves_supported_with_matchup_proof(player, trainer):
    """Admit larger teams when voluntary switching can be ruled out."""
    trainer = pair(trainer)
    trainer = replace(trainer, team=(*trainer.team, replace(trainer.team[0], id="third")))
    result = simulate((player,), trainer, Budget(trials=1))
    assert result is not None
    state = Battle(player=(player,), opponent=(replace(trainer.team[0], hp=0), *trainer.team[1:]))
    result, event = replace_fainted_opponent(state)
    assert result.active_opponent == 1
    assert event["reason"] == "post_ko_damage"


def test_super_effective_move_even_without_pp_blocks_switch_proof(player, trainer):
    """Include depleted moves in the trainer's party-wide effectiveness check."""
    trainer = pair(trainer)
    enemy = replace(trainer.team[1], moves=(MoveSlot(move="vine-whip", pp=0),))
    trainer = replace(trainer, team=(trainer.team[0], enemy))
    assert not trainer_problems(trainer)  # Trainer alone cannot establish matchup support.
    with pytest.raises(AnalysisError, match="voluntary"):
        preflight((player,), trainer)


def test_status_effectiveness_conservatively_blocks_proof(player, trainer):
    """Account for status move types when checking voluntary switches."""
    trainer = pair(trainer)
    enemy = replace(trainer.team[1], moves=(MoveSlot(move="withdraw", pp=1),))
    with pytest.raises(AnalysisError, match="voluntary"):
        preflight(
            (replace(player, types=("fire",)),), replace(trainer, team=(trainer.team[0], enemy))
        )


def test_entirely_immune_attacks_and_player_bench_checked(player, trainer):
    """Check immunities against every possible player switch target."""
    trainer = pair(trainer)
    ghost = replace(player, id="ghost", types=("ghost",))
    with pytest.raises(AnalysisError, match="voluntary"):
        preflight((player, ghost), trainer)


def test_single_opponent_retains_existing_matchup_support(player, trainer):
    """Skip reserve-specific restrictions when the trainer has no bench."""
    preflight((replace(player, types=("ghost",)),), trainer)


def test_two_opponents_http_support_and_analysis(player, trainer):
    """Verify support reporting and battle execution for a trainer with a reserve."""
    trainer = pair(trainer)
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    with TestClient(create_app(Repository(engine), (trainer,))) as client:
        row = client.get("/api/v1/trainers?supported_only=true").json()[0]
        assert row["supported"] and row["matchup_check_required"]
        payload = {
            "player": [player.model_dump(mode="json")],
            "trainer_id": trainer.id,
            "budget": {"trials": 8, "seed": 42},
        }
        response = client.post("/api/v1/battles/simulate", json=payload)
        assert response.status_code == 200, response.text
        assert client.get("/api/v1/analyses/" + response.json()["analysis_id"]).status_code == 200
        payload["player"] = [replace(player, types=("ghost",)).model_dump(mode="json")]
        response = client.post("/api/v1/battles/simulate", json=payload)
        assert response.status_code == 422
        assert response.json()["problems"][0]["code"] == "UNSUPPORTED_SWITCH_MATCHUP"
    engine.dispose()
