"""Transparent one-turn player policy; opponent scoring lives in trainer_ai."""

from typing import TypedDict

from platinum.actions import action_move as action_move
from platinum.actions import legal_actions as legal_actions
from platinum.catalog import MOVES
from platinum.domain import Battle, Stages, Trainer, replace
from platinum.mechanics import outcomes, scaled
from platinum.trainer_ai import opponent_distribution as opponent_distribution
from platinum.trainer_ai import trainer_decision as trainer_decision
from platinum.trainer_ai import trainer_scores as trainer_scores


class RankedAction(TypedDict):
    action: dict[str, object]
    faint_risk: float
    expected_incoming: float
    expected_damage: float
    immediate_ko_probability: float
    reasons: list[str]


def rank_player(state: Battle, trainer: Trainer) -> list[RankedAction]:
    """Rank legal actions by immediate faint risk, knockout odds and expected damage."""
    active, opponent = state.player[state.active_player], state.opponent[state.active_opponent]

    # The trainer chooses a move before seeing our switch. Evaluate that same
    # move distribution against each possible switch-in.
    enemy_actions = opponent_distribution(state, trainer)
    rankings: list[RankedAction] = []

    for action in legal_actions(state):
        target = (
            replace(state.player[action.slot], stages=Stages())
            if action.kind == "switch"
            else active
        )

        incoming = faint = outgoing = ko = 0.0
        damage_if_acting = ko_if_acting = 0.0
        if action.kind != "switch":
            move = MOVES[action_move(active, action)]
            own = outcomes(active, opponent, move)
            damage_if_acting = sum(min(d, opponent.hp) * p for d, p in own)
            ko_if_acting = sum(p for d, p in own if d >= opponent.hp)

        for enemy_action, chance in enemy_actions:
            enemy_move = MOVES[action_move(opponent, enemy_action)]
            first = 0.0
            if action.kind != "switch":
                my_key = (move.priority, scaled(active.stats.speed, active.stages.speed))
                enemy_key = (
                    enemy_move.priority,
                    scaled(opponent.stats.speed, opponent.stages.speed),
                )
                first = 1.0 if my_key > enemy_key else 0.5 if my_key == enemy_key else 0.0

            enemy_outcomes = outcomes(opponent, target, enemy_move)
            enemy_ko = sum(p for d, p in enemy_outcomes if d >= target.hp)
            enemy_damage = sum(min(d, target.hp) * p for d, p in enemy_outcomes)

            # A faster knockout prevents the other attack. Speed ties split both orders.
            enemy_acts = 1 - first * ko_if_acting
            player_acts = 1 - (1 - first) * enemy_ko
            incoming += chance * enemy_acts * enemy_damage
            faint += chance * enemy_acts * enemy_ko
            outgoing += chance * player_acts * damage_if_acting
            ko += chance * player_acts * ko_if_acting

        rankings.append(
            {
                "action": action.model_dump(),
                "faint_risk": faint,
                "expected_incoming": incoming,
                "expected_damage": outgoing,
                "immediate_ko_probability": ko,
                "reasons": [
                    "Minimize active faint risk",
                    "Prefer immediate KO and damage",
                    "One turn at current stats. Ignores recoil, setup and future value.",
                ],
            }
        )

    rankings.sort(
        key=lambda r: (
            r["faint_risk"],
            -r["immediate_ko_probability"],
            -r["expected_damage"],
            r["expected_incoming"],
        )
    )
    return rankings
