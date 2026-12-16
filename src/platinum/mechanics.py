"""Pure Gen IV ordinary-damage functions for the support-gated effect subset."""

from functools import lru_cache

from platinum.catalog import Move, multiplier
from platinum.domain import Pokemon

CHART_ORDER = {
    "normal": "rock steel ghost",
    "water": "fire water grass ground rock dragon",
    "grass": "fire water grass poison ground flying bug rock dragon steel",
    "flying": "electric grass fighting bug rock steel",
    "ice": "water grass ice ground flying dragon steel fire",
    "fighting": "normal ice poison flying psychic bug rock dark steel ghost",
    "rock": "fire ice fighting ground flying bug steel",
    "ground": "fire electric grass poison flying bug rock steel",
    "dragon": "dragon steel",
    "bug": "fire grass fighting poison flying psychic ghost dark steel",
    "dark": "fighting psychic ghost dark steel",
    "steel": "fire water electric ice rock steel",
}

CRITICAL_PREVENTION = {"battle-armor", "shell-armor"}
SUPPORTED_MOVE_EFFECTS = {"damage", "lower-attack", "lower-defense", "raise-defense", "nothing"}


def critical_probability(defender: Pokemon) -> float:
    """Return the critical hit chance after checking the defender's ability."""
    return 0.0 if defender.ability in CRITICAL_PREVENTION else 1 / 16


def scaled(stat: int, stage: int) -> int:
    """Apply a stat stage as an integer ratio with a minimum result of one."""
    return max(1, stat * max(2, 2 + stage) // max(2, 2 - stage))


def damage(
    attacker: Pokemon, defender: Pokemon, move: Move, roll: int = 100, critical: bool = False
) -> int:
    """Calculate damage for one hit using the specified roll and critical result.

    Preserve the integer rounding order in battle_lib.c and battle_script.c.
    """
    if not 85 <= roll <= 100:
        raise ValueError("damage roll must be 85..100")
    if not move.power:
        return 0

    value = raw_damage(attacker, defender, move, critical)
    value *= (3 if attacker.ability == "sniper" else 2) if critical else 1
    value = max(1, value * roll // 100)
    return apply_type_damage(attacker, defender, move, value)


def raw_damage(attacker: Pokemon, defender: Pokemon, move: Move, critical: bool = False) -> int:
    """CalcMoveDamage before critical multiplier, variance, STAB and types.

    Source returns 2 for status-class moves. This artificial value is relevant
    to post-KO AI only; actual status moves must continue to deal zero damage.
    """
    if move.category == "status":
        return 2

    physical = move.category == "physical"
    attack_stat = "attack" if physical else "special_attack"
    defense_stat = "defense" if physical else "special_defense"
    attack_stage = getattr(attacker.stages, attack_stat)
    defense_stage = getattr(defender.stages, defense_stat)

    if critical:
        # A critical hit ignores only the stages that would reduce its damage.
        attack_stage = max(0, attack_stage)
        defense_stage = min(0, defense_stage)

    attack = scaled(getattr(attacker.stats, attack_stat), attack_stage)
    defense = scaled(getattr(defender.stats, defense_stat), defense_stage)

    power = move.power
    pinch = {"overgrow": "grass", "blaze": "fire", "torrent": "water"}
    if attacker.hp <= attacker.stats.hp // 3 and pinch.get(attacker.ability or "") == move.type:
        power = power * 150 // 100
    return (2 * attacker.level // 5 + 2) * power * attack // defense // 50 + 2


def apply_type_damage(attacker: Pokemon, defender: Pokemon, move: Move, value: int) -> int:
    """Apply same-type and matchup bonuses while preserving zeros from AI overflow."""
    if move.effect != "struggle":
        if move.type in attacker.types:
            value = value * 15 // 10

        # Source chart order, independent of type slot order, matters for rounding.
        ordered = sorted(
            defender.types,
            key=lambda t: (
                CHART_ORDER[move.type].split().index(t)
                if t in CHART_ORDER[move.type].split()
                else -1
            ),
        )
        for type_ in ordered:
            factor = multiplier(move.type, type_)
            if factor == 0:
                return 0
            if value:
                value = max(1, value * factor // 2)
    return value


def blocked_drop(defender: Pokemon, effect: str, move_id: str) -> bool:
    """Check whether the defender's ability prevents this move's stat reduction."""
    return (
        defender.ability in {"clear-body", "white-smoke"}
        or effect == "lower-attack"
        and defender.ability == "hyper-cutter"
        or move_id == "growl"
        and defender.ability == "soundproof"
    )


@lru_cache(maxsize=4096)
def outcomes(attacker: Pokemon, defender: Pokemon, move: Move) -> tuple[tuple[int, float], ...]:
    """Enumerate damage and probability for misses, normal hits and critical hits."""
    accuracy = move.accuracy / 100 if move.accuracy else 1.0
    values = [(0, 1 - accuracy)] if accuracy < 1 else []
    chance = critical_probability(defender)

    # Each of the 16 damage rolls gets an equal share of its hit and critical branch.
    for critical, probability in ((False, 1 - chance), (True, chance)):
        if not probability:
            continue
        values.extend(
            (damage(attacker, defender, move, roll, critical), accuracy * probability / 16)
            for roll in range(85, 101)
        )

    return tuple(values)
