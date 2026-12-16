"""Full-health Platinum practice teams with deterministic, paired opening choices."""

from dataclasses import dataclass

from platinum.catalog import MOVES, SPECIES, SPECIES_BASE_STATS, SPECIES_NAMES
from platinum.domain import Action, MoveSlot, Pokemon, Trainer, reject
from platinum.simulation import Budget
from platinum.stats import calculate_stats

DEMO_BUDGET = Budget(trials=64, seed=42, max_seconds=55)
SPECIES_IDS = {name: key for key, name in SPECIES_NAMES.items()}


def member(name: str, level: int, ability: str, *moves: str) -> Pokemon:
    """Build a practice team member at full health with fresh move PP."""
    species = SPECIES_IDS[name]
    # Use the same IVs, EVs and neutral nature on both sides so the opening
    # comparison is easy to reproduce from the species and level.
    ivs = (15,) * 6
    evs = (0,) * 6
    stats = calculate_stats(SPECIES_BASE_STATS[species], level, ivs, evs, 0)
    return Pokemon(
        id=name.lower(),
        species_id=species,
        level=level,
        types=SPECIES[species],
        ability=ability,
        stats=stats,
        hp=stats.hp,
        status="healthy",
        nature=0,
        ivs=ivs,
        evs=evs,
        moves=tuple(MoveSlot(move=m, pp=MOVES[m].pp) for m in moves),
        provenance="synthetic-platinum-practice",
    )


type Opening = tuple[str, tuple[Pokemon, ...], Action | None]


@dataclass(frozen=True)
class Scenario:
    difficulty: str
    team: tuple[Pokemon, ...]
    opponents: tuple[Pokemon, ...]
    decision: str

    @property
    def title(self) -> str:
        """Label the scenario with both team sizes and its difficulty."""
        return f"{len(self.team)}v{len(self.opponents)} · {self.difficulty}"

    def trainer(self, index: int) -> Trainer:
        """Give the practice opponent a stable catalog ID and scoring rules."""
        return Trainer(
            id=f"practice-{index}",
            name=self.title,
            team=self.opponents,
            ai_flags=("Basic", "Evaluate Attack"),
            provenance="synthetic-platinum-practice",
        )

    def starting_with(self, lead: Pokemon) -> tuple[Pokemon, ...]:
        """Move the chosen lead to slot zero while keeping the bench in order."""
        return (lead, *(p for p in self.team if p != lead))

    def custom_opening(self, lead_id: str, slot: int) -> Opening:
        """Validate a player's lead and move slot against this scenario's roster."""
        lead = next((p for p in self.team if p.id == lead_id), None)
        if lead is None or not 0 <= slot < len(lead.moves):
            raise reject("INVALID_OPENING", "Select a lead and move from this practice team")

        move = lead.moves[slot].move
        move_name = "X-Scissor" if move == "x-scissor" else move.replace("-", " ").title()
        label = f"Your plan · {SPECIES_NAMES[lead.species_id]} · {move_name}"
        return label, self.starting_with(lead), Action(kind="move", slot=slot)

    def choices(self) -> list[Opening]:
        """Include every possible lead alongside the scripted opening comparisons."""
        leads: list[Opening] = [
            (f"Lead with {SPECIES_NAMES[p.species_id]}", self.starting_with(p), None)
            for p in self.team
        ]
        return leads + self.examples()

    def examples(self) -> list[Opening]:
        """Build the fixed first-turn move or switch choices for this scenario."""
        first, *bench = self.team
        if self.decision == "lead":
            return []
        if self.decision == "switch":
            return [
                (first.moves[0].move, self.team, Action(kind="move")),
                (
                    f"Switch to {SPECIES_NAMES[bench[0].species_id]}",
                    self.team,
                    Action(kind="switch", slot=1),
                ),
            ]
        return [
            (m.move, self.team, Action(kind="move", slot=i)) for i, m in enumerate(first.moves[:2])
        ]


