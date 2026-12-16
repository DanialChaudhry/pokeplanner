import pytest

from platinum.catalog import MOVES
from platinum.demos import SCENARIOS
from platinum.domain import AnalysisError, replace
from platinum.matchups import MatchupRequest, preview
from platinum.mechanics import damage
from platinum.support import preflight


def test_practice_lineups():
    """Validate the practice teams before using them in comparisons."""
    decisions = set()
    for i, scenario in enumerate(SCENARIOS):
        decisions.add(scenario.decision)
        assert {team[0].id for _, team, _ in scenario.choices()} == {p.id for p in scenario.team}
        for member in scenario.team + scenario.opponents:
            assert len(member.moves) == 4
            assert member.hp == member.stats.hp and not member.nickname
            assert all(m.pp == MOVES[m.move].pp for m in member.moves)
        for _, team, _ in scenario.choices():
            preflight(team, scenario.trainer(i))
    assert decisions == {"lead", "switch", "move"}


def test_switch_immunity_and_hp():
    """Compare incoming damage before and after switching into a Ground immunity."""
    stage = SCENARIOS[5]
    aipom, golbat = stage.team[:2]
    geodude = stage.opponents[0]

    def earthquake(target):
        """Read the opponent's Earthquake preview against the selected switch target."""
        return preview(MatchupRequest(player=target, opponent=geodude))["opponent"]["moves"][0]

    assert earthquake(aipom)["rolls"] == [
        damage(geodude, aipom, MOVES["earthquake"], roll) for roll in range(85, 101)
    ]
    assert earthquake(replace(aipom, hp=1))["ko"] == 1
    assert earthquake(golbat)["rolls"] == [0] * 16
    assert earthquake(golbat)["ko"] == 0
    assert (
        earthquake(replace(aipom, stages=replace(aipom.stages, defense=2)))["rolls"][0]
        < earthquake(aipom)["rolls"][0]
    )
    assert aipom.hp == aipom.stats.hp and aipom.stages.defense == 0


def test_priority_and_ivs():
    """Check action ordering alongside the combatant's individual stat inputs."""
    stage = SCENARIOS[4]
    player = replace(stage.team[0], ivs=(1, 2, 3, 4, 5, 6))
    result = preview(MatchupRequest(player=player, opponent=stage.opponents[0]))
    assert result["player"]["ivs"]["speed"] == 4
    assert result["player"]["ivs"]["special_defense"] == 6
    assert result["order"][0][0] == "opponent"
    assert result["player"]["moves"][1]["priority"] == 1


@pytest.mark.parametrize("change", [{"held_item": "unknown"}, {"hp": 0}, {"status": "burn"}])
def test_unsupported_preview(change):
    """Reject unsupported combatants before displaying a damage range."""
    stage = SCENARIOS[0]
    with pytest.raises(AnalysisError):
        preview(
            MatchupRequest(player=stage.team[0], opponent=replace(stage.opponents[0], **change))
        )


def test_preview_distinguishes_status_caps_and_blocked_criticals():
    """Show when a stage cap or ability removes a possible outcome."""
    buizel = SCENARIOS[1].team[0]
    krabby = SCENARIOS[6].opponents[-1]
    weakened = replace(krabby, stages=replace(krabby.stages, attack=-6))
    result = preview(MatchupRequest(player=buizel, opponent=weakened))
    water, growl, *_ = result["player"]["moves"]
    assert water["critical_rolls"] == []
    assert growl["effect"] == "already-at-minimum"
    assert growl["ko"] == 0
    blocked = preview(
        MatchupRequest(player=buizel, opponent=replace(krabby, ability="hyper-cutter"))
    )
    assert blocked["player"]["moves"][1]["effect"] == "blocked"


def test_preview_uses_struggle_only_after_all_pp_is_spent():
    """Keep ordinary moves available until their last usable PP is spent."""
    mon = SCENARIOS[0].team[0]
    exhausted = replace(mon, moves=tuple(replace(slot, pp=0) for slot in mon.moves))
    result = preview(MatchupRequest(player=exhausted, opponent=SCENARIOS[0].opponents[0]))
    assert [move["kind"] for move in result["player"]["moves"]] == ["struggle"]


def test_guarantee_rejects_miss_and_speed_tie_and_random_enemy():
    """Require the opening to survive every turn order, enemy choice and accuracy draw."""
    from platinum.demos import member
    from platinum.domain import Action
    from platinum.stress import guaranteed_line

    player = member("Ponyta", 20, "run-away", "tackle", "strength")
    enemy = member("Ponyta", 20, "run-away", "strength", "tail-whip")
    # At 1 HP either hit ends the fight. This isolates the speed tie, a possible
    # miss with Tackle, and the opponent's choice between damage and Tail Whip.
    player = replace(player, hp=1)
    enemy = replace(enemy, id="rival", hp=1)
    trainer = replace(SCENARIOS[0].trainer(0), team=(enemy,), ai_flags=("Basic",))
    assert guaranteed_line((player,), trainer, 1, False) is None
    faster = replace(player, stats=replace(player.stats, speed=player.stats.speed + 1))
    assert guaranteed_line((faster,), trainer, 1, False, Action(kind="move", slot=0)) is None
    assert guaranteed_line((faster,), trainer, 1, True) == (Action(kind="move", slot=1),)
    slower = replace(player, stats=replace(player.stats, speed=player.stats.speed - 1))
    assert guaranteed_line((slower,), trainer, 1, False) is None


def test_demo_stay_in_does_not_extend_to_modified_or_imported_teams():
    """Restrict the practice switching rule to the exact built-in opponent."""
    from platinum.replacements import matchup_problems

    scenario = SCENARIOS[-1]
    trainer = scenario.trainer(8)
    assert not matchup_problems(scenario.team, trainer)
    assert matchup_problems(scenario.team, replace(trainer, provenance="imported"))
    assert matchup_problems(scenario.team, replace(trainer, team=trainer.team[::-1]))


def test_heracross_scoring_uses_target_not_first_turn():
    """Hold the turn constant while changing targets, then repeat later in battle."""
    from platinum.domain import Battle
    from platinum.engine import ai_event

    demo = SCENARIOS[-1]
    heracross = replace(demo.opponents[3], moves=demo.opponents[3].moves[:3])
    trainer = replace(demo.trainer(8), team=(heracross,))
    for target, attack in [(demo.team[5], "megahorn"), (demo.team[3], "strength")]:
        for turn in (0, 4):
            state = Battle(player=(target,), opponent=(heracross,), turn=turn)
            event = ai_event(state, trainer)
            assert event["options"] == {attack: 0.5, "leer": 0.5}
            assert event["scores"][attack] == event["scores"]["leer"] == [100]


def test_iron_defense_adds_two_and_caps_at_six():
    """Check Iron Defense both below and just short of the stage ceiling."""
    from platinum.domain import Action, Battle
    from platinum.engine import step
    from platinum.stress import TurnDraws

    demo = SCENARIOS[4]
    for initial, expected in [(0, 2), (5, 6)]:
        shieldon = demo.opponents[1]
        shieldon = replace(shieldon, stages=replace(shieldon.stages, defense=initial))
        state = Battle(player=(shieldon,), opponent=(demo.opponents[0],))
        after, _ = step(
            state, Action(kind="move", slot=3), Action(kind="move", slot=0), TurnDraws(0)
        )
        assert after.player[0].stages.defense == expected
