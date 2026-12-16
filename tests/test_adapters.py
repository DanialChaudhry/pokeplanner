import hashlib
import json

import pytest
from fastapi.testclient import TestClient
from hypothesis import given
from hypothesis import strategies as st
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from platinum.api import create_app
from platinum.domain import AnalysisError, Run, replace
from platinum.importers import decode_json, import_trainers
from platinum.saves import RAW_SIZE, SaveDraft, inspect_save, parse_with_adapter
from platinum.storage import Base, Repository


@pytest.fixture
def repository():
    """Share one in-memory database across the test client and its worker threads."""
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    yield Repository(engine)
    engine.dispose()


def test_http_roundtrip(player, trainer, repository):
    """Exercise the HTTP boundary from a submitted battle to a stored result."""
    client = TestClient(create_app(repository, (trainer,)))
    assert client.get("/api/v1/ready").json()["database"] is True
    assert client.get("/api/v1/trainers?supported_only=true").json()[0]["id"] == trainer.id
    run = Run(id="test", reviewed=True, roster=(player,))
    assert client.put("/api/v1/runs/test", json=run.model_dump(mode="json")).status_code == 200
    assert client.put("/api/v1/runs/test", json=run.model_dump(mode="json")).status_code == 409
    assert client.get("/api/v1/runs/test").json()["reviewed"] is True
    payload = {"player": [player.model_dump(mode="json")], "trainer_id": trainer.id}
    assert client.post("/api/v1/trainer-actions/score", json=payload).status_code == 200
    assert client.post("/api/v1/player-actions/recommend", json=payload).status_code == 200
    result = client.post("/api/v1/battles/simulate", json={**payload, "budget": {"trials": 3}})
    assert result.status_code == 200, result.text
    saved = client.get("/api/v1/analyses/" + result.json()["analysis_id"])
    assert saved.json()["result"]["input_hash"] == result.json()["input_hash"]
    assert (
        client.post(
            "/api/v1/teams/recommend",
            json={"run_id": "test", "trainer_id": trainer.id, "budget": {"trials": 2}},
        ).status_code
        == 200
    )
    assert client.get("/api/v1/trainers/missing").status_code == 404
    assert client.get("/openapi.json").status_code == 200


def test_api_rejects_unsupported_and_oversize(player, trainer, repository):
    """Check separate error paths for unsupported mechanics and oversized requests."""
    client = TestClient(create_app(repository, (trainer,)))
    bad = replace(player, held_item="leftovers")
    response = client.post(
        "/api/v1/battles/simulate",
        json={"player": [bad.model_dump(mode="json")], "trainer_id": trainer.id},
    )
    assert response.status_code == 422
    assert response.json()["problems"][0]["code"] == "UNSUPPORTED_ITEM"
    assert (
        client.post("/api/v1/imports/saves", content=b"x" * (2 * 1024 * 1024 + 1)).status_code
        == 413
    )
    assert client.post("/api/v1/imports/saves", content=b"bad").status_code == 422


def test_permanent_deaths_and_snapshot_history(player, repository):
    """Preserve the original snapshot while enforcing permanent deaths on later edits."""
    run = Run(id="test", reviewed=True, roster=(player,))
    repository.save_run(run)
    dead = replace(player, location="dead", hp=0)
    repository.save_run(replace(run, revision=2, roster=(dead,)))
    with pytest.raises(AnalysisError, match="Dead Pokemon"):
        repository.save_run(replace(run, revision=3))
    assert repository.get_run(run.id).revision == 2


def synthetic_dataset():
    """Build an editable trainer export for import and provenance checks."""
    return {
        "trainers": [
            {
                "rom_id": 900,
                "trainer_name": "Synthetic",
                "double_battle": False,
                "battle_type": "Singles",
                "items": [],
                "ai_flags": ["Basic"],
                "pokemon": [
                    {
                        "species_id": 396,
                        "level": 7,
                        "hp": 25,
                        "atk": 12,
                        "def": 10,
                        "spa": 10,
                        "spd": 10,
                        "spe": 12,
                        "ability": "Keen Eye",
                        "moves": ["Tackle"],
                    }
                ],
            }
        ]
    }


def test_import_provenance_and_support():
    """Distinguish a traceable trainer import from a team the engine can simulate."""
    data = synthetic_dataset()
    raw = json.dumps(data).encode()
    trainers, report = import_trainers(raw)
    assert report["supported"] == 1
    assert trainers[0].provenance == "sha256:" + hashlib.sha256(raw).hexdigest()
    data["trainers"][0]["pokemon"][0]["moves"] = ["Unknown"]
    trainers, report = import_trainers(json.dumps(data).encode())
    assert not trainers
    assert report["supported"] == 0
    assert report["trainers"][0]["problems"]


def test_import_duplicate_ids_reported():
    """Report repeated trainer IDs instead of silently overwriting the first record."""
    data = synthetic_dataset()
    data["trainers"].append(data["trainers"][0])
    trainers, report = import_trainers(json.dumps(data).encode())
    assert len(trainers) == 1
    assert report["row_count"] == 2
    assert report["trainers"][1]["supported"] is False


@given(st.binary(max_size=3000))
def test_untrusted_json_never_crashes(raw):
    """Exercise the import boundary with arbitrary bytes and expect controlled failures."""
    try:
        import_trainers(raw)
    except AnalysisError:
        return


def test_deep_json_rejected():
    """Bound nesting even when a JSON payload fits within the byte limit."""
    with pytest.raises(AnalysisError):
        decode_json(b"[" * 2000 + b"]" * 2000)


