"""Small original fact table; no imported trainer or ROM assets are bundled."""

from dataclasses import dataclass

from platinum.domain import Stats, Type


@dataclass(frozen=True)
class Move:
    id: str
    type: Type
    power: int
    accuracy: int
    pp: int
    category: str = "physical"
    priority: int = 0
    effect: str = "damage"
    stage_change: int = 1


MOVES = {
    m.id: m
    for m in (
        Move("tackle", "normal", 35, 95, 35),
        Move("pound", "normal", 40, 100, 35),
        Move("scratch", "normal", 40, 100, 35),
        Move("quick-attack", "normal", 40, 100, 30, priority=1),
        Move("wing-attack", "flying", 60, 100, 35),
        Move("peck", "flying", 35, 100, 35),
        Move("water-gun", "water", 40, 100, 25, "special"),
        Move("vine-whip", "grass", 35, 100, 15),
        Move("growl", "normal", 0, 100, 40, "status", effect="lower-attack"),
        Move("tail-whip", "normal", 0, 100, 30, "status", effect="lower-defense"),
        Move("leer", "normal", 0, 100, 30, "status", effect="lower-defense"),
        Move("withdraw", "water", 0, 0, 40, "status", effect="raise-defense"),
        Move("harden", "normal", 0, 0, 30, "status", effect="raise-defense"),
        Move("splash", "normal", 0, 0, 40, "status", effect="nothing"),
        # No items are admitted, so Thief has no item transfer to resolve.
        Move("thief", "dark", 40, 100, 10),
        Move("iron-defense", "steel", 0, 0, 15, "status", effect="raise-defense", stage_change=2),
        Move("cut", "normal", 50, 95, 30),
        Move("gust", "flying", 40, 100, 35, "special"),
        Move("slam", "normal", 80, 75, 20),
        Move("horn-attack", "normal", 65, 100, 25),
        Move("hydro-pump", "water", 120, 80, 5, "special"),
        Move("surf", "water", 95, 100, 15, "special"),
        Move("drill-peck", "flying", 80, 100, 20),
        Move("strength", "normal", 80, 100, 15),
        Move("rock-throw", "rock", 50, 90, 15),
        Move("earthquake", "ground", 100, 100, 10),
        Move("swift", "normal", 60, 0, 20, "special"),
        Move("mach-punch", "fighting", 40, 100, 30, priority=1),
        Move("faint-attack", "dark", 60, 0, 20),
        Move("megahorn", "bug", 120, 85, 10),
        Move("brick-break", "fighting", 75, 100, 15),
        Move("aerial-ace", "flying", 60, 0, 20),
        Move("dragon-claw", "dragon", 80, 100, 15),
        Move("magical-leaf", "grass", 60, 0, 20, "special"),
        Move("seed-bomb", "grass", 80, 100, 15),
        Move("x-scissor", "bug", 80, 100, 15),
        Move("ice-shard", "ice", 40, 100, 30, priority=1),
        Move("aqua-jet", "water", 40, 100, 20, priority=1),
        Move("struggle", "normal", 50, 100, 1, effect="struggle"),
    )
}

# Multipliers stored as numerator / 2, including Gen IV Steel resistances.
_MATCHUPS = {
    "normal": ("", "rock steel", "ghost"),
    "fire": ("grass ice bug steel", "fire water rock dragon", ""),
    "water": ("fire ground rock", "water grass dragon", ""),
    "electric": ("water flying", "electric grass dragon", "ground"),
    "grass": ("water ground rock", "fire grass poison flying bug dragon steel", ""),
    "ice": ("grass ground flying dragon", "fire water ice steel", ""),
    "fighting": ("normal ice rock dark steel", "poison flying psychic bug", "ghost"),
    "poison": ("grass", "poison ground rock ghost", "steel"),
    "ground": ("fire electric poison rock steel", "grass bug", "flying"),
    "flying": ("grass fighting bug", "electric rock steel", ""),
    "psychic": ("fighting poison", "psychic steel", "dark"),
    "bug": ("grass psychic dark", "fire fighting poison flying ghost steel", ""),
    "rock": ("fire ice flying bug", "fighting ground steel", ""),
    "ghost": ("psychic ghost", "dark steel", "normal"),
    "dragon": ("dragon", "steel", ""),
    "dark": ("psychic ghost", "fighting dark steel", ""),
    "steel": ("ice rock", "fire water electric steel", ""),
}


