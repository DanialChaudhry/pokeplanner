"""Single fail-closed preflight used by library, HTTP and CLI."""

from platinum import ENGINE_VERSION, RULESET
from platinum.catalog import MOVES
from platinum.domain import AnalysisError, Pokemon, Problem, Trainer
from platinum.mechanics import CHART_ORDER, SUPPORTED_MOVE_EFFECTS
from platinum.replacements import matchup_problems
from platinum.trainer_ai import ai_problems
from platinum.trainer_evidence import primary_problems

# Admit only abilities with modeled effects or no effect under the supported conditions.
ABILITIES = {
    "keen-eye",
    "run-away",
    "pickup",
    "overgrow",
    "blaze",
    "torrent",
    "hyper-cutter",
    "clear-body",
    "white-smoke",
    "soundproof",
    "shed-skin",
    "swift-swim",
    "battle-armor",
    "shell-armor",
    "sniper",
    "sand-veil",
    "rock-head",
    "inner-focus",
    "sturdy",
    "guts",
    "damp",
    "natural-cure",
}


def pokemon_problems(p: Pokemon, path: str) -> list[Problem]:
    """Collect unsupported mechanics for one member, with paths to the affected fields."""
    problems: list[Problem] = []

    def add(code: str, field: str, message: str) -> None:
        """Attach a field-specific problem to the current member's list."""
        problems.append(Problem(code=code, path=f"{path}.{field}", message=message))

    if not p.eligible:
        add("INELIGIBLE", "location", "Dead, fainted or unreviewed Pokemon cannot battle")
    if p.form != 0:
        add("UNSUPPORTED_FORM", "form", "Only explicitly reviewed base forms are supported")
    if p.ability not in ABILITIES:
        add("UNSUPPORTED_ABILITY", "ability", f"Unverified ability: {p.ability}")
    if p.held_item is not None:
        add("UNSUPPORTED_ITEM", "held_item", "Held-item effects are not implemented")
    if p.status != "healthy":
        add("UNSUPPORTED_STATUS", "status", f"Unverified status: {p.status}")

    for i, slot in enumerate(p.moves):
        move = MOVES.get(slot.move)
        if move is None or slot.move == "struggle":
            add("UNSUPPORTED_MOVE", f"moves.{i}", f"Unsupported learned move: {slot.move}")
        elif move.effect not in SUPPORTED_MOVE_EFFECTS:
            add("UNSUPPORTED_MOVE_EFFECT", f"moves.{i}", f"Unverified effect: {move.effect}")
        elif move.type not in CHART_ORDER or move.power == 1:
            add("UNSUPPORTED_MOVE", f"moves.{i}", "Unverified damage/type branch")
        elif slot.pp > move.pp * 8 // 5:
            add("INVALID_PP", f"moves.{i}.pp", "PP exceeds maximum with three PP Ups")

    return problems


def trainer_problems(t: Trainer) -> list[Problem]:
    """Check the opposing party, battle format, source evidence and AI rules."""
    problems = [
        p for i, mon in enumerate(t.team) for p in pokemon_problems(mon, f"trainer.team.{i}")
    ]
    problems.extend(primary_problems(t))
    problems.extend(ai_problems(t))

    if t.items or t.battle_type != "Singles":
        problems.append(
            Problem(
                code="UNSUPPORTED_TRAINER",
                path="trainer",
                message="Only single battles without trainer items are supported",
            )
        )
    return problems


def preflight(player: tuple[Pokemon, ...], trainer: Trainer) -> None:
    """Reject a battle before simulation if any member or matchup is unsupported."""
    # Check the entire bench up front. A switch or a knockout can bring any
    # of these members into play midway through a trial.
    problems = trainer_problems(trainer)
    problems.extend(matchup_problems(player, trainer))
    ids = [p.id for p in player + trainer.team]
    if not 1 <= len(player) <= 6 or len(ids) != len(set(ids)):
        problems.append(
            Problem(
                code="INVALID_TEAM",
                path="player",
                message="Use one to six Pokemon with globally unique battle IDs",
            )
        )

    for i, p in enumerate(player):
        problems.extend(pokemon_problems(p, f"player.{i}"))
    if problems:
        raise AnalysisError(problems)


def registry() -> dict[str, object]:
    """Describe the mechanics and analysis limits exposed to clients."""
    return {
        "ruleset": RULESET,
        "engine": ENGINE_VERSION,
        "moves": sorted(
            m.id
            for m in MOVES.values()
            if m.effect in SUPPORTED_MOVE_EFFECTS and m.type in CHART_ORDER and m.power != 1
        ),
        "abilities": sorted(ABILITIES),
        "ai": {
            "Basic": "PARTIAL: only listed move effects and abilities",
            "Evaluate Attack": "PARTIAL: only listed move effects and abilities",
            "Prioritize Extremes": "PARTIAL: only listed move effects and abilities",
            "Expert": "PARTIAL: ordinary attacks, Splash and Defense-lowering moves only",
            "Risky": "PARTIAL: verified fallthrough only for current admitted effects",
            "other_modules": "UNSUPPORTED",
        },
        "trainer_scope": (
            "One to six opponents, no items, Singles; multiple opponents require a "
            "player-specific proof that voluntary switching cannot occur; set battle style"
        ),
        "save_formats": [
            "PARTIAL: raw 512KiB Platinum layout, coherent blocks; synthetic verification only"
        ],
        "accuracy_claim": "Source-derived narrow subset; not cartridge-perfect",
        "warnings": [
            "No verified whole-dataset coverage; observed stats/types are user-reviewed inputs"
        ],
    }
