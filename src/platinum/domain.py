"""Immutable, validated contracts shared by every adapter."""

from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

Identifier = Annotated[str, Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.:-]+$")]
Stat = Annotated[int, Field(ge=1, le=999)]
Stage = Annotated[int, Field(ge=-6, le=6)]
Type = Literal[
    "normal",
    "fire",
    "water",
    "electric",
    "grass",
    "ice",
    "fighting",
    "poison",
    "ground",
    "flying",
    "psychic",
    "bug",
    "rock",
    "ghost",
    "dragon",
    "dark",
    "steel",
]


class Model(BaseModel):
    # The search uses battle states as dictionary keys. Freezing the models
    # also lets branches safely share unchanged team members.
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


class Problem(Model):
    code: str
    path: str
    message: str


class AnalysisError(ValueError):
    def __init__(self, problems: list[Problem]):
        """Keep individual problems for clients and a combined message for logs."""
        self.problems = problems
        super().__init__("; ".join(p.message for p in problems))


def reject(code: str, message: str, path: str = "request") -> AnalysisError:
    """Build a single validation error tied to the offending request field."""
    return AnalysisError([Problem(code=code, path=path, message=message)])


class Stats(Model):
    hp: Stat
    attack: Stat
    defense: Stat
    special_attack: Stat
    special_defense: Stat
    speed: Stat


class Stages(Model):
    attack: Stage = 0
    defense: Stage = 0
    special_attack: Stage = 0
    special_defense: Stage = 0
    speed: Stage = 0


class MoveSlot(Model):
    move: Identifier
    pp: Annotated[int, Field(ge=0, le=64)]


class Pokemon(Model):
    # Two members can share a species. Replay events follow the individual by ID.
    id: Identifier
    species_id: Annotated[int, Field(ge=1, le=493)]
    form: Annotated[int, Field(ge=0, le=31)] = 0
    nickname: Annotated[str, Field(max_length=40)] = ""
    level: Annotated[int, Field(ge=1, le=100)]
    types: Annotated[tuple[Type, ...], Field(min_length=1, max_length=2)]
    stats: Stats
    hp: Annotated[int, Field(ge=0, le=999)]
    ability: Identifier | None
    held_item: Identifier | None = None
    moves: Annotated[tuple[MoveSlot, ...], Field(min_length=1, max_length=4)]
    status: Literal["healthy", "burn", "poison", "paralysis", "sleep", "freeze", "toxic"]
    stages: Stages = Stages()
    location: Literal["party", "box", "dead", "unreviewed"] = "party"
    encounter: str | None = None
    nature: Annotated[int, Field(ge=0, le=24)] | None = None
    personality: Annotated[int, Field(ge=0, le=0xFFFFFFFF)] | None = None
    experience: Annotated[int, Field(ge=0, le=1640000)] | None = None
    ivs: (
        Annotated[tuple[Annotated[int, Field(ge=0, le=31)], ...], Field(min_length=6, max_length=6)]
        | None
    ) = None
    evs: (
        Annotated[
            tuple[Annotated[int, Field(ge=0, le=255)], ...], Field(min_length=6, max_length=6)
        ]
        | None
    ) = None
    provenance: str = "manual-observed-stats"

    @model_validator(mode="after")
    def invariants(self) -> Self:
        """Check health, move uniqueness, typing and the combined EV limit."""
        if self.hp > self.stats.hp or (self.location == "dead" and self.hp != 0):
            raise ValueError("HP exceeds maximum or dead Pokemon has HP")
        if len(set(self.types)) != len(self.types):
            raise ValueError("duplicate types")
        if len({m.move for m in self.moves}) != len(self.moves):
            raise ValueError("duplicate moves")
        if self.evs is not None and sum(self.evs) > 510:
            raise ValueError("total EVs exceeds 510")
        return self

    @property
    def eligible(self) -> bool:
        """Return whether this member is alive and available from the party or box."""
        return self.hp > 0 and self.location in ("party", "box")


class Run(Model):
    id: Identifier
    revision: Annotated[int, Field(ge=1)] = 1
    reviewed: bool = False
    roster: Annotated[tuple[Pokemon, ...], Field(min_length=1, max_length=546)]
    level_cap: Annotated[int, Field(ge=1, le=100)] = 100
    duplicate_clause: bool = False
    consumed_encounters: tuple[str, ...] = ()
    completed_trainers: tuple[str, ...] = ()
    ruleset: Literal["platinum-gen4-singles-v1"] = "platinum-gen4-singles-v1"

    @model_validator(mode="after")
    def invariants(self) -> Self:
        """Enforce roster identity, party size and review completeness across members."""
        if len({p.id for p in self.roster}) != len(self.roster):
            raise ValueError("Pokemon IDs must be unique")
        if sum(p.location == "party" for p in self.roster) > 6:
            raise ValueError("party exceeds six")
        if self.reviewed and any(p.location == "unreviewed" for p in self.roster):
            raise ValueError("review must resolve box/dead semantics")
        return self


class Trainer(Model):
    id: Identifier
    name: Annotated[str, Field(min_length=1, max_length=120)]
    team: Annotated[tuple[Pokemon, ...], Field(min_length=1, max_length=6)]
    ai_flags: tuple[str, ...]
    source_ai_flags: tuple[str, ...] = ()
    items: tuple[str, ...] = ()
    battle_type: str = "Singles"
    location: str | None = None
    major: bool = False
    provenance: str

    @model_validator(mode="after")
    def unique(self) -> Self:
        """Require a distinct ID for each opponent, including repeated species."""
        if len({p.id for p in self.team}) != len(self.team):
            raise ValueError("duplicate trainer team IDs")
        return self


class Battle(Model):
    player: Annotated[tuple[Pokemon, ...], Field(min_length=1, max_length=6)]
    opponent: Annotated[tuple[Pokemon, ...], Field(min_length=1, max_length=6)]
    active_player: Annotated[int, Field(ge=0)] = 0
    active_opponent: Annotated[int, Field(ge=0)] = 0
    turn: Annotated[int, Field(ge=0)] = 0

    @model_validator(mode="after")
    def indices(self) -> Self:
        """Validate active slots and keep replay identities unique across both teams."""
        if self.active_player >= len(self.player) or self.active_opponent >= len(self.opponent):
            raise ValueError("active index outside team")
        ids = [p.id for p in self.player + self.opponent]
        if len(ids) != len(set(ids)):
            raise ValueError("battle Pokemon IDs must be unique")
        return self


class Action(Model):
    kind: Literal["move", "switch", "struggle"]
    slot: Annotated[int, Field(ge=0, le=5)] = 0


def replace[T: Model](model: T, **changes: object) -> T:
    """Revalidate changes; Pydantic model_copy(update=...) bypasses invariants."""
    return type(model).model_validate({**model.model_dump(), **changes})
