"""Search for a survivable line under fixed damage rolls."""

from collections.abc import Iterator
from itertools import product

from platinum.actions import action_move, legal_actions
from platinum.catalog import MOVES, SPECIES_NAMES
from platinum.domain import Action, Battle, Pokemon, Trainer, reject
from platinum.engine import action_order, ai_event, prepare_turn, step
from platinum.policy import opponent_distribution

type Trace = list[dict[str, object]]


class TurnDraws:
    """Feed speed order and accuracy draws to the shared turn resolver."""

    def __init__(self, tie: int, rolls: tuple[int, ...] = ()):
        """Set the tie winner and ordered accuracy draws for one possible turn."""
        self.rolls = iter(rolls)
        self.tie = tie

    def randrange(self, stop: int, /) -> int:
        """Supply a scripted draw using the same interface as a random trial."""
        if stop == 100:
            return next(self.rolls, 0)
        return self.tie if stop == 2 else 0


def quality(state: Battle) -> tuple[int, int, int]:
    """Prefer survivors first, then less enemy HP and more remaining player HP."""
    return (
        sum(p.hp > 0 for p in state.player),
        -sum(p.hp for p in state.opponent),
        sum(p.hp for p in state.player),
    )


def ties(state: Battle, action: Action, enemy: Action) -> tuple[int, ...]:
    """Enumerate both turn orders only when priority and Speed are tied."""
    left = action_order(state.player[state.active_player], action)
    right = action_order(state.opponent[state.active_opponent], enemy)
    return (0, 1) if left == right else (0,)


def accuracy(mon: Pokemon, action: Action) -> tuple[int, ...]:
    """Choose representative accuracy draws for every possible hit or miss."""
    if action.kind == "switch":
        return ()

    value = MOVES[action_move(mon, action)].accuracy
    # Accuracy is a threshold test. For an inaccurate move, the endpoints
    # cover both outcomes without enumerating all 100 possible draws.
    return (0, 99) if 0 < value < 100 else (0,) if value else ()


def all_draws(state: Battle, action: Action, enemy: Action) -> Iterator[TurnDraws]:
    """Generate turn inputs for each possible ordering and accuracy outcome."""
    player, rival = state.player[state.active_player], state.opponent[state.active_opponent]
    keys = action_order(player, action), action_order(rival, enemy)
    rolls = accuracy(player, action), accuracy(rival, enemy)

    for tie in ties(state, action, enemy):
        first = tie if keys[0] == keys[1] else int(keys[0] < keys[1])
        # The resolver consumes accuracy draws in action order. Switches and
        # moves that bypass the accuracy check consume no draw.
        for values in product(*(r for r in (rolls[first], rolls[1 - first]) if r)):
            yield TurnDraws(tie, values)


type Line = tuple[Action, ...]


def guaranteed_line(
    team: tuple[Pokemon, ...],
    trainer: Trainer,
    limit: int,
    crits: bool,
    opening: Action | None = None,
) -> Line | None:
    """Find a fixed sequence that wins deathlessly against every modeled reply.

    Each search node holds every unfinished battle after the same commands.
    Early wins need no more commands. Dropping a node can hide a safe line but
    cannot create a false proof. Both hit and miss are checked when accuracy permits.
    """
    frontier: list[tuple[tuple[Battle, ...], Line]] = [
        ((Battle(player=team, opponent=trainer.team),), ())
    ]
    budget = 1400

    for turn in range(min(40, limit)):
        candidates: dict[frozenset[Battle], tuple[tuple[Battle, ...], Line]] = {}
        for states, path in frontier:
            prepared = []
            for state in states:
                ready, _ = prepare_turn(state, trainer)
                prepared.append(
                    (ready, legal_actions(ready), opponent_distribution(ready, trainer))
                )

            # A fixed plan must work even when earlier turns had different outcomes.
            # Start with one state's legal actions and check each against every other state.
            actions = (opening,) if not turn and opening else prepared[0][1]
            for action in actions:
                following: dict[Battle, None] = {}
                safe = True
                for ready, legal, enemies in prepared:
                    if action not in legal:
                        safe = False
                        break

                    for enemy, _ in enemies:
                        for draws in all_draws(ready, action, enemy):
                            budget -= 1
                            if budget < 0:
                                return None

                            after, _ = step(ready, action, enemy, draws, enemy_crits=crits)
                            if any(not p.hp for p in after.player):
                                safe = False
                                break
                            if any(p.hp for p in after.opponent):
                                following[after] = None
                        if not safe or len(following) > 24:
                            safe = False
                            break
                    if not safe:
                        break

                if not safe:
                    continue
                # Every surviving branch has already won if there are no states left to play.
                if not following:
                    return (*path, action)

                # Different commands can leave exactly the same set of possible battles.
                # Any safe continuation from here works for either path.
                candidates.setdefault(frozenset(following), (tuple(following), (*path, action)))

        if not candidates:
            return None

        # Rank a plan by its weakest remaining state so an easy branch cannot mask a risky one.
        ranked = sorted(
            candidates,
            key=lambda group: (min(quality(s) for s in group), -len(group)),
            reverse=True,
        )
        frontier = [candidates[group] for group in ranked[:5]]

    return None


