import random
from collections import Counter

import pytest

from platinum.catalog import MOVES
from platinum.domain import Action, Battle, MoveSlot, Stages, replace
from platinum.engine import select_opponent, step
from platinum.support import preflight
from platinum.trainer_ai import opponent_distribution, trainer_decision, trainer_scores


def setup_state(player, trainer, moves, flags):
    """Build a battle with the requested AI modules and full-PP opponent moves."""
    enemy = replace(trainer.team[0], moves=tuple(MoveSlot(move=m, pp=MOVES[m].pp) for m in moves))
    trainer = replace(trainer, team=(enemy,), ai_flags=flags)
    return Battle(player=(player,), opponent=trainer.team), trainer


def test_evaluate_attack_damage_comparison(player, trainer):
    """Check how relative damage affects the Evaluate Attack score."""
    # Against Defense 8, max ordinary damage is 7 (Tackle) versus 9 (Quick Attack).
    player = replace(player, stats=replace(player.stats, defense=8))
    state, trainer = setup_state(
        player, trainer, ("tackle", "quick-attack", "growl"), ("Basic", "Evaluate Attack")
    )
    rows = trainer_scores(state, trainer)
    assert [row["score"] for row in rows] == [99, 100, 100]
    assert rows[0]["rules"][0]["rule"] == "EvalAttack_NotHighestDamage"


def test_priority_effect_kill_bonus(player, trainer):
    """Award the priority bonus on a move that can finish the target."""
    state, trainer = setup_state(
        replace(player, hp=1), trainer, ("tackle", "quick-attack", "growl"), ("Evaluate Attack",)
    )
    assert [row["score"] for row in trainer_scores(state, trainer)] == [104, 106, 100]
    assert opponent_distribution(state, trainer) == [(Action(kind="move", slot=1), 1.0)]


def test_depleted_damage_move_still_compared(player, trainer):
    """Include depleted moves in the damage benchmark for usable attacks."""
    player = replace(player, stats=replace(player.stats, defense=8))
    state, trainer = setup_state(player, trainer, ("tackle", "quick-attack"), ("Evaluate Attack",))
    enemy = state.opponent[0]
    enemy = replace(enemy, moves=(enemy.moves[0], replace(enemy.moves[1], pp=0)))
    state = replace(state, opponent=(enemy,))
    rows = trainer_scores(state, trainer)
    assert len(rows) == 1
    assert rows[0]["score"] == 99


def test_extremes_exact_marginal_and_seeded_frequency(player, trainer):
    """Compare sampled move frequencies with the exact random bonus distribution."""
    state, trainer = setup_state(
        player, trainer, ("pound", "growl"), ("Basic", "Evaluate Attack", "Prioritize Extremes")
    )
    distribution = dict(
        (a.slot, probability) for a, probability in opponent_distribution(state, trainer)
    )
    # Status gains +2 for 156/256 draws. Otherwise the two moves tie.
    assert distribution == {0: 50 / 256, 1: 206 / 256}
    rng = random.Random(620)
    counts = Counter(select_opponent(state, trainer, rng).slot for _ in range(10000))
    assert counts[1] / 10000 == pytest.approx(206 / 256, abs=0.015)
    decision = trainer_decision(state, trainer, 91)
    assert decision == trainer_decision(state, trainer, 91)
    assert decision["scores"][1]["rules"][-1]["threshold"] == 100
    assert decision["action_distribution"][1]["probability"] == 206 / 256


def test_no_extremes_bonus_on_ordinary_damage(player, trainer):
    """Reserve the Extremes bonus for the supported status effects."""
    state, trainer = setup_state(player, trainer, ("tackle", "pound"), ("Prioritize Extremes",))
    assert all(not row["rules"] for row in trainer_scores(state, trainer))