SCENARIOS = (
    Scenario(
        "Easy",
        (member("Psyduck", 14, "damp", "water-gun", "scratch", "tail-whip", "swift"),),
        (member("Ponyta", 14, "run-away", "tackle", "tail-whip", "growl", "swift"),),
        "move",
    ),
    Scenario(
        "Close",
        (
            member("Buizel", 14, "swift-swim", "water-gun", "growl", "quick-attack", "brick-break"),
            member("Ponyta", 14, "run-away", "tackle", "tail-whip", "growl", "swift"),
        ),
        (
            member("Geodude", 14, "rock-head", "tackle", "rock-throw", "strength", "brick-break"),
            member("Aipom", 14, "pickup", "scratch", "tail-whip", "seed-bomb", "aerial-ace"),
        ),
        "move",
    ),
    Scenario(
        "Hard",
        (
            member("Ponyta", 29, "run-away", "strength", "tail-whip", "swift", "growl"),
            member(
                "Lucario", 29, "inner-focus", "brick-break", "quick-attack", "earthquake", "swift"
            ),
            member("Pachirisu", 29, "pickup", "swift", "quick-attack", "seed-bomb", "growl"),
        ),
        (
            member("Onix", 28, "rock-head", "slam", "harden", "rock-throw", "strength"),
            member("Roselia", 30, "natural-cure", "cut", "magical-leaf", "seed-bomb", "swift"),
            member("Monferno", 31, "blaze", "strength", "leer", "brick-break", "mach-punch"),
        ),
        "switch",
    ),
    Scenario(
        "Medium",
        (
            member("Monferno", 25, "blaze", "aerial-ace", "mach-punch", "leer", "brick-break"),
            member("Aipom", 25, "pickup", "swift", "strength", "seed-bomb", "aerial-ace"),
            member("Starly", 13, "keen-eye", "wing-attack", "quick-attack", "growl", "swift"),
            member("Grotle", 25, "overgrow", "seed-bomb", "withdraw", "strength", "cut"),
        ),
        (
            member("Roselia", 25, "natural-cure", "magical-leaf", "cut", "seed-bomb", "swift"),
            member("Heracross", 20, "guts", "horn-attack", "leer", "brick-break", "aerial-ace"),
            member("Pachirisu", 23, "run-away", "swift", "quick-attack", "seed-bomb", "growl"),
        ),
        "lead",
    ),
    Scenario(
        "Hard",
        (
            member("Floatzel", 35, "swift-swim", "surf", "aqua-jet", "swift", "brick-break"),
            member("Machoke", 32, "guts", "brick-break", "strength", "leer", "earthquake"),
        ),
        (
            member("Rapidash", 40, "run-away", "quick-attack", "tail-whip", "megahorn", "swift"),
            member("Shieldon", 29, "sturdy", "strength", "tackle", "earthquake", "iron-defense"),
            member("Psyduck", 31, "damp", "water-gun", "scratch", "surf", "swift"),
        ),
        "move",
    ),
    Scenario(
        "Medium",
        (
            member("Aipom", 29, "pickup", "brick-break", "swift", "strength", "aerial-ace"),
            member("Golbat", 29, "inner-focus", "wing-attack", "swift", "aerial-ace", "thief"),
            member("Prinplup", 29, "torrent", "surf", "peck", "brick-break", "growl"),
            member("Grotle", 29, "overgrow", "seed-bomb", "strength", "withdraw", "cut"),
            member("Psyduck", 29, "damp", "surf", "swift", "tail-whip", "aerial-ace"),
        ),
        (
            member("Graveler", 28, "rock-head", "earthquake", "tackle", "strength", "rock-throw"),
            member("Ponyta", 28, "run-away", "strength", "growl", "swift", "tail-whip"),
            member("Pachirisu", 27, "pickup", "swift", "quick-attack", "seed-bomb", "growl"),
            member("Onix", 26, "sturdy", "slam", "harden", "rock-throw", "earthquake"),
            member("Floatzel", 26, "swift-swim", "water-gun", "aqua-jet", "swift", "surf"),
        ),
        "switch",
    ),
    Scenario(
        "Hard",
        (
            member(
                "Lucario", 35, "inner-focus", "brick-break", "quick-attack", "earthquake", "swift"
            ),
            member(
                "Gabite", 36, "sand-veil", "dragon-claw", "strength", "earthquake", "aerial-ace"
            ),
            member("Golbat", 35, "inner-focus", "wing-attack", "swift", "aerial-ace", "thief"),
            member("Grotle", 30, "overgrow", "seed-bomb", "withdraw", "strength", "cut"),
            member("Floatzel", 35, "swift-swim", "aqua-jet", "surf", "brick-break", "swift"),
        ),
        (
            member("Shieldon", 29, "sturdy", "strength", "tackle", "earthquake", "iron-defense"),
            member("Rapidash", 40, "run-away", "strength", "quick-attack", "megahorn", "swift"),
            member("Heracross", 35, "guts", "strength", "horn-attack", "brick-break", "aerial-ace"),
            member(
                "Sneasel",
                36,
                "keen-eye",
                "faint-attack",
                "quick-attack",
                "brick-break",
                "x-scissor",
            ),
            member("Krabby", 27, "shell-armor", "surf", "strength", "leer", "x-scissor"),
        ),
        "lead",
    ),
    Scenario(
        "Medium",
        (
            member("Ambipom", 35, "pickup", "seed-bomb", "strength", "swift", "brick-break"),
            member("Monferno", 35, "blaze", "mach-punch", "aerial-ace", "brick-break", "swift"),
            member("Golbat", 35, "inner-focus", "wing-attack", "swift", "aerial-ace", "thief"),
            member("Pachirisu", 35, "pickup", "swift", "quick-attack", "seed-bomb", "growl"),
            member("Prinplup", 35, "torrent", "surf", "peck", "brick-break", "growl"),
            member(
                "Gabite", 35, "sand-veil", "dragon-claw", "strength", "earthquake", "aerial-ace"
            ),
        ),
        (
            member("Seaking", 33, "swift-swim", "horn-attack", "tail-whip", "surf", "swift"),
            member("Kingler", 31, "hyper-cutter", "x-scissor", "leer", "brick-break", "surf"),
            member("Onix", 32, "rock-head", "slam", "harden", "rock-throw", "earthquake"),
            member("Psyduck", 31, "damp", "swift", "scratch", "surf", "tail-whip"),
            member(
                "Sneasel",
                32,
                "keen-eye",
                "faint-attack",
                "quick-attack",
                "brick-break",
                "x-scissor",
            ),
            member("Floatzel", 30, "swift-swim", "aqua-jet", "surf", "swift", "brick-break"),
        ),
        "lead",
    ),
    Scenario(
        "Hard",
        (
            member("Empoleon", 47, "torrent", "surf", "aqua-jet", "peck", "earthquake"),
            member(
                "Infernape", 47, "blaze", "brick-break", "mach-punch", "aerial-ace", "earthquake"
            ),
            member("Machoke", 47, "guts", "brick-break", "strength", "leer", "earthquake"),
            member("Crobat", 47, "inner-focus", "wing-attack", "x-scissor", "swift", "thief"),
            member("Roserade", 47, "natural-cure", "magical-leaf", "seed-bomb", "swift", "cut"),
            member(
                "Garchomp",
                48,
                "sand-veil",
                "dragon-claw",
                "brick-break",
                "earthquake",
                "aerial-ace",
            ),
        ),
        (
            member("Rapidash", 47, "run-away", "megahorn", "quick-attack", "strength", "tail-whip"),
            member("Torterra", 46, "overgrow", "seed-bomb", "strength", "earthquake", "withdraw"),
            member(
                "Lucario", 46, "inner-focus", "brick-break", "quick-attack", "earthquake", "swift"
            ),
            member("Heracross", 55, "guts", "megahorn", "strength", "leer", "brick-break"),
            member("Pachirisu", 46, "pickup", "swift", "quick-attack", "seed-bomb", "growl"),
            member(
                "Sneasel",
                46,
                "keen-eye",
                "faint-attack",
                "quick-attack",
                "brick-break",
                "x-scissor",
            ),
        ),
        "lead",
    ),
)


def scenarios() -> list[dict[str, object]]:
    """Describe each practice matchup with its teams and selectable openings."""
    return [
        {
            "id": i,
            "size": len(s.team),
            "foes": len(s.opponents),
            "difficulty": s.difficulty,
            "title": s.title,
            "decision": s.decision,
            "leads": [SPECIES_NAMES[team[0].species_id] for team in (s.team, s.opponents)],
            "player": s.team,
            "opponent": s.opponents,
            "choices": [label for label, _, _ in s.choices()],
        }
        for i, s in enumerate(SCENARIOS)
    ]
