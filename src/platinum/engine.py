"""Deterministic state transitions; injected randomness and auditable events."""

import random
from functools import lru_cache
from typing import Protocol

from platinum.catalog import MOVES
from platinum.domain import Action, Battle, Pokemon, Stages, Trainer, reject, replace
from platinum.mechanics import CRITICAL_PREVENTION, blocked_drop, damage, scaled
from platinum.policy import action_move, legal_actions, opponent_distribution, rank_player
from platinum.replacements import replace_fainted_opponent
from platinum.trainer_ai import score_options, score_rules, select_from_scores, trainer_scores


class RandomSource(Protocol):
    def randrange(self, stop: int, /) -> int:
        """Draw an integer from zero up to, but excluding, the supplied bound."""
        ...


def put(state: Battle, side: str, slot: int, mon: Pokemon) -> Battle:
    """Replace one team member while preserving the previous battle state."""
    team = list(state.player if side == "player" else state.opponent)
    team[slot] = mon
    return replace(state, **{side: tuple(team)})


def select_opponent(state: Battle, trainer: Trainer, rng: RandomSource) -> Action:
    """Sample the trainer's score adjustments and break ties among the best moves."""
    return select_from_scores(trainer_scores(state, trainer, rng), rng)


def ai_event(
    state: Battle, trainer: Trainer, distribution: list[tuple[Action, float]] | None = None
) -> dict[str, object]:
    """Record the trainer's possible scores and move probabilities before the turn."""
    mon = state.opponent[state.active_opponent]
    choices = distribution if distribution is not None else opponent_distribution(state, trainer)
    return {
        "event": "ai_choices",
        "turn": state.turn + 1,
        "options": {action_move(mon, a): p for a, p in choices},
        "scores": {
            row.move: sorted({score for score, prob in score_options(row) if prob > 0})
            for row in score_rules(state, trainer)
        },
    }


def action_order(mon: Pokemon, action: Action) -> tuple[int, int]:
    """Sort actions by priority first and by stage-adjusted Speed second."""
    priority = 6 if action.kind == "switch" else MOVES[action_move(mon, action)].priority
    return priority, scaled(mon.stats.speed, mon.stages.speed)