def test_quad_effectiveness_random_rule_threshold(player, trainer):
    """Exercise both sides of the random cutoff for a fourfold type advantage."""
    target = replace(player, hp=999, stats=replace(player.stats, hp=999), types=("rock", "ground"))
    state, trainer = setup_state(target, trainer, ("water-gun",), ("Evaluate Attack",))

    class Fixed:
        def __init__(self, value):
            """Choose a byte at the scoring threshold under test."""
            self.value = value

        def randrange(self, stop):
            """Return that byte and verify that the rule requested a byte-sized draw."""
            assert stop == 256
            return self.value

    assert trainer_scores(state, trainer, Fixed(79))[0]["score"] == 100
    assert trainer_scores(state, trainer, Fixed(80))[0]["score"] == 102
    assert trainer_scores(state, trainer, Fixed(255))[0]["rules"][0]["probability"] == 176 / 256


def test_weaker_quad_effective_move_ends_evaluate_attack_before_random_bonus(player, trainer):
    """Keep a weaker attack from reaching the later random bonus branch."""
    target = replace(
        player, hp=999, stats=replace(player.stats, hp=999, defense=8), types=("rock", "ground")
    )
    state, trainer = setup_state(
        target, trainer, ("water-gun", "wing-attack"), ("Evaluate Attack",)
    )
    enemy = replace(
        state.opponent[0], stats=replace(state.opponent[0].stats, attack=100, special_attack=1)
    )
    state = replace(state, opponent=(enemy,))

    # Water Gun: base2 * 4 = 8; Wing Attack: base62 * STAB / Rock = 46.
    # The script jumps to ScoreMinus1 and PopOrEnd; there is no +2 chance.
    class NoDraws:
        def randrange(self, stop):
            """Fail if a scoring branch consumes a draw after its early exit."""
            raise AssertionError("No random opcode is reachable")

    rows = trainer_scores(state, trainer, NoDraws())
    assert [row["score"] for row in rows] == [99, 100]
    assert opponent_distribution(state, trainer) == [(Action(kind="move", slot=1), 1.0)]


def test_defense_boost_and_basic_cap(player, trainer):
    """Penalize a defensive boost that would leave the stat at its cap."""
    state, trainer = setup_state(player, trainer, ("withdraw",), ("Basic",))
    state = replace(state, opponent=(replace(state.opponent[0], stages=Stages(defense=6)),))
    assert trainer_scores(state, trainer)[0]["score"] == 90
    before_pp = state.opponent[0].moves[0].pp
    result, events = step(state, Action(kind="move", slot=1), Action(kind="move"), random.Random(1))
    assert result.opponent[0].stages.defense == 6
    assert result.opponent[0].moves[0].pp == before_pp - 1
    assert any(
        e["move"] == "withdraw" and e["before"] == e["after"] == 6
        for e in events
        if e["event"] == "stat"
    )


def test_splash_has_no_damage_or_hit_roll(player, trainer):
    """Verify that Splash bypasses the accuracy draw and deals no damage."""
    state, trainer = setup_state(player, trainer, ("splash",), ("Basic",))
    # Basic does not penalize Splash; do not invent a useful heuristic.
    assert trainer_scores(state, trainer)[0]["score"] == 100
    result, trace = step(state, Action(kind="move", slot=1), Action(kind="move"), random.Random(0))
    assert result.player[0].hp == player.hp
    assert result.opponent[0].moves[0].pp == 39
    assert trace[-1]["event"] == "no_effect"


def test_legacy_flag_alias_is_exact(player, trainer):
    """Check that an older flag spelling activates the same scoring rules."""
    state, old = setup_state(player, trainer, ("pound", "growl"), ("Damage Priority",))
    new = replace(old, ai_flags=("Prioritize Extremes",))
    preflight(state.player, old)
    assert opponent_distribution(state, old) == opponent_distribution(state, new)


@pytest.mark.parametrize("ability", ["swift-swim", "shed-skin"])
def test_conditionally_inert_abilities_reject_unmodeled_conditions(player, trainer, ability):
    """Reject abilities outside the conditions under which their effects are inert."""
    from platinum.domain import AnalysisError

    preflight((replace(player, ability=ability),), trainer)
    with pytest.raises(AnalysisError):
        preflight((replace(player, ability=ability, status="burn"),), trainer)
