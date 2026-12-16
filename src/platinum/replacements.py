"""Post-KO replacement selection, derived from ``BattleAI_PostKOSwitchIn``.

Singles without items, variable types or volatile effects are admitted. Voluntary
switching is ruled out for every possible player active by a matchup proof.
See docs/opponent-teams.md for the source branches and scope.
"""

from math import prod

from platinum.catalog import MOVES, multiplier
from platinum.domain import Battle, Pokemon, Problem, Stages, Trainer, reject, replace
from platinum.mechanics import apply_type_damage, raw_damage


def matchup_problems(player: tuple[Pokemon, ...], trainer: Trainer) -> list[Problem]:
    """Flag teams for which the opponent might switch before a knockout."""
    # Practice opponents have an explicit stay-in rule until fainting. Match
    # the entire server-owned fixture so imported teams cannot opt out by ID.
    if trainer.provenance == "synthetic-platinum-practice":
        from platinum.demos import SCENARIOS

        if any(trainer == scenario.trainer(i) for i, scenario in enumerate(SCENARIOS)):
            return []
    if len(trainer.team) < 2:
        return []

    for target in player:
        for mon in trainer.team:
            moves = [MOVES[s.move] for s in mon.moves if s.move in MOVES]
            factors = [prod(multiplier(m.type, t) / 2 for t in target.types) for m in moves]
            # Include depleted slots and status moves, as the source's party
            # effectiveness checks do. This deliberately rejects some safe cases.
            if any(f > 1 for f in factors) or (
                sum(bool(m.power) for m in moves) >= 2
                and not any(m.power and f > 0 for m, f in zip(moves, factors, strict=True))
            ):
                return [
                    Problem(
                        code="UNSUPPORTED_SWITCH_MATCHUP",
                        path=f"player.{target.id}",
                        message=(
                            "Cannot rule out voluntary trainer switching for this team; "
                            "multi-opponent support requires no super-effective enemy moves "
                            "and excludes multiple entirely immune enemy attacks"
                        ),
                    )
                ]
    return []


def _type_score(mon: Pokemon, defender: Pokemon) -> int:
    """Score a reserve's offensive typing using the game's byte-sized arithmetic."""
    # TypeMatchupMultiplier starts at 40, applies both DISTINCT defender types,
    # then PostKOSwitchIn stores/adds into u8. Mono attackers duplicate a type.
    scores = []
    for attack in (mon.types[0], mon.types[-1]):
        value = 40
        for defense in defender.types:
            value = value * multiplier(attack, defense) // 2
        scores.append(value)
    return ((scores[0] & 0xFF) + scores[1]) & 0xFF


def select_post_ko(state: Battle) -> tuple[int | None, dict[str, object]]:
    """Select one replacement and expose the source's scoring evidence.

    Faint cleanup resets stages before the caller opens the party list. All
    allowed moves have fixed type and power != 1; unrepresented trailing empty
    slots merely retain the last score and cannot change a strict comparison.
    """
    fainted = replace(state.opponent[state.active_opponent], stages=Stages())
    defender = state.player[state.active_player]
    candidates = [
        i for i, mon in enumerate(state.opponent) if i != state.active_opponent and mon.eligible
    ]
    if not candidates:
        return None, {"reason": "no_living_reserve"}
    if fainted.hp:
        raise reject("INVALID_REPLACEMENT", "Post-KO selection requires a fainted battler")

    # Stage 1 examines descending u8 scores (strict > 0), rejecting the picked
    # mon if no learned move is super-effective. PP and move power are ignored.
    scored: list[dict[str, object]] = []
    eligible: list[tuple[int, int]] = []
    for i in candidates:
        mon = state.opponent[i]
        score = _type_score(mon, defender)
        for slot in mon.moves:
            if slot.move not in MOVES or MOVES[slot.move].power == 1:
                raise reject("UNSUPPORTED_REPLACEMENT_AI", "Unverified replacement move")
        has_super = any(
            prod(multiplier(MOVES[s.move].type, t) / 2 for t in defender.types) > 1
            for s in mon.moves
        )
        scored.append({"slot": i, "type_score": score, "super_effective_move": has_super})
        if has_super and score:
            eligible.append((i, score))

    if eligible:
        chosen_slot, _ = max(eligible, key=lambda row: row[1])
        return chosen_slot, {"reason": "post_ko_type_matchup", "type_scores": scored}

    # Stage 2 scores reserve moves using the fainted battler (including its
    # zero-HP pinch ability). Both assignments truncate to u8 independently.
    max_score = 0
    picked = None
    move_scores: list[dict[str, object]] = []
    for i in candidates:
        for slot in state.opponent[i].moves:
            move = MOVES[slot.move]
            raw = raw_damage(fainted, defender, move)
            byte = raw & 0xFF
            score = apply_type_damage(fainted, defender, move, byte) & 0xFF
            move_scores.append(
                {"slot": i, "move": move.id, "raw": raw, "raw_byte": byte, "score": score}
            )
            if max_score < score:
                max_score, picked = score, i

    return picked if picked is not None else candidates[0], {
        "reason": "post_ko_damage" if picked is not None else "post_ko_party_order_fallback",
        "type_scores": scored,
        "move_scores": move_scores,
    }


def replace_fainted_opponent(state: Battle) -> tuple[Battle, dict[str, object] | None]:
    """Bring in the next eligible opponent and record the replacement for replay."""
    if state.opponent[state.active_opponent].hp:
        return state, None
    candidates = [i for i, mon in enumerate(state.opponent) if mon.eligible]
    if not candidates:
        return state, None
    chosen: int | None
    evidence: dict[str, object]
    if len(candidates) == 1:
        chosen, evidence = candidates[0], {"reason": "sole_living_reserve"}
    else:
        chosen, evidence = select_post_ko(state)
        assert chosen is not None

    # Clear temporary stat changes on both slots without restoring HP or PP.
    team = list(state.opponent)
    team[state.active_opponent] = replace(team[state.active_opponent], stages=Stages())
    team[chosen] = replace(team[chosen], stages=Stages())
    state = replace(state, opponent=tuple(team), active_opponent=chosen)
    return state, {
        "event": "replacement",
        "side": "opponent",
        "pokemon": team[chosen].id,
        **evidence,
        "turn": state.turn,
    }
