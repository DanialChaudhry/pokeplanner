import pytest

from platinum.domain import AnalysisError, Run, replace
from platinum.planning import SearchBudget, campaign, death_counterfactual, recommend_teams
from platinum.simulation import Budget, simulate, trial_seed, wilson


def test_simulation_reproducible(player, trainer):
    """Compare repeated runs with identical inputs while allowing runtime to vary."""
    first = simulate((player,), trainer, Budget(trials=30, seed=4))
    second = simulate((player,), trainer, Budget(trials=30, seed=4))
    first.pop("runtime_seconds")
    second.pop("runtime_seconds")
    assert first == second
    assert first["win_probability"] == 1
    assert first["expected_deaths"] == 0
    assert first["ci95"]["win"][0] < 1
    assert first["survival"][player.id]["probability"] == 1


def test_no_false_probabilities_on_timeout(player, trainer):
    """Reject a trial that ends before the battle reaches a decision."""
    with pytest.raises(AnalysisError, match="Turn limit"):
        simulate((player,), trainer, Budget(trials=20, max_turns=1))


def test_seed_streams_and_wilson():
    """Check for seed collisions and verify confidence bounds at both extremes."""
    assert len({trial_seed(1, i) for i in range(1000)}) == 1000
    assert wilson(0, 100)[1] == pytest.approx(0.0369935, rel=1e-5)
    assert wilson(100, 100)[0] == pytest.approx(0.9630065, rel=1e-5)
    with pytest.raises(ValueError):
        wilson(2, 1)


def test_teams_exclude_dead_and_overlevel(player, trainer):
    """Keep unavailable members out of the team search before it spends its budget."""
    dead = replace(player, id="dead", hp=0, location="dead")
    high = replace(player, id="high", level=20)
    run = Run(id="test", reviewed=True, roster=(dead, high, player), level_cap=10)
    result = recommend_teams(run, trainer, SearchBudget(trials=4))
    assert result["recommended"]["team"] == [player.id]
    assert result["recommended"]["lead"] == player.id


def test_review_gate(player, trainer):
    """Require a confirmed roster before recommending a lineup."""
    with pytest.raises(AnalysisError, match="Confirm"):
        recommend_teams(Run(id="draft", roster=(player,)), trainer, SearchBudget())


def test_campaign_does_not_multiply_probabilities(player, trainer):
    """Keep independent forecasts separate from the odds of surviving a sequence."""
    run = Run(id="test", reviewed=True, roster=(player,))
    result = campaign(run, (trainer, trainer), SearchBudget(trials=2))
    assert result["joint_campaign_probability"] is None
    assert len(result["battles"]) == 2
    result = death_counterfactual(run, player.id, trainer, SearchBudget(trials=2))
    assert result["unavailable"] == {"no_eligible_team": True}


def test_consecutive_campaign_carries_only_survivors(player, trainer, monkeypatch):
    """Verify attrition within each path and a fresh starting party for the next trial."""
    from platinum.domain import Battle, Stages

    reserve = replace(player, id="reserve")
    run = Run(id="path", reviewed=True, roster=(player, reserve))
    calls = []

    def fight(team, opponent, seed):
        """Script a costly win followed by a wipe to expose what carries between fights."""
        calls.append(team)
        if len(team) == 2:
            survivor = replace(
                reserve,
                hp=4,
                stages=Stages(attack=-2),
                moves=(replace(reserve.moves[0], pp=0),),
            )
            remaining = (replace(player, hp=0), survivor)
            return Battle(player=remaining, opponent=opponent.team), [], "win"
        return Battle(player=(replace(team[0], hp=0),), opponent=opponent.team), [], "wipe"

    monkeypatch.setattr("platinum.planning.run_battle", fight)
    result = campaign(run, (trainer,) * 3, SearchBudget(trials=2), consecutive=True)
    assert [row["reached"] for row in result["battles"]] == [2, 2, 0]
    assert result["joint_campaign_probability"] == 0
    assert calls[0] == calls[2] == run.roster
    assert len(calls[1]) == 1
    survivor = calls[1][0]
    assert survivor.id == "reserve" and survivor.hp == 4
    assert survivor.moves[0].pp == 0 and survivor.stages == Stages()
