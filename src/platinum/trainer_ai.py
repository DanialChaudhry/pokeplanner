"""Source-derived AI scoring with sampled traces and exact marginal action weights.

Restricted to effects admitted by support preflight. Reference: pinned Platinum
trainer_ai.c and script.s, documented in docs/ai-coverage.md.
"""

import itertools
import random
from collections import defaultdict
from dataclasses import dataclass
from math import prod
from typing import Protocol

from platinum import ENGINE_VERSION, RULESET
from platinum.actions import action_move, legal_actions
from platinum.catalog import MOVES, multiplier
from platinum.domain import Action, AnalysisError, Battle, Problem, Trainer
from platinum.mechanics import SUPPORTED_MOVE_EFFECTS, blocked_drop, damage

TRAINER_POLICY_VERSION = "platinum-scoped-expert-risky-v4"
FLAG_ALIASES = {"Damage Priority": "Prioritize Extremes"}
_ORDINARY_EFFECTS = SUPPORTED_MOVE_EFFECTS
SUPPORTED_AI_EFFECTS = {
    "Basic": _ORDINARY_EFFECTS,
    "Evaluate Attack": _ORDINARY_EFFECTS,
    "Prioritize Extremes": _ORDINARY_EFFECTS,
    # These effects either take the verified DefenseDown branch or fall through
    # Expert_Main without adjustments. Other stat effects require move history.
    "Expert": {"damage", "lower-defense", "nothing"},
    # None of the currently admitted effects occurs in Risky_RiskyEffects. The
    # source falls through without consuming randomness or adjusting the score.
    "Risky": _ORDINARY_EFFECTS,
}
SUPPORTED_FLAGS = set(SUPPORTED_AI_EFFECTS)


class RandomSource(Protocol):
    def randrange(self, stop: int, /) -> int:
        """Draw a bounded integer for a score adjustment or move selection."""
        ...


@dataclass(frozen=True)
class Rule:
    label: str
    delta: int
    # A missing threshold is deterministic; otherwise add delta for draw >= threshold.
    threshold: int | None = None

    @property
    def probability(self) -> float:
        """Convert a byte threshold to the fraction of draws that trigger the rule."""
        return 1 if self.threshold is None else (256 - self.threshold) / 256


@dataclass(frozen=True)
class MoveScore:
    action: Action
    move: str
    rules: tuple[Rule, ...]


def canonical_flags(flags: tuple[str, ...]) -> tuple[str, ...]:
    """Resolve AI flag aliases while preserving the first occurrence of each module."""
    return tuple(dict.fromkeys(FLAG_ALIASES.get(flag, flag) for flag in flags))


def ai_problems(trainer: Trainer) -> list[Problem]:
    """Reject unimplemented module/effect pairs, including depleted learned slots."""
    problems = []
    for flag in canonical_flags(trainer.ai_flags):
        effects = SUPPORTED_AI_EFFECTS.get(flag)
        if effects is None:
            problems.append(
                Problem(
                    code="UNSUPPORTED_AI",
                    path="trainer.ai_flags",
                    message=f"AI module not implemented: {flag}",
                )
            )
            continue

        for i, mon in enumerate(trainer.team):
            for j, slot in enumerate(mon.moves):
                move = MOVES.get(slot.move)
                if move is not None and (
                    move.effect not in effects
                    or (
                        flag == "Expert"
                        and (
                            move.id in {"brick-break", "thief"}
                            or (move.power and not move.accuracy)
                        )
                    )
                ):
                    problems.append(
                        Problem(
                            code="UNSUPPORTED_AI_EFFECT",
                            path=f"trainer.team.{i}.moves.{j}",
                            message=f"{flag} rules are unverified for {slot.move} ({move.effect})",
                        )
                    )
    return problems


def score_rules(state: Battle, trainer: Trainer) -> tuple[MoveScore, ...]:
    """Translate active AI modules into scoring adjustments for each usable move."""
    problems = ai_problems(trainer)
    if problems:
        raise AnalysisError(problems)

    attacker = state.opponent[state.active_opponent]
    defender = state.player[state.active_player]
    flags = canonical_flags(trainer.ai_flags)

    # The source compares against all learned slots, including depleted PP slots.
    all_damage = [damage(attacker, defender, MOVES[slot.move]) for slot in attacker.moves]
    maximum = max(all_damage, default=0)

    result = []
    for action in legal_actions(state, "opponent"):
        if action.kind == "switch":
            continue
        move = MOVES[action_move(attacker, action)]
        rules: list[Rule] = []
        if action.kind == "struggle":
            result.append(MoveScore(action, move.id, ()))
            continue

        # Enabled modules stack their adjustments on the same base score of 100.
        if "Basic" in flags:
            if move.power and any(multiplier(move.type, t) == 0 for t in defender.types):
                rules.append(Rule("Basic_CheckForImmunity", -10))
            elif move.effect.startswith("lower-"):
                stat = move.effect.removeprefix("lower-")
                if getattr(defender.stages, stat) == -6 or blocked_drop(
                    defender, move.effect, move.id
                ):
                    rules.append(Rule("Basic_CheckLowStatStage/ability", -10))
            elif move.effect.startswith("raise-"):
                stat = move.effect.removeprefix("raise-")
                if getattr(attacker.stages, stat) == 6:
                    rules.append(Rule("Basic_CheckHighStatStage", -10))

        if "Evaluate Attack" in flags:
            current_damage = all_damage[action.slot]
            if move.power and current_damage >= defender.hp:
                # Source tests BATTLE_EFFECT_PRIORITY_1, not arbitrary positive priority.
                if move.priority == 1:
                    rules.append(Rule("EvalAttack_ScorePlus2", 2))
                rules.append(Rule("EvalAttack_ScorePlus4", 4))
            elif move.power and current_damage < maximum:
                # ScoreMinus1 ends this module; a weaker quad-effective attack
                # must not proceed to the later random +2 check.
                rules.append(Rule("EvalAttack_NotHighestDamage", -1))
            else:
                effectiveness = prod(multiplier(move.type, t) / 2 for t in defender.types)
                if effectiveness == 4:
                    rules.append(Rule("EvalAttack_TryScorePlus2", 2, 80))

        if "Expert" in flags and move.effect == "lower-defense":
            # Use integer HP percentages as AICmd_IfHPPercent* does, including
            # the source's asymmetric <70 attacker and <=70 defender boundaries.
            if attacker.hp * 100 // attacker.stats.hp < 70 or defender.stages.defense <= -3:
                rules.append(Rule("Expert_StatusDefenseDown_TryScoreMinus2", -2, 50))
            if defender.hp * 100 // defender.stats.hp <= 70:
                rules.append(Rule("Expert_StatusDefenseDown_CheckTargetHP", -2))

        if "Prioritize Extremes" in flags and move.power == 0:
            # AI_NO_COMPARISON_MADE: supported status effects; excluded damage
            # effects must remain unsupported until their exact rules are implemented.
            rules.append(Rule("PrioritizeExtremes_Main", 2, 100))

        result.append(MoveScore(action, move.id, tuple(rules)))

    return tuple(result)