def multiplier(attack: Type, defense: Type) -> int:
    """Return twice the type multiplier so half damage uses integer arithmetic."""
    strong, weak, immune = _MATCHUPS[attack]
    if defense in immune.split():
        return 0
    if defense in strong.split():
        return 4
    return 1 if defense in weak.split() else 2


# This importer lookup is deliberately small. Unknown species retain a support error.
SPECIES: dict[int, tuple[Type, ...]] = {
    129: ("water",),
    387: ("grass",),
    390: ("fire",),
    393: ("water",),
    396: ("normal", "flying"),
    399: ("normal",),
    403: ("electric",),
    412: ("bug",),
}
DATA_VERSION = "hand-authored-facts-v3"

SPECIES_NAMES = {
    129: "Magikarp",
    387: "Turtwig",
    390: "Chimchar",
    393: "Piplup",
    396: "Starly",
    399: "Bidoof",
    403: "Shinx",
    412: "Burmy",
}

# Verified Gen IV base data for the small save-review catalog.  These values are
# deliberately separate from battle support: metadata presence never enables a
# species or mechanic by itself.
SPECIES_BASE_STATS: dict[int, Stats] = {
    129: Stats(hp=20, attack=10, defense=55, speed=80, special_attack=15, special_defense=20),
    387: Stats(hp=55, attack=68, defense=64, speed=31, special_attack=45, special_defense=55),
    390: Stats(hp=44, attack=58, defense=44, speed=61, special_attack=58, special_defense=44),
    393: Stats(hp=53, attack=51, defense=53, speed=40, special_attack=61, special_defense=56),
    396: Stats(hp=40, attack=55, defense=30, speed=60, special_attack=30, special_defense=30),
    399: Stats(hp=59, attack=45, defense=40, speed=31, special_attack=35, special_defense=40),
    403: Stats(hp=45, attack=65, defense=34, speed=45, special_attack=40, special_defense=34),
    412: Stats(hp=40, attack=29, defense=45, speed=36, special_attack=29, special_defense=45),
}

# Experience growth families are part of save interpretation, not battle support.
SPECIES_GROWTH: dict[int, str] = {
    129: "slow",
    387: "medium-slow",
    390: "medium-slow",
    393: "medium-slow",
    396: "medium-slow",
    399: "medium-fast",
    403: "medium-slow",
    412: "medium-fast",
}

SPECIES_SOURCE_REVISION = "c248fb3f8cc9934ded800e489567c5c0eeee92eb"
SPECIES_SOURCE_PATHS = {
    id_: f"res/pokemon/{name.lower()}/data.json" for id_, name in SPECIES_NAMES.items()
}

