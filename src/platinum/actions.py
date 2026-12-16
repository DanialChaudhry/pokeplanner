"""Legal actions shared by both policies and the battle runner."""

from platinum.domain import Action, Battle, Pokemon


def legal_actions(state: Battle, side: str = "player") -> tuple[Action, ...]:
    """List usable moves and switches, allowing only replacements after a faint."""
    team = state.player if side == "player" else state.opponent
    index = state.active_player if side == "player" else state.active_opponent
    active = team[index]
    switches = tuple(
        Action(kind="switch", slot=i) for i, p in enumerate(team) if i != index and p.eligible
    )
    if active.hp == 0:
        return switches
    moves = tuple(Action(kind="move", slot=i) for i, m in enumerate(active.moves) if m.pp)
    return (moves or (Action(kind="struggle"),)) + switches


def action_move(p: Pokemon, action: Action) -> str:
    """Resolve the selected move ID, including Struggle when all PP is gone."""
    return "struggle" if action.kind == "struggle" else p.moves[action.slot].move
