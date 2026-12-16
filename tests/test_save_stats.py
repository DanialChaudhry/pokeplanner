"""Independent numeric regressions from the pinned Gen IV facts and hand arithmetic."""

import pytest

from platinum.catalog import SPECIES_BASE_STATS, SPECIES_GROWTH
from platinum.domain import Stats
from platinum.stats import calculate_stats, experience_at_level, level_for_experience

# Numeric primary CSV rows; expected values never call the production formula.
THRESHOLDS = {
    "medium-fast": ((1, 0), (2, 8), (10, 1000), (50, 125000), (100, 1000000)),
    "medium-slow": ((1, 0), (2, 9), (5, 135), (10, 560), (100, 1059860)),
    "slow": ((1, 0), (2, 10), (5, 156), (10, 1250), (100, 1250000)),
    "fast": ((1, 0), (2, 6), (5, 100), (10, 800), (100, 800000)),
    "erratic": ((1, 0), (2, 15), (10, 1800), (50, 125000), (100, 600000)),
    "fluctuating": ((1, 0), (2, 4), (10, 540), (100, 1640000)),
}


@pytest.mark.parametrize(
    "growth,level,threshold",
    [(growth, level, exp) for growth, rows in THRESHOLDS.items() for level, exp in rows],
)
def test_primary_threshold_boundaries(growth, level, threshold):
    """Check level transitions at the exact experience thresholds."""
    assert experience_at_level(level, growth) == threshold
    assert level_for_experience(threshold, growth) == level
    if level > 1:
        assert level_for_experience(threshold - 1, growth) == level - 1
    if level < 100:
        assert level_for_experience(threshold + 1, growth) == level


@pytest.mark.parametrize("growth", THRESHOLDS)
def test_growth_cap_rejected(growth):
    """Reject experience above the selected family's level 100 threshold."""
    maximum = THRESHOLDS[growth][-1][1]
    with pytest.raises(ValueError):
        level_for_experience(maximum + 1, growth)


@pytest.mark.parametrize("experience", [-1, 1640001, True, 12.5])
def test_invalid_exp_rejected(experience):
    """Reject malformed experience values before looking up a level."""
    with pytest.raises(ValueError):
        level_for_experience(experience, "medium-slow")


@pytest.mark.parametrize("level", [0, 101, False, 50.5])
def test_invalid_level_rejected(level):
    """Bound the growth calculation to valid levels."""
    with pytest.raises(ValueError):
        experience_at_level(level, "medium-slow")


def test_unknown_growth_is_not_a_default_curve():
    """Leave experience unresolved when the growth family is unknown."""
    assert level_for_experience(560, "unknown") is None
    assert experience_at_level(10, "unknown") is None


# All 25 nature affinities stated in stat names, independent of quotient/modulo.
AFFINITIES = (
    (None, None),
    ("attack", "defense"),
    ("attack", "speed"),
    ("attack", "special_attack"),
    ("attack", "special_defense"),
    ("defense", "attack"),
    (None, None),
    ("defense", "speed"),
    ("defense", "special_attack"),
    ("defense", "special_defense"),
    ("speed", "attack"),
    ("speed", "defense"),
    (None, None),
    ("speed", "special_attack"),
    ("speed", "special_defense"),
    ("special_attack", "attack"),
    ("special_attack", "defense"),
    ("special_attack", "speed"),
    (None, None),
    ("special_attack", "special_defense"),
    ("special_defense", "attack"),
    ("special_defense", "defense"),
    ("special_defense", "speed"),
    ("special_defense", "special_attack"),
    (None, None),
)


@pytest.mark.parametrize("nature,affinity", tuple(enumerate(AFFINITIES)))
def test_all_natures_after_integer_stat_floor(nature, affinity):
    """Apply each nature modifier after rounding the base stat to an integer."""
    base = Stats(hp=53, attack=51, defense=53, speed=40, special_attack=61, special_defense=56)
    # IVs 31/30/29/28/27/26 and EVs 3/4/7/8/11/12 at L50 give:
    expected = {
        "hp": 128,
        "attack": 71,
        "defense": 73,
        "speed": 60,
        "special_attack": 80,
        "special_defense": 75,
    }
    increased, decreased = affinity
    if increased:
        expected[increased] = expected[increased] * 11 // 10
        expected[decreased] = expected[decreased] * 9 // 10
    assert calculate_stats(
        base, 50, (31, 30, 29, 28, 27, 26), (3, 4, 7, 8, 11, 12), nature
    ) == Stats(**expected)


def test_ev_quarter_floor_and_level_endpoints():
    """Verify EV groups of four at the low and high ends of the level range."""
    base = SPECIES_BASE_STATS[393]
    assert calculate_stats(base, 100, (0,) * 6, (0, 3, 0, 0, 0, 0), 0).attack == 107
    assert calculate_stats(base, 100, (0,) * 6, (0, 4, 0, 0, 0, 0), 0).attack == 108
    assert calculate_stats(base, 1, (0,) * 6, (0,) * 6, 0) == Stats(
        hp=12, attack=6, defense=6, speed=5, special_attack=6, special_defense=6
    )
    assert calculate_stats(base, 100, (31,) * 6, (255, 255, 0, 0, 0, 0), 0).hp == 310


@pytest.mark.parametrize(
    "field,value",
    [
        ("level", 0),
        ("level", 101),
        ("level", True),
        ("nature", -1),
        ("nature", 25),
        ("ivs", (32,) * 6),
        ("ivs", (0,) * 5),
        ("evs", (256, 0, 0, 0, 0, 0)),
        ("evs", (255,) * 6),
        ("ivs", (False,) * 6),
    ],
)
def test_invalid_stat_inputs(field, value):
    """Reject invalid stat inputs before applying the level and nature formulas."""
    arguments = {
        "base": SPECIES_BASE_STATS[393],
        "level": 50,
        "ivs": (0,) * 6,
        "evs": (0,) * 6,
        "nature": 0,
    }
    arguments[field] = value
    with pytest.raises(ValueError):
        calculate_stats(**arguments)


def test_catalog_growth_facts():
    """Cross-check catalog growth families against independent expectations."""
    assert SPECIES_GROWTH == {
        129: "slow",
        387: "medium-slow",
        390: "medium-slow",
        393: "medium-slow",
        396: "medium-slow",
        399: "medium-fast",
        403: "medium-slow",
        412: "medium-fast",
    }
