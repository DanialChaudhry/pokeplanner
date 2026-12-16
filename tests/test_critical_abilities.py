"""CalcCriticalMulti ability ordering and independent probability vectors."""

import pytest

from platinum.catalog import MOVES
from platinum.domain import Action, Battle, MoveSlot, replace
from platinum.engine import step
from platinum.mechanics import critical_probability, damage, outcomes
from platinum.support import preflight


class ZeroDraws:
    def __init__(self):
        """Start a log of the requested draw ranges."""
        self.stops = []

    def randrange(self, stop):
        """Force the lowest draw and record whether the engine consumed it."""
        self.stops.append(stop)
        return 0


@pytest.mark.parametrize("ability", ["battle-armor", "shell-armor"])
def test_armor_suppresses_critical_but_keeps_source_draw(player, trainer, ability):
    """Check the draw sequence when armor blocks a rolled critical hit."""
    player = replace(player, ability=ability, moves=(MoveSlot(move="growl", pp=40),))
    trainer = replace(
        trainer, team=(replace(trainer.team[0], moves=(MoveSlot(move="water-gun", pp=25),)),)
    )
    preflight((player,), trainer)
    source = ZeroDraws()
    state, events = step(
        Battle(player=(player,), opponent=trainer.team),
        Action(kind="move"),
        Action(kind="move"),
        source,
    )
    hit = next(e for e in events if e["event"] == "damage")
    assert hit["critical"] is False
    assert source.stops == [100, 100, 16, 16]
    assert state.player[0].hp == player.hp - hit["damage"]
    assert critical_probability(player) == 0


@pytest.mark.parametrize("ability", ["battle-armor", "shell-armor"])
def test_armor_outcomes_have_only_sixteen_noncritical_rolls(player, trainer, ability):
    """Account for all probability mass after armor removes the critical branch."""
    target = replace(trainer.team[0], ability=ability)
    distribution = outcomes(player, target, MOVES["water-gun"])
    assert len(distribution) == 16
    assert sum(p for _, p in distribution) == 1
    assert max(d for d, _ in distribution) == 21  # raw14 * STAB1.5, no critical branch.


def test_sniper_tripled_critical_and_exact_outcome_mass(player, trainer):
    """Check both Sniper's damage multiplier and the weight of its critical rolls."""
    attacker = replace(player, ability="sniper")
    preflight((attacker,), trainer)
    # raw14 * 3 = 42, then STAB = 63; ordinary maximum remains 21.
    assert damage(attacker, trainer.team[0], MOVES["water-gun"], 100, True) == 63
    assert damage(attacker, trainer.team[0], MOVES["water-gun"], 85, True) == 52
    assert damage(attacker, trainer.team[0], MOVES["water-gun"], 100, False) == 21
    distribution = outcomes(attacker, trainer.team[0], MOVES["water-gun"])
    assert sum(p for d, p in distribution if d > 21) == 1 / 16


def test_sniper_cannot_bypass_shell_armor(player, trainer):
    """Give the defender's critical immunity precedence over Sniper."""
    attacker = replace(player, ability="sniper")
    target = replace(trainer.team[0], ability="shell-armor")
    distribution = outcomes(attacker, target, MOVES["water-gun"])
    assert max(d for d, _ in distribution) == 21
