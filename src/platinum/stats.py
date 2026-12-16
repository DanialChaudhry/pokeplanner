"""Gen IV observed-stat reconstruction with explicit inputs and trainer provenance."""

from platinum.domain import Stats

STAT_ORDER = ("hp", "attack", "defense", "speed", "special_attack", "special_defense")


GROWTH_FAMILIES = frozenset(
    {"slow", "medium-fast", "medium-slow", "fast", "erratic", "fluctuating"}
)


def experience_at_level(level: int, growth: str) -> int | None:
    """Gen IV growth-table thresholds; unknown families remain unresolved.

    Independently compared to every row of the pinned primary exp_tables.csv.
    Level one is explicitly zero, including the medium-slow polynomial exception.
    """
    if type(level) is not int or not 1 <= level <= 100:
        raise ValueError("Invalid level")
    if growth not in GROWTH_FAMILIES:
        return None
    if level == 1:
        return 0

    n = level
    if growth == "slow":
        return 5 * n**3 // 4
    if growth == "medium-fast":
        return n**3
    if growth == "fast":
        return 4 * n**3 // 5
    if growth == "medium-slow":
        return 6 * n**3 // 5 - 15 * n**2 + 100 * n - 140

    if growth == "erratic":
        if n <= 50:
            return n**3 * (100 - n) // 50
        if n <= 68:
            return n**3 * (150 - n) // 100
        if n <= 98:
            return n**3 * ((1911 - 10 * n) // 3) // 500
        return n**3 * (160 - n) // 100

    # The remaining growth family is Fluctuating. Keep each integer division in place.
    if n <= 15:
        return n**3 * ((n + 1) // 3 + 24) // 50
    if n <= 36:
        return n**3 * (n + 14) // 50
    return n**3 * (n // 2 + 32) // 50


def level_for_experience(experience: int, growth: str) -> int | None:
    """Return level for valid EXP; reject values exceeding that family's cap."""
    if type(experience) is not int or not 0 <= experience <= 1_640_000:
        raise ValueError("Invalid experience")
    maximum = experience_at_level(100, growth)
    if maximum is None:
        return None
    if experience > maximum:
        raise ValueError("Experience exceeds growth-family level-100 maximum")

    level = 1
    for candidate in range(2, 101):
        threshold = experience_at_level(candidate, growth)
        assert threshold is not None
        if threshold > experience:
            break
        level = candidate
    return level


def calculate_stats(
    base: Stats, level: int, ivs: tuple[int, ...], evs: tuple[int, ...], nature: int
) -> Stats:
    """Compute ordinary stats from level, IVs, EVs and nature.

    Callers must handle species with exceptional stat formulas such as Shedinja.
    """
    if (
        type(level) is not int
        or not 1 <= level <= 100
        or type(nature) is not int
        or not 0 <= nature < 25
        or len(ivs) != 6
        or len(evs) != 6
        or any(type(iv) is not int or not 0 <= iv <= 31 for iv in ivs)
        or any(type(ev) is not int or not 0 <= ev <= 255 for ev in evs)
        or sum(evs) > 510
        or any(not 1 <= getattr(base, name) <= 255 for name in STAT_ORDER)
    ):
        raise ValueError("Invalid stat calculation inputs")

    values = {}
    for i, name in enumerate(STAT_ORDER):
        raw = (2 * getattr(base, name) + ivs[i] + evs[i] // 4) * level // 100
        if i == 0:
            values[name] = raw + level + 10
        else:
            value = raw + 5
            # Nature IDs encode a 5 by 5 table of raised and lowered stats, skipping HP.
            # Diagonal entries cancel out and leave all five stats unchanged.
            if nature // 5 != nature % 5:
                if i - 1 == nature // 5:
                    value = value * 110 // 100
                elif i - 1 == nature % 5:
                    value = value * 90 // 100
            values[name] = value

    return Stats.model_validate(values)


def trainer_personality(
    trainer_id: int,
    species_id: int,
    level: int,
    iv_scale: int,
    trainer_class_id: int,
    female_class: bool = False,
) -> int:
    """Reproduce the trainer personality using the class draw count and gender modifier."""
    if min(trainer_id, trainer_class_id) < 0 or not 0 <= iv_scale <= 255:
        raise ValueError("Invalid trainer parameters")

    seed = iv_scale + level + species_id + trainer_id
    value = seed
    for _ in range(trainer_class_id):
        seed = (seed * 0x41C64E6D + 0x6073) & 0xFFFFFFFF
        value = seed >> 16
    return (value << 8) + (120 if female_class else 136)