@given(st.binary(max_size=3000))
def test_save_size_boundary(raw):
    """Exercise the raw save size check with generated inputs."""
    with pytest.raises(AnalysisError):
        inspect_save(raw)


def test_save_inspection_does_not_claim_import():
    """Keep block inspection separate from extracting a playable roster."""
    result = inspect_save(bytes(RAW_SIZE))
    assert result["analysis_allowed"] is False
    assert result["draft"] is None
    assert not any(b["crc_valid"] for b in result["blocks"])


def test_external_save_boundary_requires_review(player):
    """Require explicit review even when a parser supplies a valid roster."""
    raw = bytes(RAW_SIZE)

    class FakeParser:
        def parse(self, raw):
            """Return a synthetic draft tied to the supplied bytes for adapter validation."""
            return SaveDraft(
                run=Run(id="draft", roster=(player,)),
                parser="synthetic-test-parser",
                source_hash=hashlib.sha256(raw).hexdigest(),
                warnings=("Review required",),
            )

    draft = parse_with_adapter(raw, FakeParser())
    assert not draft.run.reviewed


def test_migration_roundtrip(tmp_path, monkeypatch):
    """Exercise schema upgrades and rollback on a disposable database."""
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import inspect

    url = f"sqlite:///{tmp_path / 'test.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    config = Config("alembic.ini")
    command.upgrade(config, "head")
    engine = create_engine(url)
    assert "run_snapshots" in inspect(engine).get_table_names()
    assert "save_imports" in inspect(engine).get_table_names()
    command.check(config)
    command.downgrade(config, "base")
    assert "run_snapshots" not in inspect(engine).get_table_names()
    assert "save_imports" not in inspect(engine).get_table_names()
    engine.dispose()


def test_encounters_inherit_run_rule_and_accept_a_temporary_override(player, trainer, repository):
    """Check that a per-request reroll choice leaves the saved rule intact."""
    run = Run(id="reviewed", reviewed=True, roster=(player,), duplicate_clause=True)
    repository.save_run(run)
    slot = {"probability": 1, "pokemon": replace(player, id="wild").model_dump(mode="json")}
    request = {
        "run_id": run.id,
        "trainer_id": trainer.id,
        "routes": [{"id": "lake", "method": "walk", "time": "day", "slots": [slot]}],
        "budget": {"trials": 2, "team_size": 1},
    }
    with TestClient(create_app(repository, (trainer,))) as client:
        endpoint = "/api/v1/encounters/evaluate"
        inherited = client.post(endpoint, json=request).json()
        temporary = client.post(endpoint, json={**request, "duplicate_clause": False}).json()
    assert inherited["routes"][0]["eligible_probability_mass"] == 0
    assert temporary["routes"][0]["eligible_probability_mass"] == 1
    assert repository.get_run(run.id).duplicate_clause


def test_practice_replays_match_persisted_trials(repository):
    """Compare regenerated battle outcomes with the recorded trial results."""
    with TestClient(create_app(repository, ())) as client:
        assert len(client.get("/api/v1/demos").json()) == 9
        rows = client.post("/api/v1/demos/1").json()
        assert {row["lead"] for row in rows} == {"buizel", "ponyta"}
        assert all("guarantees" in row for row in rows)
        for row in rows:
            base = f"/api/v1/analyses/{row['analysis_id']}/trials"
            for label, index in row["example_trials"].items():
                replay = client.get(f"{base}/{index}").json()
                first_player_action = next(
                    event for event in replay["events"] if event.get("side") == "player"
                )
                if row["move"].startswith("Lead with"):
                    assert first_player_action["pokemon"] == row["lead"]
                else:
                    assert first_player_action["move"] == row["move"]
                assert replay["outcome"] == ("wipe" if label == "wipe" else "win")
                assert {event["turn"] for event in replay["events"]} == set(
                    range(1, replay["turns"] + 1)
                )
            assert client.get(f"{base}/64").status_code == 404


def test_custom_demo_replay(repository):
    """Verify that replay uses the player's chosen lead and opening move."""
    with TestClient(create_app(repository, ())) as client:
        demo = client.get("/api/v1/demos").json()[1]
        lead = demo["player"][1]
        url = "/api/v1/demos/1/plan"
        assert client.post(url, json={"lead": "unknown", "move": 0}).status_code >= 400
        row = client.post(url, json={"lead": lead["id"], "move": 0}).json()[0]
        assert row["lead"] == lead["id"]
        replay = client.get(f"/api/v1/analyses/{row['analysis_id']}/trials/0").json()
        assert replay["player"][0]["id"] == lead["id"]


def test_worst_roll_replays(repository):
    """Distinguish a winning replay from a plan that covers every possible reply."""
    with TestClient(create_app(repository, ())) as client:
        row = next(r for r in client.post("/api/v1/demos/0").json() if r["move"] == "water-gun")
        url = f"/api/v1/analyses/{row['analysis_id']}/trials/0"
        original = client.get(url).json()
        for mode, expected in (("crits", "win"), ("no-crits", "win")):
            replay = client.get(url, params={"mode": mode}).json()
            assert replay["recommendation"] == "water-gun"
            assert replay["outcome"] == expected
            # Both replays win, but only the no-crit plan survives every modeled reply.
            assert replay["guaranteed"] == (mode == "no-crits")
            assert any(
                e["event"] == "ai_choices" and len(e["options"]) > 1 for e in replay["events"]
            )
            hits = [e for e in replay["events"] if e["event"] == "damage"]
            assert hits
            for e in hits:
                enemy = e["pokemon"] == "ponyta"
                assert e["critical"] == (enemy and mode == "crits")
                assert e["roll"] == (100 if enemy else 85)
        assert client.get(url).json() == original
