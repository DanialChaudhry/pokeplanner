"""Pinned Expert_StatusDefenseDown script vectors; comments are not the oracle."""

import pytest

from platinum.catalog import MOVES
from platinum.domain import Action, AnalysisError, Battle, MoveSlot, Stages, replace
from platinum.support import preflight
from platinum.trainer_ai import opponent_distribution, trainer_scores


def fixture(player, trainer, *, own_hp=100, target_hp=100, defense=0, flags=("Expert",)):
    """Set both HP values and the target's defense stage for Expert scoring tests."""
    enemy = replace(
        trainer.team[0],
        hp=own_hp,
        stats=replace(trainer.team[0].stats, hp=100),
        moves=(MoveSlot(move="pound", pp=35), MoveSlot(move="tail-whip", pp=30)),
    )
    target = replace(
        player, hp=target_hp, stats=replace(player.stats, hp=100), stages=Stages(defense=defense)
    )
    trainer = replace(trainer, team=(enemy,), ai_flags=flags)
    return Battle(player=(target,), opponent=trainer.team), trainer


class Fixed:
    def __init__(self, draw):
        """Prepare a fixed byte and a counter for random scoring instructions."""
        self.draw = draw
        self.calls = 0

    def randrange(self, stop):
        """Verify the expected byte range and count each scoring draw."""
        assert stop == 256
        self.calls += 1
        return self.draw


@pytest.mark.parametrize(
    "own_hp,target_hp,defense,expected,draws",
    [
        (100, 100, 0, 100, 0),
        (70, 71, -2, 100, 0),  # Attack HP must be strictly below 70.
        (69, 100, -2, 98, 1),
        (100, 100, -3, 98, 1),
        (69, 71, -3, 98, 1),  # Both conditions trigger one draw, not two.
        (70, 70, 0, 98, 0),  # Defender HP equal to 70 DOES incur the penalty.
        (69, 70, -3, 96, 1),
    ],
)
def test_source_thresholds(player, trainer, own_hp, target_hp, defense, expected, draws):
    """Check the Expert module at the source script's HP and stage boundaries."""
    state, trainer = fixture(player, trainer, own_hp=own_hp, target_hp=target_hp, defense=defense)
    source = Fixed(50)
    assert trainer_scores(state, trainer, source)[1]["score"] == expected
    assert source.calls == draws


def test_random_threshold_and_exact_tie_probability(player, trainer):
    """Verify the exact score change at the random cutoff and its effect on ties."""
    state, trainer = fixture(player, trainer, own_hp=69)
    assert trainer_scores(state, trainer, Fixed(49))[1]["score"] == 100
    assert trainer_scores(state, trainer, Fixed(50))[1]["score"] == 98
    # Tail Whip ties only on 50/256 byte draws; then wins half the tie choices.
    assert opponent_distribution(state, trainer) == [
        (Action(kind="move", slot=0), 231 / 256),
        (Action(kind="move", slot=1), 25 / 256),
    ]


def test_combined_modules_integrate_independent_penalty_and_bonus(player, trainer):
    """Combine independent module draws when computing the final choice distribution."""
    state, trainer = fixture(
        player, trainer, own_hp=69, flags=("Basic", "Expert", "Prioritize Extremes", "Risky")
    )
    # E: -2 with 206/256; X: +2 with 156/256. Tail Whip wins for (!E & X),
    # splits ties for (!E & !X) and (E & X), and loses for (E & !X).
    expected_status = (50 * 156 + (50 * 100 + 206 * 156) / 2) / (256 * 256)
    distribution = dict(opponent_distribution(state, trainer))
    assert distribution[Action(kind="move", slot=1)] == expected_status
    assert sum(distribution.values()) == 1


def test_percentages_are_floored_before_comparison(player, trainer):
    """Check fractional HP values near a whole-percent threshold."""
    state, trainer = fixture(player, trainer)
    target = replace(state.player[0], hp=22, stats=replace(state.player[0].stats, hp=31))
    # 22/31 = 70.967...%, floored to 70 => deterministic penalty.
    state = replace(state, player=(target,))
    assert trainer_scores(state, trainer)[1]["score"] == 98


@pytest.mark.parametrize("move", ["growl", "withdraw", "harden"])
def test_unimplemented_expert_branches_fail_before_probabilities(player, trainer, move):
    """Reject unmodeled Expert effects before reporting move probabilities."""
    enemy = replace(trainer.team[0], moves=(MoveSlot(move=move, pp=0),))
    trainer = replace(trainer, team=(enemy,), ai_flags=("Expert",))
    state = Battle(player=(player,), opponent=trainer.team)
    with pytest.raises(AnalysisError) as exc:
        preflight((player,), trainer)
    assert exc.value.problems[0].code == "UNSUPPORTED_AI_EFFECT"
    with pytest.raises(AnalysisError, match="Expert"):
        opponent_distribution(state, trainer)


def test_risky_current_effects_fall_through_without_draws(player, trainer):
    """Confirm that supported moves leave the Risky module's random stream untouched."""
    for move in set(MOVES) - {"struggle"}:
        enemy = replace(trainer.team[0], moves=(MoveSlot(move=move, pp=MOVES[move].pp),))
        trainer = replace(trainer, team=(enemy,), ai_flags=("Risky",))
        preflight((player,), trainer)
        source = Fixed(255)
        row = trainer_scores(Battle(player=(player,), opponent=trainer.team), trainer, source)[0]
        assert row["score"] == 100
        assert not row["rules"]
        assert source.calls == 0


def test_basic_penalty_expert_and_extremes_stack_at_defense_floor(player, trainer):
    """Combine all active score adjustments when defense is already at its minimum."""
    state, trainer = fixture(
        player, trainer, defense=-6, target_hp=70, flags=("Basic", "Expert", "Prioritize Extremes")
    )
    # Basic -10, Expert random -2 plus low target HP -2, Extremes +2.
    assert trainer_scores(state, trainer, Fixed(255))[1]["score"] == 88