def trainer_scores(
    state: Battle, trainer: Trainer, rng: RandomSource | None = None
) -> list[dict[str, object]]:
    """Sample each enabled random adjustment and retain draws in the rule trace."""
    source = rng if rng is not None else random.Random(0)
    rows: list[dict[str, object]] = []

    for move in score_rules(state, trainer):
        score = 100
        trace: list[dict[str, object]] = []

        for rule in move.rules:
            draw = source.randrange(256) if rule.threshold is not None else None
            delta = rule.delta if draw is None or draw >= (rule.threshold or 0) else 0
            score += delta
            trace.append(
                {
                    "rule": rule.label,
                    "delta": delta,
                    "draw": draw,
                    "threshold": rule.threshold,
                    "probability": rule.probability,
                }
            )

        rows.append(
            {
                "action": move.action.model_dump(),
                "move": move.move,
                "initial_score": 100,
                "rules": trace,
                "score": score,
            }
        )

    return rows


def score_options(move: MoveScore) -> list[tuple[int, float]]:
    """Return each possible score for one move and its probability."""
    # Different combinations of bonuses and penalties can reach the same score.
    # Accumulate their probabilities before comparing this move with the others.
    options: dict[int, float] = {100: 1}
    for rule in move.rules:
        updated: defaultdict[int, float] = defaultdict(float)
        for score, probability in options.items():
            updated[score + rule.delta] += probability * rule.probability
            if rule.probability < 1:
                updated[score] += probability * (1 - rule.probability)
        options = dict(updated)

    return list(options.items())


def opponent_distribution(state: Battle, trainer: Trainer) -> list[tuple[Action, float]]:
    """Compute move probabilities across every scoring branch and tie break."""
    moves = score_rules(state, trainer)
    probabilities = [0.0] * len(moves)

    # Each combination of scores can have different winners. Split its probability
    # among the tied leaders before adding up each move's overall chance.
    for branch in itertools.product(*(score_options(move) for move in moves)):
        weight = prod(probability for _, probability in branch)
        best = max(score for score, _ in branch)
        ties = [i for i, (score, _) in enumerate(branch) if score == best]
        for i in ties:
            probabilities[i] += weight / len(ties)

    return [
        (move.action, probability)
        for move, probability in zip(moves, probabilities, strict=True)
        if probability > 0
    ]


def select_from_scores(rows: list[dict[str, object]], rng: RandomSource) -> Action:
    """Select uniformly among moves tied for the highest sampled score."""
    best = max(int(str(row["score"])) for row in rows)
    ties = [Action.model_validate(row["action"]) for row in rows if row["score"] == best]
    return ties[rng.randrange(len(ties))]


def trainer_decision(state: Battle, trainer: Trainer, seed: int = 0) -> dict[str, object]:
    """Explain one seeded choice alongside the probabilities across all score branches."""
    rng = random.Random(seed)
    rows = trainer_scores(state, trainer, rng)
    selected = select_from_scores(rows, rng)
    best = max(int(str(row["score"])) for row in rows)
    ties = [row["action"] for row in rows if row["score"] == best]
    active = state.opponent[state.active_opponent]

    return {
        "scores": rows,
        "selected_action": selected.model_dump(),
        "selection_seed": seed,
        "tie_set": [{"action": action, "probability": 1 / len(ties)} for action in ties],
        "action_distribution": [
            {"action": action.model_dump(), "probability": probability}
            for action, probability in opponent_distribution(state, trainer)
        ],
        "excluded": [
            {"slot": i, "reason": "NO_PP"} for i, m in enumerate(active.moves) if m.pp == 0
        ],
        "versions": {
            "engine": ENGINE_VERSION,
            "trainer_policy": TRAINER_POLICY_VERSION,
            "ruleset": RULESET,
        },
        "warnings": [
            "AI modules are supported only for preflighted effects",
            "Software-seeded selection; not a cartridge RNG replay",
        ],
    }
