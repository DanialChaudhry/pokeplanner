"""Canonical suggestions and explicit review of untrusted extracted save records."""

from copy import deepcopy
from typing import Annotated, Any, Literal, Self

from pydantic import Field, ValidationError, model_validator

from platinum.catalog import (
    MOVES,
    SPECIES,
    SPECIES_BASE_STATS,
    SPECIES_GROWTH,
    SPECIES_NAMES,
    SPECIES_SOURCE_PATHS,
    SPECIES_SOURCE_REVISION,
)
from platinum.domain import Identifier, Model, Pokemon, Run, reject, replace
from platinum.stats import calculate_stats, level_for_experience
from platinum.support import pokemon_problems

# Numeric identities verified against pinned generated/moves.txt and abilities.txt.
MOVE_IDS = {
    1: "pound",
    10: "scratch",
    17: "wing-attack",
    22: "vine-whip",
    33: "tackle",
    39: "tail-whip",
    43: "leer",
    45: "growl",
    55: "water-gun",
    64: "peck",
    98: "quick-attack",
    106: "harden",
    110: "withdraw",
    150: "splash",
    168: "thief",
    334: "iron-defense",
    15: "cut",
    16: "gust",
    21: "slam",
    30: "horn-attack",
    56: "hydro-pump",
    57: "surf",
    65: "drill-peck",
    70: "strength",
    88: "rock-throw",
    89: "earthquake",
    129: "swift",
    183: "mach-punch",
    185: "faint-attack",
    224: "megahorn",
    280: "brick-break",
    332: "aerial-ace",
    337: "dragon-claw",
    345: "magical-leaf",
    402: "seed-bomb",
    404: "x-scissor",
    420: "ice-shard",
    453: "aqua-jet",
}
ABILITY_IDS = {
    4: "battle-armor",
    29: "clear-body",
    33: "swift-swim",
    43: "soundproof",
    50: "run-away",
    51: "keen-eye",
    52: "hyper-cutter",
    53: "pickup",
    61: "shed-skin",
    65: "overgrow",
    66: "blaze",
    67: "torrent",
    73: "white-smoke",
    75: "shell-armor",
    97: "sniper",
    8: "sand-veil",
    69: "rock-head",
    39: "inner-focus",
    5: "sturdy",
    62: "guts",
    6: "damp",
    30: "natural-cure",
}


class RecordDecision(Model):
    record_id: Identifier
    pokemon: Pokemon | None = None
    exclusion_reason: Annotated[str, Field(min_length=1, max_length=500)] | None = None
    use_derived_stats: bool = False

    @model_validator(mode="after")
    def disposition(self) -> Self:
        """Require either a reviewed member or a reason for excluding this record."""
        if (self.pokemon is None) == (self.exclusion_reason is None):
            raise ValueError("Include a completed Pokemon or give an exclusion reason, not both")
        if self.exclusion_reason is not None and not self.exclusion_reason.strip():
            raise ValueError("Exclusion reason cannot be blank")
        if self.exclusion_reason is not None and self.use_derived_stats:
            raise ValueError("Excluded records cannot accept derived stats")
        return self


class SaveReview(Model):
    run_id: Identifier
    acknowledge_experimental: Literal[True]
    decisions: Annotated[tuple[RecordDecision, ...], Field(min_length=1, max_length=546)]
    level_cap: Annotated[int, Field(ge=1, le=100)] = 100
    consumed_encounters: tuple[str, ...] = ()
    completed_trainers: tuple[str, ...] = ()
    derive_boxed_stats: bool = False


def metadata() -> dict[str, object]:
    """Expose verified species, move and ability data for manual review."""
    return {
        "scope": "Small verified catalog; absence means unsupported, not nonexistent",
        "species": [
            {"id": id_, "name": SPECIES_NAMES[id_], "types": types, "form": 0}
            for id_, types in SPECIES.items()
        ],
        "moves": [
            {"numeric_id": id_, "id": slug, "pp": MOVES[slug].pp} for id_, slug in MOVE_IDS.items()
        ],
        "abilities": [{"numeric_id": id_, "id": slug} for id_, slug in ABILITY_IDS.items()],
        "held_items": [],
        "locations": ["party", "box", "dead"],
        "warnings": ["Metadata coverage does not establish move acquisition legality"],
    }


