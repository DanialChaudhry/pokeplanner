import json
import subprocess
import sys
from pathlib import Path

import pytest

from platinum.domain import Action, AnalysisError, Battle, Run, Stages, replace
from platinum.engine import run_battle
from platinum.planning import EncounterSlot, Route, SearchBudget, encounters, recommend_teams
from platinum.policy import rank_player, trainer_scores
from platinum.simulation import Budget, simulate


def test_forced_replacement_does_not_resurrect(player, trainer):
    """Keep the fainted member out of play after a forced replacement."""
    weak = replace(player, hp=1, moves=(player.moves[0],), id="weak")
    reserve = replace(player, id="reserve", location="box")
    # At least one seed causes Quick Attack before the fragile player can move.
    outcomes = [
        run_battle((weak, reserve), trainer, seed, opening=Action(kind="move"))
        for seed in range(10)
    ]
    replacement_runs = [
        (state, trace)
        for state, trace, result in outcomes
        if any(e["event"] == "replacement" for e in trace)
    ]
    assert replacement_runs
    for state, _trace in replacement_runs:
        assert state.player[0].hp == 0
        assert state.active_player == 1


def test_ability_prevents_drop_scoring(player, trainer):
    """Account for defensive abilities when scoring a stat reduction."""
    for ability in ("clear-body", "white-smoke", "hyper-cutter", "soundproof"):
        state = Battle(player=(replace(player, ability=ability),), opponent=trainer.team)
        assert trainer_scores(state, trainer)[1]["score"] == 90


def test_type_immunity_penalized(player, trainer):
    """Penalize a damaging move when the target is immune."""
    state = Battle(player=(replace(player, types=("ghost",)),), opponent=trainer.team)
    assert [r["score"] for r in trainer_scores(state, trainer)] == [90, 100, 90]


def test_actual_wipe_aggregation(player, trainer):
    """Check aggregate survival and loss metrics on a team that always wipes."""
    fragile = replace(
        player,
        hp=1,
        stats=replace(player.stats, speed=1, special_attack=1),
        moves=(player.moves[0],),
        stages=Stages(attack=-6),
    )
    enemy = replace(trainer.team[0], moves=(trainer.team[0].moves[2],))
    result = simulate((fragile,), replace(trainer, team=(enemy,)), Budget(trials=10))
    assert result["wipe_probability"] == 1
    assert result["win_probability"] == 0
    assert result["expected_deaths"] == 1
    assert result["survival"][fragile.id]["probability"] == 0
    assert len(result["failure_paths"]) == 3
    assert sum(row["trials"] for row in result["failure_scenarios"]) == 10
    assert {row["move"] for row in result["failure_scenarios"]} == {"quick-attack"}
    for path in result["failure_paths"]:
        assert int(path["seed_text"]) == path["seed"]


def test_faster_knockout_prevents_retaliation(player, trainer):
    """Assign zero outgoing damage when the opponent always knocks us out first."""
    fragile = replace(player, hp=1, moves=(player.moves[0],))
    enemy = replace(trainer.team[0], hp=1, moves=(trainer.team[0].moves[2],))
    state = Battle(player=(fragile,), opponent=(enemy,))
    action = rank_player(state, replace(trainer, team=(enemy,)))[0]
    assert action["faint_risk"] == pytest.approx(1)
    assert action["immediate_ko_probability"] == pytest.approx(0)
    assert action["expected_damage"] == pytest.approx(0)


def test_bounded_team_search_beats_fragile_baseline(player, trainer):
    """Compare the selected team with a vulnerable starting option."""
    weak = replace(
        player, id="fragile", hp=1, stats=replace(player.stats, speed=1), moves=(player.moves[0],)
    )
    run = Run(id="r", reviewed=True, roster=(weak, player))
    result = recommend_teams(run, trainer, SearchBudget(team_size=1, trials=20, max_candidates=2))
    assert result["recommended"]["team"] == [player.id]
    assert result["candidates_evaluated"] == 2
    assert (
        result["recommended"]["metrics"]["deathless_win_probability"]
        > result["alternatives"][0]["metrics"]["deathless_win_probability"]
    )
    assert result["input"]["run"]["revision"] == 1


def test_encounter_consumption_and_duplicates(player, trainer):
    """Exclude spent encounters and reweight eligible species after rerolls."""
    run = Run(id="r", reviewed=True, roster=(player,), consumed_encounters=("used",))
    candidate = replace(player, id="capture", location="box")
    slots = (EncounterSlot(pokemon=candidate, probability=1),)
    routes = (
        Route(id="used", method="walk", time="day", slots=slots),
        Route(id="open", method="walk", time="day", slots=slots),
    )
    result = encounters(run, routes, trainer, SearchBudget(team_size=1, trials=2), True)
    assert len(result["routes"]) == 1
    assert result["routes"][0]["route"] == "open"
    assert result["routes"][0]["eligible_probability_mass"] == 0
    result = encounters(run, routes, trainer, SearchBudget(team_size=1, trials=2), False)
    assert result["routes"][0]["eligible_probability_mass"] == 1


@pytest.mark.parametrize("changes", [{"held_item": "unknown"}, {"level": 11}])
def test_unsupported_capture_cannot_look_like_zero_improvement(player, trainer, changes):
    """Report unsupported candidates before estimating their marginal value."""
    run = Run(id="r", reviewed=True, roster=(player,), level_cap=10)
    capture = replace(player, id="capture", **changes)
    route = Route(
        id="open", method="walk", time="day", slots=(EncounterSlot(pokemon=capture, probability=1),)
    )
    with pytest.raises(AnalysisError) as exc:
        encounters(run, (route,), trainer, SearchBudget(trials=1))
    assert exc.value.problems[0].code in {"INELIGIBLE_ENCOUNTER", "UNSUPPORTED_ITEM"}


def test_invalid_route_probability(player, trainer):
    """Require each route's encounter weights to sum to one."""
    run = Run(id="r", reviewed=True, roster=(player,))
    route = Route(
        id="route",
        method="walk",
        time="day",
        slots=(EncounterSlot(pokemon=replace(player, id="capture"), probability=0.5),),
    )
    with pytest.raises(AnalysisError, match="sum to one"):
        encounters(run, (route,), trainer, SearchBudget(trials=1))


def test_wall_clock_budget_fails_without_partial_results(player, trainer, monkeypatch):
    """Reject an incomplete simulation when the clock runs out."""
    ticks = iter((0.0, 61.0))
    monkeypatch.setattr("platinum.simulation.perf_counter", lambda: next(ticks))
    with pytest.raises(AnalysisError, match="wall-clock"):
        simulate((player,), trainer, Budget())


@pytest.mark.parametrize("command", ["score", "simulate", "teams"])
def test_cli_examples(command):
    """Exercise the installed command interface with bundled example inputs."""
    result = subprocess.run(
        [sys.executable, "-m", "platinum.cli", command, "examples/battle.json", "--trials", "2"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert isinstance(json.loads(result.stdout), dict)


def test_cli_invalid_input(tmp_path):
    """Check the command's error response for invalid input data."""
    path = tmp_path / "invalid.json"
    path.write_text('{"player": null}')
    result = subprocess.run(
        [sys.executable, "-m", "platinum.cli", "simulate", str(path)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 2
    assert "error" in json.loads(result.stdout)


def test_example_roundtrip():
    """Verify the example data survives serialization and validation."""
    data = json.loads(Path("examples/run.json").read_text())
    run = Run.model_validate(data)
    assert run == Run.model_validate_json(run.model_dump_json())
