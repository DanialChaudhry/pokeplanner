"""Independent vectors from pinned battle_lib.c and battle_display.c.

Expected integers are hand calculated in each test, not generated with the
implementation under test. These expose the cartridge's u8 bugs deliberately.
"""

import pytest

from platinum.domain import Battle, MoveSlot, Stages, replace
from platinum.engine import run_battle
from platinum.replacements import _type_score, replace_fainted_opponent, select_post_ko
from platinum.support import preflight


def mon(base, id_, moves, **changes):
    """Give a reserve depleted moves to isolate how replacement scoring treats PP."""
    return replace(base, id=id_, moves=tuple(MoveSlot(move=m, pp=0) for m in moves), **changes)


@pytest.mark.parametrize(
    "attacking,defending,expected",
    [
        (("normal",), ("normal",), 80),
        (("water",), ("fire",), 160),
        (("water",), ("rock", "ground"), 64),  # (40*2*2)*2 = 320 -> 64
        (("grass", "normal"), ("rock", "ground"), 180),  # 160 + 20
        (("water",), ("water", "grass"), 20),  # (40/2/2)*2
        (("normal", "flying"), ("ghost", "rock"), 20),  # 0 + 20
    ],
)
def test_offensive_type_scores(player, trainer, attacking, defending, expected):
    """Compare offensive type scores against hand-calculated reference values."""
    attacker = replace(trainer.team[0], types=attacking)
    defender = replace(player, types=defending)
    assert _type_score(attacker, defender) == expected
    # Defender slot order cannot change these exact type scores.
    assert _type_score(attacker, replace(defender, types=tuple(reversed(defending)))) == expected


def test_type_byte_overflow_changes_stage_one_winner(player, trainer):
    """Preserve byte overflow when choosing the strongest offensive typing."""
    target = replace(player, types=("rock", "ground"))
    base = trainer.team[0]
    state = Battle(
        player=(target,),
        opponent=(
            replace(base, hp=0),
            mon(base, "mono", ("water-gun",), types=("water",)),
            mon(base, "dual", ("water-gun",), types=("grass", "normal")),
        ),
    )
    slot, evidence = select_post_ko(state)
    assert slot == 2  # 180 wins against the overflowed 64, despite lower unwrapped score.
    assert evidence["reason"] == "post_ko_type_matchup"
    assert [row["type_score"] for row in evidence["type_scores"]] == [64, 180]


def test_stage_one_uses_status_moves_and_ignores_pp(player, trainer):
    """Exercise the first selection pass with depleted status moves."""
    target = replace(player, types=("fire",))
    base = trainer.team[0]
    state = Battle(
        player=(target,),
        opponent=(replace(base, hp=0), mon(base, "candidate", ("withdraw",), types=("water",))),
    )
    assert select_post_ko(state)[1]["reason"] == "post_ko_type_matchup"


def test_stage_one_cancels_super_effective_resistance_and_skips_no_super(player, trainer):
    """Cancel opposing type modifiers before checking for a super-effective option."""
    base = trainer.team[0]
    state = Battle(
        player=(replace(player, types=("water", "grass")),),
        opponent=(replace(base, hp=0), mon(base, "candidate", ("water-gun",), types=("grass",))),
    )
    # Grass attack on Water/Grass is neutral, and candidate's Water Gun is x1/4.
    assert select_post_ko(state)[1]["reason"] == "post_ko_damage"
    assert select_post_ko(state)[1]["type_scores"][0]["super_effective_move"] is False


def test_stage_two_truncates_before_stab_and_after_type(player, trainer):
    """Check both narrowing operations around same-type and type modifiers."""
    base = replace(
        trainer.team[0],
        level=100,
        types=("normal",),
        stats=replace(trainer.team[0].stats, attack=100),
    )
    target = replace(player, types=("normal",), stats=replace(player.stats, defense=10))
    state = Battle(
        player=(target,),
        opponent=(
            replace(base, hp=0),
            mon(base, "pound", ("pound",)),
            mon(base, "wing", ("wing-attack",)),
        ),
    )
    slot, evidence = select_post_ko(state)
    # Pound raw = 42*40*100/10/50 + 2 = 338 -> 82; STAB -> 123.
    # Wing raw = 42*60*100/10/50 + 2 = 506 -> 250; no STAB -> 250.
    # A single end-only truncation wrongly gives Pound 507 % 256 = 251.
    assert slot == 2
    assert evidence["move_scores"] == [
        {"slot": 1, "move": "pound", "raw": 338, "raw_byte": 82, "score": 123},
        {"slot": 2, "move": "wing-attack", "raw": 506, "raw_byte": 250, "score": 250},
    ]
    # Make Wing STAB: the second assignment also wraps 250*1.5 = 375 -> 119.
    state = replace(
        state, opponent=(replace(base, hp=0, types=("normal", "flying")), *state.opponent[1:])
    )
    slot, evidence = select_post_ko(state)
    assert slot == 1
    assert evidence["move_scores"][1]["score"] == 119


def test_stage_two_uses_fainted_stats_and_resets_stages_before_scoring(player, trainer):
    """Score reserve moves with the fainted attacker's reset stat stages."""
    base = trainer.team[0]
    fainted = replace(
        base,
        hp=0,
        level=100,
        types=("normal",),
        stages=Stages(attack=-6),
        stats=replace(base.stats, attack=100, special_attack=1),
    )
    target = replace(
        player, types=("normal",), stats=replace(player.stats, defense=10, special_defense=10)
    )
    state = Battle(
        player=(target,),
        opponent=(
            fainted,
            mon(base, "weak", ("pound",), stats=replace(base.stats, attack=1)),
            mon(base, "strong", ("water-gun",), stats=replace(base.stats, special_attack=999)),
        ),
    )
    slot, evidence = select_post_ko(state)
    # Despite the candidate stats, fainted mon's Pound scores 123 and Water Gun 5.
    assert slot == 1
    assert [row["score"] for row in evidence["move_scores"]] == [123, 5]