def step(
    state: Battle,
    player: Action,
    opponent: Action,
    rng: RandomSource,
    *,
    detailed: bool = False,
    enemy_crits: bool | None = None,
) -> tuple[Battle, list[dict[str, object]]]:
    """Resolve two committed actions and return the next state and ordered events.

    Both sides choose before either acts. Forced replacements happen between turns.
    """
    for side, action in (("player", player), ("opponent", opponent)):
        if action not in legal_actions(state, side):
            raise reject("ILLEGAL_ACTION", f"Illegal {side} action")

    events: list[dict[str, object]] = []
    actions = {"player": player, "opponent": opponent}

    player_key = action_order(state.player[state.active_player], player)
    enemy_key = action_order(state.opponent[state.active_opponent], opponent)
    player_first = player_key > enemy_key
    if player_key == enemy_key:
        player_first = rng.randrange(2) == 0
        events.append({"event": "speed_tie", "player_first": player_first})
    sides = ("player", "opponent") if player_first else ("opponent", "player")

    for side in sides:
        other = "opponent" if side == "player" else "player"
        # The first action may have switched the target or knocked out the second actor.
        # Read both slots from the updated state before resolving each action.
        slot, target_slot = getattr(state, f"active_{side}"), getattr(state, f"active_{other}")
        mon, target = getattr(state, side)[slot], getattr(state, other)[target_slot]
        action = actions[side]

        # Log the intended move before a knockout can prevent it from executing.
        if detailed:
            move_id = None if action.kind == "switch" else action_move(mon, action)
            pp = mon.moves[action.slot].pp if action.kind == "move" else None
            events.append(
                {
                    "event": "action",
                    "side": side,
                    "pokemon": mon.id,
                    "move": move_id,
                    "pp": pp,
                    "accuracy": (MOVES[move_id].accuracy or 100) if move_id else None,
                    "skipped": not mon.hp or not target.hp,
                }
            )
        if mon.hp == 0 or target.hp == 0:
            continue

        if action.kind == "switch":
            state = put(state, side, slot, replace(mon, stages=Stages()))
            state = replace(state, **{f"active_{side}": action.slot})
            events.append(
                {"event": "switch", "side": side, "pokemon": getattr(state, side)[action.slot].id}
            )
            continue

        # A missed attack still spends PP. Struggle has no move slot to debit.
        move = MOVES[action_move(mon, action)]
        if action.kind == "move":
            slots = list(mon.moves)
            slots[action.slot] = replace(slots[action.slot], pp=slots[action.slot].pp - 1)
            mon = replace(mon, moves=tuple(slots))
            state = put(state, side, slot, mon)

        accuracy_roll = rng.randrange(100) if move.accuracy else None
        if accuracy_roll is not None and accuracy_roll >= move.accuracy:
            events.append(
                {"event": "miss", "pokemon": mon.id, "move": move.id, "roll": accuracy_roll}
            )
            continue

        if move.effect == "nothing":
            events.append({"event": "no_effect", "pokemon": mon.id, "move": move.id})
        elif move.effect.startswith("raise-"):
            stat = move.effect.removeprefix("raise-")
            stage = getattr(mon.stages, stat)
            mon = replace(
                mon, stages=replace(mon.stages, **{stat: min(6, stage + move.stage_change)})
            )
            state = put(state, side, slot, mon)
            events.append(
                {
                    "event": "stat",
                    "stat": stat,
                    "move": move.id,
                    "pokemon": mon.id,
                    "before": stage,
                    "after": getattr(mon.stages, stat),
                }
            )
        elif move.effect.startswith("lower-"):
            stat = move.effect.removeprefix("lower-")
            stage = getattr(target.stages, stat)
            if not blocked_drop(target, move.effect, move.id):
                target = replace(
                    target, stages=replace(target.stages, **{stat: max(-6, stage - 1)})
                )
                state = put(state, other, target_slot, target)
            events.append(
                {
                    "event": "stat",
                    "stat": stat,
                    "move": move.id,
                    "pokemon": target.id,
                    "before": stage,
                    "after": getattr(target.stages, stat),
                }
            )
        else:
            # CalcCriticalMulti draws first even when Armor suppresses the crit.
            critical = rng.randrange(16) == 0 and target.ability not in CRITICAL_PREVENTION
            roll = 100 - rng.randrange(16)

            # Both stress modes fix damage rolls. False disables critical hits,
            # while None uses the sampled critical hits and rolls from a regular trial.
            if enemy_crits is not None:
                roll = 85 if side == "player" else 100
                critical = (
                    side == "opponent" and enemy_crits and target.ability not in CRITICAL_PREVENTION
                )

            amount = damage(mon, target, move, roll, critical)
            state = put(state, other, target_slot, replace(target, hp=max(0, target.hp - amount)))
            events.append(
                {
                    "event": "damage",
                    "pokemon": mon.id,
                    "target": target.id,
                    "move": move.id,
                    "damage": min(target.hp, amount),
                    "critical": critical,
                    "roll": roll,
                    "hp_after": max(0, target.hp - amount),
                }
            )

            if amount >= target.hp:
                events.append({"event": "faint", "pokemon": target.id})

            if move.effect == "struggle":
                recoil = max(1, mon.stats.hp // 4)
                state = put(state, side, slot, replace(mon, hp=max(0, mon.hp - recoil)))
                events.append(
                    {
                        "event": "recoil",
                        "hp_after": max(0, mon.hp - recoil),
                        "pokemon": mon.id,
                        "damage": min(recoil, mon.hp),
                    }
                )

    return replace(state, turn=state.turn + 1), events


def prepare_turn(state: Battle, trainer: Trainer) -> tuple[Battle, list[dict[str, object]]]:
    """Resolve forced replacements before choosing either action."""
    trace: list[dict[str, object]] = []
    state, replacement = replace_fainted_opponent(state)
    if replacement is not None:
        trace.append(replacement)

    if state.player[state.active_player].hp == 0:
        # Forced replacement has no attack cost and resets stages.
        rankings = rank_player(state, trainer)
        action = Action.model_validate(rankings[0]["action"])
        state = put(
            state,
            "player",
            state.active_player,
            replace(state.player[state.active_player], stages=Stages()),
        )
        state = put(
            state, "player", action.slot, replace(state.player[action.slot], stages=Stages())
        )
        state = replace(state, active_player=action.slot)
        trace.append(
            {
                "event": "replacement",
                "side": "player",
                "pokemon": state.player[action.slot].id,
                "turn": state.turn,
            }
        )

    return state, trace


@lru_cache(maxsize=2048)
def automatic_action(state: Battle, trainer: Trainer) -> Action:
    """Cache the top-ranked action for states shared by multiple trials."""
    return Action.model_validate(rank_player(state, trainer)[0]["action"])


def run_battle(
    player: tuple[Pokemon, ...],
    trainer: Trainer,
    seed: int,
    max_turns: int = 200,
    opening: Action | None = None,
    *,
    detailed: bool = False,
) -> tuple[Battle, list[dict[str, object]], str]:
    """Play a validated matchup to completion or the turn limit.

    Return the final state, event history and outcome. A timeout leaves the result
    undecided so the caller can reject the incomplete sample.
    """
    rng = random.Random(seed)
    state = Battle(player=player, opponent=trainer.team)
    trace: list[dict[str, object]] = []

    for _ in range(max_turns):
        if not any(p.hp for p in state.player) or not any(p.hp for p in state.opponent):
            break

        state, replacements = prepare_turn(state, trainer)
        trace.extend(replacements)

        # An opening fixes only turn one. Later decisions use the resulting battle state.
        action = opening if state.turn == 0 and opening else automatic_action(state, trainer)
        # Replay annotations must leave the RNG untouched so a trial can be
        # reconstructed from its seed with exactly the same moves and damage.
        if detailed:
            trace.append(ai_event(state, trainer))
        enemy = select_opponent(state, trainer, rng)
        state, events = step(state, action, enemy, rng, detailed=detailed)
        trace.extend({"turn": state.turn, **event} for event in events)

    player_alive, enemy_alive = any(p.hp for p in state.player), any(p.hp for p in state.opponent)
    outcome = (
        "win" if player_alive and not enemy_alive else "wipe" if not player_alive else "timeout"
    )
    return state, trace, outcome