def boxed_derivation(record: dict[str, Any]) -> tuple[dict[str, Any] | None, str | None]:
    """Return maximum-stat/level candidates without assigning health or placement.

    Only catalog base forms with complete valid source inputs qualify. The raw
    record remains unchanged, including unknown boxed health and level fields.
    """
    if not record["source_location"].startswith("box-") or record["level"] is not None:
        return None, None
    if record["egg"]:
        return None, "Boxed egg has no battle-stat suggestion; explicitly exclude it"

    base = SPECIES_BASE_STATS.get(record["species_id"])
    growth = SPECIES_GROWTH.get(record["species_id"]) if record["form"] == 0 else None
    if base is None or growth is None:
        return None, "Boxed species/form/growth metadata is unverified; level/stats need review"

    try:
        if record["nature"] != record["personality"] % 25:
            raise ValueError("Nature disagrees with source personality")
        level = level_for_experience(record["experience"], growth)
        if level is None:
            return None, "Unknown growth curve; boxed level/stats need review"
        stats = calculate_stats(
            base, level, tuple(record["ivs"]), tuple(record["evs"]), record["nature"]
        )
    except (TypeError, ValueError) as exc:
        return None, f"Invalid boxed derivation inputs: {exc}"

    return {
        "level": level,
        "stats": stats.model_dump(),
        "evidence": {
            "method": "Gen IV EXP growth + catalog base stats + source IV/EV/nature",
            "version": "boxed-gen4-stats-v1",
            "species_id": record["species_id"],
            "form": 0,
            "growth": growth,
            "revision": SPECIES_SOURCE_REVISION,
            "paths": [
                SPECIES_SOURCE_PATHS[record["species_id"]],
                "res/pokemon/.shared/exp_tables.csv",
                "src/pokemon.c",
            ],
            "inputs": {
                key: deepcopy(record[key]) for key in ("experience", "ivs", "evs", "nature")
            },
        },
    }, None


def prepare_draft(extracted: dict[str, Any], *, derive_boxed_stats: bool = False) -> dict[str, Any]:
    """Pair extracted records with editable suggestions and unresolved fields."""
    reviews = []
    for record in extracted["records"]:
        suggested = {
            key: deepcopy(record[key])
            for key in (
                "id",
                "species_id",
                "form",
                "personality",
                "nature",
                "experience",
                "ivs",
                "evs",
                "level",
                "hp",
                "stats",
            )
        }
        suggested.update(
            types=SPECIES.get(record["species_id"]) if record["form"] == 0 else None,
            nickname="",
            location="unreviewed",
            encounter=None,
            status="healthy" if record["status_bits"] == 0 else None,
            ability=ABILITY_IDS.get(record["ability_id"], f"ability-{record['ability_id']}"),
            held_item=f"item-{record['held_item_id']}" if record["held_item_id"] else None,
            moves=[
                {"move": MOVE_IDS.get(m["move_id"], f"move-{m['move_id']}"), "pp": m["pp"]}
                for m in record["moves"]
            ],
            provenance=f"{extracted['parser']}:{extracted['source_hash']}:{record['id']}",
        )

        derived, derivation_warning = boxed_derivation(record)
        if derive_boxed_stats and derived is not None:
            suggested.update(level=derived["level"], stats=derived["stats"])
        unresolved = [
            key for key in ("types", "level", "hp", "stats", "status") if suggested[key] is None
        ]
        unresolved.append("location")

        warnings = ["Nickname and encounter history require manual review"]
        if derived is not None:
            warnings.append(
                "Level and maximum stats are derived suggestions; current HP/status remain unknown"
            )
        if derivation_warning:
            warnings.append(derivation_warning)
        if record["egg"]:
            warnings.append("Egg must be explicitly excluded; it cannot enter a Run")
        if (
            record["held_item_id"]
            or record["ability_id"] not in ABILITY_IDS
            or any(m["move_id"] not in MOVE_IDS for m in record["moves"])
        ):
            warnings.append("Unmapped identifiers are preserved and remain unsupported")
        reviews.append(
            {
                "record_id": record["id"],
                "suggested": suggested,
                "unresolved_fields": unresolved,
                "warnings": warnings,
                "derivation": derived["evidence"] if derive_boxed_stats and derived else None,
                "derived_suggestions": derived,
            }
        )

    return {**extracted, "review_records": reviews}