def test_stage_two_zero_hp_pinch_ability_uses_fainted_mon(player, trainer):
    """Include low-HP ability bonuses when scoring from a fainted attacker."""
    base = trainer.team[0]
    fainted = replace(
        base,
        hp=0,
        level=10,
        types=("water",),
        ability="torrent",
        stats=replace(base.stats, special_attack=20),
    )
    target = replace(player, types=("normal",), stats=replace(player.stats, special_defense=10))
    state = Battle(
        player=(target,),
        opponent=(fainted, mon(base, "candidate", ("water-gun",), ability="keen-eye")),
    )
    _, evidence = select_post_ko(state)
    # Torrent still boosts at 0 HP: 6 * 60 * 20 / 10 / 50 + 2 = 16, STAB = 24.
    assert evidence["move_scores"][0]["score"] == 24


def test_status_moves_get_artificial_score_but_never_real_damage(player, trainer):
    """Separate the replacement heuristic's status score from actual damage."""
    base = replace(trainer.team[0], types=("normal",))
    state = Battle(
        player=(replace(player, types=("normal",)),),
        opponent=(
            replace(base, hp=0),
            mon(base, "status", ("growl",)),
            mon(base, "attack", ("pound",)),
        ),
    )
    _, evidence = select_post_ko(state)
    # CalcMoveDamage leaves status-class damage at 0 then adds 2; STAB yields 3.
    assert evidence["move_scores"][0] == {
        "slot": 1,
        "move": "growl",
        "raw": 2,
        "raw_byte": 2,
        "score": 3,
    }


def test_byte_zero_remains_zero_and_caller_falls_back(player, trainer):
    """Keep a truncated zero score through type adjustment and use the fallback."""
    base = replace(
        trainer.team[0],
        level=10,
        types=("normal",),
        stats=replace(trainer.team[0].stats, attack=121),
    )
    target = replace(player, types=("normal",), stats=replace(player.stats, defense=2))
    state = Battle(
        player=(target,),
        opponent=(
            replace(base, hp=0),
            mon(base, "first", ("tackle",)),
            mon(base, "second", ("tackle",)),
        ),
    )
    slot, evidence = select_post_ko(state)
    # 6*35*121/2/50+2 = 256 -> 0; ApplyTypeChart does not raise this to 1.
    assert slot == 1
    assert evidence["reason"] == "post_ko_party_order_fallback"
    assert evidence["move_scores"][0]["score"] == 0


def test_all_immune_fallback_and_ineligible_reserves_excluded(player, trainer):
    """Choose an eligible fallback when every attack meets immunity."""
    base = trainer.team[0]
    state = Battle(
        player=(replace(player, types=("ghost",)),),
        opponent=(
            replace(base, hp=0),
            mon(base, "dead", ("pound",), hp=0, location="dead"),
            mon(base, "first", ("pound",)),
            mon(base, "second", ("growl",)),
        ),
    )
    slot, evidence = select_post_ko(state)
    assert slot == 2
    assert evidence["reason"] == "post_ko_party_order_fallback"
    assert [row["slot"] for row in evidence["move_scores"]] == [2, 3]


def test_three_to_six_opponents_complete_and_replay(player, trainer):
    """Check complete seeded replays for each supported larger party size."""
    for size in range(3, 7):
        team = tuple(replace(trainer.team[0], id=f"opponent-{i}") for i in range(size))
        fixture = replace(trainer, team=team)
        preflight((player,), fixture)
        # A healthy stronger player gives a bounded deterministic integration vector.
        lead = replace(
            player,
            hp=999,
            stats=replace(
                player.stats, hp=999, attack=999, defense=999, special_defense=999, speed=999
            ),
        )
        state, trace, outcome = run_battle((lead,), fixture, 84)
        assert outcome == "win"
        assert all(p.hp == 0 for p in state.opponent)
        assert len([e for e in trace if e["event"] == "replacement"]) == size - 1
        assert run_battle((lead,), fixture, 84) == (state, trace, outcome)


def test_multi_reserve_matchup_gate_checks_every_player_and_opponent(player, trainer):
    """Check all possible active pairs before admitting a multi-reserve battle."""
    from platinum.domain import AnalysisError

    team = tuple(replace(trainer.team[0], id=f"opponent-{i}") for i in range(6))
    team = (*team[:-1], mon(team[-1], "last", ("vine-whip",)))
    with pytest.raises(AnalysisError, match="voluntary"):
        preflight((player,), replace(trainer, team=team))
    with pytest.raises(AnalysisError, match="voluntary"):
        preflight(
            (player, replace(player, id="bench", types=("ghost",))),
            replace(trainer, team=team[:-1]),
        )


def test_replacement_retains_hp_pp_and_resets_both_stage_sets(player, trainer):
    """Reset incoming and outgoing stages while preserving HP and move usage."""
    base = trainer.team[0]
    state = Battle(
        player=(player,),
        opponent=(
            replace(base, hp=0, stages=Stages(attack=-6)),
            mon(base, "first", ("pound",), hp=4, stages=Stages(defense=6)),
            mon(base, "second", ("growl",)),
        ),
    )
    result, event = replace_fainted_opponent(state)
    assert result.active_opponent == 1
    assert result.opponent[1].hp == 4
    assert result.opponent[1].moves[0].pp == 0
    assert result.opponent[0].stages == result.opponent[1].stages == Stages()
    assert event["reason"] == "post_ko_damage"
