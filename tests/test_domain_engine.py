import random

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from platinum.catalog import MOVES, multiplier
from platinum.domain import Action, AnalysisError, Battle, MoveSlot, Stages, replace
from platinum.engine import run_battle, select_opponent, step
from platinum.mechanics import damage, outcomes, scaled
from platinum.policy import legal_actions, rank_player, trainer_scores
from platinum.support import preflight


def test_cross_field_validation(player):
    """Reject inconsistent member data even when individual fields are in range."""
    for changes in (
        {"hp": 100},
        {"location": "dead"},
        {"types": ("water", "water")},
        {"moves": (player.moves[0], player.moves[0])},
    ):
        with pytest.raises(ValidationError):
            replace(player, **changes)


@pytest.mark.parametrize(
    "changes,code",
    [
        ({"ability": None}, "UNSUPPORTED_ABILITY"),
        ({"held_item": "oran-berry"}, "UNSUPPORTED_ITEM"),
        ({"status": "sleep"}, "UNSUPPORTED_STATUS"),
        ({"location": "dead", "hp": 0}, "INELIGIBLE"),
        ({"moves": (MoveSlot(move="unknown", pp=1),)}, "UNSUPPORTED_MOVE"),
    ],
)
def test_support_fail_closed(player, trainer, changes, code):
    """Check the specific rejection code for each unsupported member state."""
    with pytest.raises(AnalysisError) as exc:
        preflight((replace(player, **changes),), trainer)
    assert code in {p.code for p in exc.value.problems}


def test_catalog_extension_does_not_silently_enable_unverified_effect(player, trainer, monkeypatch):
    """Keep newly cataloged moves gated until their effects are implemented."""
    from dataclasses import replace as replace_fact

    monkeypatch.setitem(
        MOVES, "unverified", replace_fact(MOVES["growl"], id="unverified", effect="confuse")
    )
    mon = replace(player, moves=(MoveSlot(move="unverified", pp=1),))
    with pytest.raises(AnalysisError) as exc:
        preflight((mon,), trainer)
    assert exc.value.problems[0].code == "UNSUPPORTED_MOVE_EFFECT"


def test_unsupported_ai(player, trainer):
    """Reject an unknown AI module before choosing a move."""
    with pytest.raises(AnalysisError, match="Double Battle"):
        preflight((player,), replace(trainer, ai_flags=("Double Battle",)))


def test_basic_ai_golden(player, trainer):
    """Compare Basic scoring against a fixed reference matchup."""
    state = Battle(player=(player,), opponent=trainer.team)
    assert [r["score"] for r in trainer_scores(state, trainer)] == [100, 100, 100]
    state = replace(state, player=(replace(player, stages=Stages(attack=-6)),))
    assert [r["score"] for r in trainer_scores(state, trainer)] == [100, 90, 100]
    rng = random.Random(2)
    slots = [select_opponent(state, trainer, rng).slot for _ in range(4000)]
    assert set(slots) == {0, 2}
    assert 0.45 < slots.count(0) / len(slots) < 0.55


def test_damage_hand_calculated(player, trainer):
    """Check integer rounding against independently calculated damage."""
    # L10, power40, SpA20, SpD8 => floor(6*40*20/8/50)+2 = 14.
    # random 85: floor(14*.85)=11; STAB floor(11*1.5)=16.
    assert damage(player, trainer.team[0], MOVES["water-gun"], 85) == 16
    assert damage(player, trainer.team[0], MOVES["water-gun"], 100) == 21
    assert damage(player, trainer.team[0], MOVES["water-gun"], 100, True) == 42
    reduced = replace(player, stages=Stages(special_attack=-6))
    assert damage(reduced, trainer.team[0], MOVES["water-gun"], 100, True) == 42


def test_type_chart_gen4():
    """Protect generation-specific type interactions from later rule changes."""
    assert multiplier("ghost", "steel") == 1
    assert multiplier("normal", "ghost") == 0
    assert multiplier("water", "rock") == 4


@given(st.integers(1, 999), st.integers(-6, 6))
def test_stage_bounds(stat, stage):
    """Exercise valid stage modifiers across a range of base stats."""
    assert 1 <= scaled(stat, stage) <= 4 * stat


def test_distribution(player, trainer):
    """Check that enumerated damage outcomes account for all probability mass."""
    values = outcomes(player, trainer.team[0], MOVES["tackle"])
    assert sum(p for _, p in values) == pytest.approx(1)
    assert values[0] == pytest.approx((0, 0.05))


def test_priority_pp_and_faint(player, trainer):
    """Check priority order, spent PP and the final knockout against the original state."""
    enemy = replace(trainer.team[0], hp=1)
    state = Battle(player=(player,), opponent=(enemy,))
    after, trace = step(
        state, Action(kind="move", slot=2), Action(kind="move", slot=2), random.Random(5)
    )
    damage_events = [e for e in trace if e["event"] == "damage"]
    assert damage_events[0]["pokemon"] == enemy.id
    assert after.player[0].moves[2].pp == 24
    assert after.opponent[0].hp == 0
    assert player.hp == 32  # immutable original


def test_switch_resets_stages_and_takes_hit(player, trainer):
    """Route damage to the incoming member and clear the outgoing member's stages."""
    reserve = replace(player, id="reserve", location="box")
    active = replace(player, stages=Stages(attack=-4))
    state = Battle(player=(active, reserve), opponent=trainer.team)
    result, trace = step(
        state, Action(kind="switch", slot=1), Action(kind="move", slot=2), random.Random(5)
    )
    assert result.player[0].stages.attack == 0
    assert result.active_player == 1
    assert result.player[1].hp < reserve.hp
    assert trace[0]["event"] == "switch"


def test_struggle_when_pp_exhausted(player, trainer):
    """Exercise the fallback action when every learned move is depleted."""
    player = replace(player, moves=tuple(replace(m, pp=0) for m in player.moves))
    state = Battle(player=(player,), opponent=trainer.team)
    assert legal_actions(state) == (Action(kind="struggle"),)
    result, trace = step(
        state, Action(kind="struggle"), Action(kind="move", slot=1), random.Random(1)
    )
    assert result.player[0].hp == 24
    assert any(e["event"] == "recoil" for e in trace)


def test_illegal_action_rejected(player, trainer):
    """Reject commands that are unavailable in the current battle state."""
    with pytest.raises(AnalysisError):
        step(
            Battle(player=(player,), opponent=trainer.team),
            Action(kind="switch", slot=0),
            Action(kind="move"),
            random.Random(1),
        )


def test_reproducible_battle(player, trainer):
    """Check that replaying a seed reproduces the battle and its events."""
    assert run_battle((player,), trainer, 20) == run_battle((player,), trainer, 20)
    state, trace, result = run_battle((player,), trainer, 20)
    assert result == "win"
    assert all(0 <= p.hp <= p.stats.hp for p in state.player + state.opponent)
    assert trace


def test_ranked_actions_are_legal(player, trainer):
    """Require every action recommended by the policy to be executable."""
    state = Battle(player=(player,), opponent=trainer.team)
    ranked = rank_player(state, trainer)
    assert all(Action.model_validate(r["action"]) in legal_actions(state) for r in ranked)
    assert ranked[0]["action"] == {"kind": "move", "slot": 2}