def reviewed_run(draft: dict[str, Any], review: SaveReview) -> tuple[Run, list[dict[str, str]]]:
    """Check each decision against the source and report remaining battle limitations."""
    records = {record["id"]: record for record in draft["records"]}
    ids = [decision.record_id for decision in review.decisions]
    # Require an explicit decision for every source slot, including exclusions.
    # A missing row in the review form should never silently drop a member.
    if len(ids) != len(set(ids)) or set(ids) != set(records):
        raise reject(
            "INCOMPLETE_REVIEW", "Review each source record exactly once, including exclusions"
        )

    roster = []
    problems: list[dict[str, str]] = []
    for decision in review.decisions:
        if decision.pokemon is None:
            continue
        record, mon = records[decision.record_id], decision.pokemon
        if record["egg"]:
            raise reject("EGG_REQUIRES_EXCLUSION", "Exclude eggs explicitly from battle rosters")

        # Source identity cannot be silently changed during canonicalization.
        for key in (
            "id",
            "species_id",
            "form",
            "personality",
            "nature",
            "experience",
            "ivs",
            "evs",
        ):
            actual = getattr(mon, key)
            expected = record[key]
            if key in ("ivs", "evs"):
                expected = tuple(expected)
            if actual != expected:
                raise reject(
                    "SOURCE_IDENTITY_MISMATCH",
                    f"Review cannot change source {key}",
                    decision.record_id,
                )

        if mon.location == "unreviewed":
            raise reject(
                "UNRESOLVED_LOCATION", "Choose party, box or dead for every included record"
            )

        provenance = f"{draft['parser']}:{draft['source_hash']}:{record['id']}"
        if decision.use_derived_stats or (
            review.derive_boxed_stats and record["source_location"].startswith("box-")
        ):
            # Recompute from the stored record before marking the stats as derived.
            # The user can edit the suggested values in the review form.
            derived, _ = boxed_derivation(record)
            if derived is None:
                raise reject(
                    "BOXED_DERIVATION_UNAVAILABLE",
                    "No verified boxed derivation for this record",
                    decision.record_id,
                )
            if mon.level != derived["level"] or mon.stats.model_dump() != derived["stats"]:
                raise reject(
                    "BOXED_DERIVATION_MISMATCH",
                    "Accepted level/stats disagree with source derivation",
                    decision.record_id,
                )
            provenance += f":boxed-gen4-stats-v1@{SPECIES_SOURCE_REVISION}"

        # Keep unsupported members in the run so the roster still reflects the save.
        mon = replace(mon, provenance=provenance)
        roster.append(mon)
        problems.extend(p.model_dump() for p in pokemon_problems(mon, f"roster.{mon.id}"))

    if not roster:
        raise reject("EMPTY_REVIEWED_ROSTER", "Include at least one reviewed Pokemon")
    try:
        run = Run(
            id=review.run_id,
            reviewed=True,
            roster=tuple(roster),
            level_cap=review.level_cap,
            consumed_encounters=review.consumed_encounters,
            completed_trainers=review.completed_trainers,
        )
    except ValidationError as exc:
        raise reject(
            "INVALID_REVIEW", "Reviewed roster violates run constraints: " + str(exc)
        ) from exc

    return run, problems