def best_opening(
    team: tuple[Pokemon, ...],
    trainer: Trainer,
    limit: int,
    crits: bool,
    line: Line | None = None,
    opening: Action | None = None,
) -> tuple[Battle, Trace, str, str]:
    """Find a winning replay under the chosen damage and critical hit settings.

    With a proven plan, follow its commands and show one demanding branch.
    Otherwise, keep a bounded set of promising states and prefer wins with more
    survivors. A single successful path can depend on a favorable trainer choice.
    """
    start = Battle(player=team, opponent=trainer.team)
    frontier: dict[Battle, Trace] = {start: []}
    seen = set()
    best: tuple[Battle, Trace] | None = None
    best_probability = 0.0
    likelihood = {start: 1.0}

    for _ in range(min(limit, 60)):
        candidates: dict[Battle, Trace] = {}
        for state, path in frontier.items():
            ready, replacements = prepare_turn(state, trainer)
            enemies = opponent_distribution(ready, trainer)
            actions = legal_actions(ready)
            if line:
                actions = (line[state.turn],)
            elif opening and state.turn == 0:
                actions = (opening,)
            options = ai_event(ready, trainer, enemies)

            for action in actions:
                for enemy, chance in enemies:
                    for draws in all_draws(ready, action, enemy):
                        after, events = step(
                            ready, action, enemy, draws, detailed=True, enemy_crits=crits
                        )
                        if not any(p.hp for p in after.player):
                            continue

                        key = (
                            after.player,
                            after.opponent,
                            after.active_player,
                            after.active_opponent,
                        )

                        # Compare the probability of each exact line, not the overall win rate.
                        probability = likelihood[state] * chance
                        for event in events:
                            if event["event"] == "speed_tie":
                                probability *= 0.5
                            if (
                                event["event"] == "action"
                                and not event["skipped"]
                                and event["accuracy"]
                            ):
                                hit = float(str(event["accuracy"])) / 100
                                missed = any(
                                    e["event"] == "miss" and e["pokemon"] == event["pokemon"]
                                    for e in events
                                )
                                probability *= 1 - hit if missed else hit

                        if after in likelihood and probability <= likelihood[after]:
                            continue
                        likelihood[after] = probability
                        if (
                            not line
                            and key in seen
                            and after not in candidates
                            and any(p.hp for p in after.opponent)
                        ):
                            continue
                        seen.add(key)

                        trace = [
                            *path,
                            *replacements,
                            options,
                            *(dict(e, turn=after.turn) for e in events),
                        ]

                        # For a proven plan, show a long, low-HP finish. Otherwise rank wins
                        # by survivors first and path likelihood second.
                        if not any(p.hp for p in after.opponent):
                            if (
                                best is None
                                or (
                                    line
                                    and (after.turn, -quality(after)[2])
                                    > (best[0].turn, -quality(best[0])[2])
                                )
                                or (
                                    not line
                                    and (quality(after)[0], probability, quality(after)[2])
                                    > (quality(best[0])[0], best_probability, quality(best[0])[2])
                                )
                            ):
                                best = after, trace
                                best_probability = probability
                        elif line or best is None or quality(after)[0] >= quality(best[0])[0]:
                            candidates[after] = trace

        # Extending a path cannot increase its probability. Once a deathless
        # win matches or beats the remaining paths on likelihood, we can stop.
        if not candidates or (
            not line
            and best
            and quality(best[0])[0] == len(team)
            and max(likelihood[s] for s in candidates) <= best_probability
        ):
            break

        frontier = {
            s: candidates[s]
            for s in sorted(
                candidates,
                key=lambda s: (quality(s)[:2], likelihood[s], quality(s)[2]),
                reverse=True,
            )[: 24 if line else 14]
        }

    if best is None:
        raise reject(
            "NO_LINE_FOUND",
            "No win found in this limited search. Try another lead. A win may still exist.",
        )

    final, events = best
    first = next(e for e in events if e.get("side") == "player" and e["event"] == "action")
    label = str(first["move"])
    if first["move"] is None:
        switched = next(e["pokemon"] for e in events if e["event"] == "switch")
        mon = next(p for p in team if p.id == switched)
        label = "Switch to " + SPECIES_NAMES.get(mon.species_id, mon.id)
    return final, events, "win", label
