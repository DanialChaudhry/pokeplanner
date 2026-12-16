"""Two-sided, single-hit calculations for hypothetical matchups."""

from platinum.actions import action_move, legal_actions
from platinum.catalog import MOVES, SPECIES_BASE_STATS, SPECIES_NAMES
from platinum.domain import Action, AnalysisError, Battle, Model, Pokemon, reject
from platinum.engine import action_order
from platinum.mechanics import blocked_drop, critical_probability, damage, outcomes, scaled
from platinum.stats import STAT_ORDER
from platinum.support import pokemon_problems

NATURES = (
    "Hardy Lonely Brave Adamant Naughty Bold Docile Relaxed Impish Lax "
    "Timid Hasty Serious Jolly Naive Modest Mild Quiet Bashful Rash "
    "Calm Gentle Sassy Careful Quirky"
).split()


class MatchupRequest(Model):
    player: Pokemon
    opponent: Pokemon


def move_preview(attacker: Pokemon, defender: Pokemon, action: Action) -> dict[str, object]:
    """Compute hit ranges, knockout odds and any blocked or capped stat changes."""
    move = MOVES[action_move(attacker, action)]
    normal = [damage(attacker, defender, move, roll) for roll in range(85, 101)]
    critical = []
    if move.power and critical_probability(defender):
        critical = [damage(attacker, defender, move, roll, True) for roll in range(85, 101)]

    # The range shows ordinary hits as a fraction of max HP. KO odds use current HP
    # and include the chance of missing or landing a critical hit.
    ko = sum(prob for amount, prob in outcomes(attacker, defender, move) if amount >= defender.hp)

    effect = move.effect
    if effect.startswith("lower-"):
        if blocked_drop(defender, effect, move.id):
            effect = "blocked"
        elif getattr(defender.stages, effect.removeprefix("lower-")) == -6:
            effect = "already-at-minimum"
    if effect.startswith("raise-") and getattr(attacker.stages, effect.removeprefix("raise-")) == 6:
        effect = "already-at-maximum"

    return {
        "slot": action.slot,
        "kind": action.kind,
        "name": move.id,
        "power": move.power,
        "type": move.type,
        "priority": move.priority,
        "accuracy": move.accuracy or None,
        "category": move.category,
        "effect": "raise-defense-by-two"
        if effect == "raise-defense" and move.stage_change == 2
        else effect,
        "pp": attacker.moves[action.slot].pp if action.kind == "move" else None,
        "rolls": normal,
        "critical_rolls": critical,
        "ko": ko,
        "range_fraction": [normal[0] / defender.stats.hp, normal[-1] / defender.stats.hp],
    }


def combatant(state: Battle, side: str) -> dict[str, object]:
    """Combine one side's effective stats and move previews for the matchup panel."""
    mon, target = state.player[0], state.opponent[0]
    if side == "opponent":
        mon, target = target, mon

    stats = {
        key: scaled(getattr(mon.stats, key), getattr(mon.stages, key, 0)) for key in STAT_ORDER
    }
    return {
        "name": SPECIES_NAMES.get(mon.species_id, mon.id),
        "nature": NATURES[mon.nature] if mon.nature is not None else None,
        "ivs": dict(zip(STAT_ORDER, mon.ivs, strict=True)) if mon.ivs else None,
        "evs": dict(zip(STAT_ORDER, mon.evs, strict=True)) if mon.evs else None,
        "base": SPECIES_BASE_STATS.get(mon.species_id),
        "effective": stats,
        "moves": [move_preview(mon, target, action) for action in legal_actions(state, side)],
    }


def preview(request: MatchupRequest) -> dict[str, object]:
    """Validate both combatants and compare turn order for each pair of moves."""
    player, opponent = request.player, request.opponent
    problems = pokemon_problems(player, "player") + pokemon_problems(opponent, "opponent")
    if problems:
        raise AnalysisError(problems)
    if player.id == opponent.id:
        raise reject("INVALID_TEAM", "Use distinct member IDs for the two sides")

    state = Battle(player=(player,), opponent=(opponent,))
    order = []
    for a in legal_actions(state, "player"):
        row = []
        for b in legal_actions(state, "opponent"):
            left, right = action_order(player, a), action_order(opponent, b)
            row.append("tie" if left == right else "player" if left > right else "opponent")
        order.append(row)

    return {
        "player": combatant(state, "player"),
        "opponent": combatant(state, "opponent"),
        "order": order,
    }