# Battle and manual-entry extensions verified against the same pinned revision.
# Boxed stat reconstruction additionally requires verified growth metadata.
SPECIES_NAMES.update(
    {
        55: "Golduck",
        67: "Machoke",
        75: "Graveler",
        99: "Kingler",
        119: "Seaking",
        407: "Roserade",
        424: "Ambipom",
        41: "Zubat",
        42: "Golbat",
        54: "Psyduck",
        66: "Machop",
        74: "Geodude",
        77: "Ponyta",
        78: "Rapidash",
        95: "Onix",
        98: "Krabby",
        118: "Goldeen",
        169: "Crobat",
        190: "Aipom",
        214: "Heracross",
        215: "Sneasel",
        315: "Roselia",
        388: "Grotle",
        389: "Torterra",
        391: "Monferno",
        392: "Infernape",
        394: "Prinplup",
        395: "Empoleon",
        410: "Shieldon",
        417: "Pachirisu",
        418: "Buizel",
        419: "Floatzel",
        443: "Gible",
        444: "Gabite",
        445: "Garchomp",
        447: "Riolu",
        448: "Lucario",
    }
)
SPECIES.update(
    {
        55: ("water",),
        67: ("fighting",),
        75: ("rock", "ground"),
        99: ("water",),
        119: ("water",),
        407: ("grass", "poison"),
        424: ("normal",),
        41: (
            "poison",
            "flying",
        ),
        42: (
            "poison",
            "flying",
        ),
        54: ("water",),
        66: ("fighting",),
        74: (
            "rock",
            "ground",
        ),
        77: ("fire",),
        78: ("fire",),
        95: (
            "rock",
            "ground",
        ),
        98: ("water",),
        118: ("water",),
        169: (
            "poison",
            "flying",
        ),
        190: ("normal",),
        214: (
            "bug",
            "fighting",
        ),
        215: (
            "dark",
            "ice",
        ),
        315: (
            "grass",
            "poison",
        ),
        388: ("grass",),
        389: (
            "grass",
            "ground",
        ),
        391: (
            "fire",
            "fighting",
        ),
        392: (
            "fire",
            "fighting",
        ),
        394: ("water",),
        395: (
            "water",
            "steel",
        ),
        410: (
            "rock",
            "steel",
        ),
        417: ("electric",),
        418: ("water",),
        419: ("water",),
        443: (
            "dragon",
            "ground",
        ),
        444: (
            "dragon",
            "ground",
        ),
        445: (
            "dragon",
            "ground",
        ),
        447: ("fighting",),
        448: (
            "fighting",
            "steel",
        ),
    }
)
SPECIES_BASE_STATS.update(
    {
        55: Stats(hp=80, attack=82, defense=78, speed=85, special_attack=95, special_defense=80),
        67: Stats(hp=80, attack=100, defense=70, speed=45, special_attack=50, special_defense=60),
        75: Stats(hp=55, attack=95, defense=115, speed=35, special_attack=45, special_defense=45),
        99: Stats(hp=55, attack=130, defense=115, speed=75, special_attack=50, special_defense=50),
        119: Stats(hp=80, attack=92, defense=65, speed=68, special_attack=65, special_defense=80),
        407: Stats(hp=60, attack=70, defense=55, speed=90, special_attack=125, special_defense=105),
        424: Stats(hp=75, attack=100, defense=66, speed=115, special_attack=60, special_defense=66),
        41: Stats(hp=40, attack=45, defense=35, speed=55, special_attack=30, special_defense=40),
        42: Stats(hp=75, attack=80, defense=70, speed=90, special_attack=65, special_defense=75),
        54: Stats(hp=50, attack=52, defense=48, speed=55, special_attack=65, special_defense=50),
        66: Stats(hp=70, attack=80, defense=50, speed=35, special_attack=35, special_defense=35),
        74: Stats(hp=40, attack=80, defense=100, speed=20, special_attack=30, special_defense=30),
        77: Stats(hp=50, attack=85, defense=55, speed=90, special_attack=65, special_defense=65),
        78: Stats(hp=65, attack=100, defense=70, speed=105, special_attack=80, special_defense=80),
        95: Stats(hp=35, attack=45, defense=160, speed=70, special_attack=30, special_defense=45),
        98: Stats(hp=30, attack=105, defense=90, speed=50, special_attack=25, special_defense=25),
        118: Stats(hp=45, attack=67, defense=60, speed=63, special_attack=35, special_defense=50),
        169: Stats(hp=85, attack=90, defense=80, speed=130, special_attack=70, special_defense=80),
        190: Stats(hp=55, attack=70, defense=55, speed=85, special_attack=40, special_defense=55),
        214: Stats(hp=80, attack=125, defense=75, speed=85, special_attack=40, special_defense=95),
        215: Stats(hp=55, attack=95, defense=55, speed=115, special_attack=35, special_defense=75),
        315: Stats(hp=50, attack=60, defense=45, speed=65, special_attack=100, special_defense=80),
        388: Stats(hp=75, attack=89, defense=85, speed=36, special_attack=55, special_defense=65),
        389: Stats(hp=95, attack=109, defense=105, speed=56, special_attack=75, special_defense=85),
        391: Stats(hp=64, attack=78, defense=52, speed=81, special_attack=78, special_defense=52),
        392: Stats(
            hp=76, attack=104, defense=71, speed=108, special_attack=104, special_defense=71
        ),
        394: Stats(hp=64, attack=66, defense=68, speed=50, special_attack=81, special_defense=76),
        395: Stats(hp=84, attack=86, defense=88, speed=60, special_attack=111, special_defense=101),
        410: Stats(hp=30, attack=42, defense=118, speed=30, special_attack=42, special_defense=88),
        417: Stats(hp=60, attack=45, defense=70, speed=95, special_attack=45, special_defense=90),
        418: Stats(hp=55, attack=65, defense=35, speed=85, special_attack=60, special_defense=30),
        419: Stats(hp=85, attack=105, defense=55, speed=115, special_attack=85, special_defense=50),
        443: Stats(hp=58, attack=70, defense=45, speed=42, special_attack=40, special_defense=45),
        444: Stats(hp=68, attack=90, defense=65, speed=82, special_attack=50, special_defense=55),
        445: Stats(
            hp=108, attack=130, defense=95, speed=102, special_attack=80, special_defense=85
        ),
        447: Stats(hp=40, attack=70, defense=40, speed=60, special_attack=35, special_defense=40),
        448: Stats(hp=70, attack=110, defense=70, speed=90, special_attack=115, special_defense=70),
    }
)
