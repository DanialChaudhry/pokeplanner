from copy import deepcopy

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.pool import StaticPool
from test_raw_save import synthetic_save

from platinum.api import create_app
from platinum.domain import AnalysisError, Pokemon, Run, replace
from platinum.raw_save import extract_save
from platinum.save_review import SaveReview, metadata, prepare_draft, reviewed_run
from platinum.storage import Base, Repository, SaveImport


@pytest.fixture
def client_repo(trainer):
    """Share an isolated repository between HTTP review and persistence assertions."""
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    repo = Repository(engine)
    with TestClient(create_app(repo, (trainer,))) as client:
        yield client, repo
    engine.dispose()


def review_payload(draft, run_id="imported"):
    """Include the party member and explicitly exclude the boxed record."""
    first, second = draft["review_records"]
    pokemon = {**first["suggested"], "location": "party", "nickname": "Pip"}
    return {
        "run_id": run_id,
        "acknowledge_experimental": True,
        "decisions": [
            {"record_id": first["record_id"], "pokemon": pokemon},
            {
                "record_id": second["record_id"],
                "exclusion_reason": "Box record needs later verification",
            },
        ],
    }


def test_suggestions_preserve_unknowns_and_source():
    """Keep extracted values intact while flagging fields requiring a decision."""
    extracted = extract_save(synthetic_save())
    original = deepcopy(extracted)
    draft = prepare_draft(extracted)
    assert extracted == original
    first, boxed = draft["review_records"]
    assert first["suggested"]["ability"] == "torrent"
    assert first["suggested"]["moves"] == [{"move": "water-gun", "pp": 25}]
    assert first["unresolved_fields"] == ["location"]
    assert boxed["suggested"]["location"] == "unreviewed"
    assert boxed["suggested"]["stats"] is None
    assert set(boxed["unresolved_fields"]) == {"hp", "level", "stats", "status", "location"}
    assert draft["analysis_allowed"] is False
    assert {m["numeric_id"] for m in metadata()["moves"]} >= {55, 33, 150}


def test_boxed_derivation_is_explicit_and_never_infers_health():
    """Derive maximum stats only when requested and leave current HP unresolved."""
    extracted = extract_save(synthetic_save())
    draft = prepare_draft(extracted, derive_boxed_stats=True)
    boxed = draft["review_records"][1]
    assert boxed["suggested"]["level"] == 10
    assert boxed["suggested"]["stats"]["hp"] > 0
    assert boxed["suggested"]["hp"] is None
    assert boxed["suggested"]["status"] is None
    assert boxed["derivation"]["method"].startswith("Gen IV EXP growth")


def include_boxed_payload(draft, *, global_opt_in=False):
    """Include the boxed member using either per-record or draft-wide stat derivation."""
    payload = review_payload(draft)
    boxed = draft["review_records"][1]
    derived = boxed["derived_suggestions"]
    payload["derive_boxed_stats"] = global_opt_in
    payload["decisions"][1] = {
        "record_id": boxed["record_id"],
        "use_derived_stats": not global_opt_in,
        "pokemon": {
            **boxed["suggested"],
            "level": derived["level"],
            "stats": derived["stats"],
            "hp": 3,
            "status": "poison",
            "location": "box",
        },
    }
    return deepcopy(payload)


@pytest.mark.parametrize("global_opt_in", [False, True])
def test_real_http_boxed_review_acceptance_persistence_and_replay(client_repo, global_opt_in):
    """Verify the stored provenance for both ways to accept boxed stat suggestions."""
    client, repo = client_repo
    response = client.post(
        "/api/v1/imports/saves",
        content=synthetic_save(),
        headers={"Content-Type": "application/octet-stream"},
    )
    assert response.status_code == 200, response.text
    draft = response.json()
    boxed = draft["review_records"][1]
    assert boxed["suggested"]["level"] is None and boxed["suggested"]["stats"] is None
    assert boxed["derived_suggestions"]["level"] == 10
    assert draft["records"][1]["hp"] is None and draft["records"][1]["status_bits"] is None
    payload = include_boxed_payload(draft, global_opt_in=global_opt_in)
    path = f"/api/v1/imports/saves/{draft['draft_id']}/review"
    response = client.post(path, json=payload)
    assert response.status_code == 200, response.text
    run = response.json()["run"]
    boxed_mon = run["roster"][1]
    assert boxed_mon["hp"] == 3 and boxed_mon["status"] == "poison"
    assert boxed_mon["provenance"].endswith(
        ":boxed-gen4-stats-v1@c248fb3f8cc9934ded800e489567c5c0eeee92eb"
    )
    assert boxed_mon["ivs"] == draft["records"][1]["ivs"]
    assert client.get("/api/v1/runs/imported").json() == run
    persisted = client.get(f"/api/v1/imports/saves/{draft['draft_id']}").json()
    assert persisted["review"]["decisions"][1]["pokemon"]["hp"] == 3
    assert persisted["records"][1]["hp"] is None
    assert persisted["review_records"][1]["derived_suggestions"] == boxed["derived_suggestions"]
    assert client.post(path, json=payload).status_code == 409


@pytest.mark.parametrize(
    "change,code",
    [
        ("stats", "BOXED_DERIVATION_MISMATCH"),
        ("level", "BOXED_DERIVATION_MISMATCH"),
        ("ivs", "SOURCE_IDENTITY_MISMATCH"),
        ("experience", "SOURCE_IDENTITY_MISMATCH"),
        ("nature", "SOURCE_IDENTITY_MISMATCH"),
        ("form", "SOURCE_IDENTITY_MISMATCH"),
    ],
)
def test_boxed_review_rejects_tampering_and_preserves_draft(client_repo, change, code):
    """Allow a corrected retry after rejecting edits to derived values."""
    client, repo = client_repo
    draft = prepare_draft(extract_save(synthetic_save()))
    id_ = repo.save_import(draft)
    payload = include_boxed_payload(draft)
    mon = payload["decisions"][1]["pokemon"]
    if change == "stats":
        mon["stats"]["attack"] += 1
    elif change == "ivs":
        mon["ivs"][0] += 1
    else:
        mon[change] += 1
    response = client.post(f"/api/v1/imports/saves/{id_}/review", json=payload)
    assert response.status_code == 422, response.text
    assert response.json()["problems"][0]["code"] == code
    assert repo.get_import(id_)["reviewed_run_id"] is None
    assert client.get("/api/v1/runs").json()["items"] == []


@pytest.mark.parametrize(
    "source_changes",
    [
        {"species_id": 25},
        {"form": 1},
        {"egg": True},
        {"experience": -1},
        {"experience": 1059861},
        {"ivs": [32, 0, 0, 0, 0, 0]},
        {"evs": [255, 255, 1, 0, 0, 0]},
        {"nature": 25},
    ],
)
def test_unknown_or_invalid_boxed_derivation_stays_unresolved(source_changes):
    """Leave boxed stats unresolved when reference data or input values are invalid."""
    extracted = extract_save(synthetic_save())
    extracted["records"][1].update(source_changes)
    original = deepcopy(extracted)
    draft = prepare_draft(extracted, derive_boxed_stats=True)
    boxed = draft["review_records"][1]
    assert extracted == original
    assert boxed["derived_suggestions"] is None
    assert boxed["suggested"]["level"] is None and boxed["suggested"]["stats"] is None
    assert boxed["suggested"]["hp"] is None and boxed["suggested"]["status"] is None
    assert {"level", "stats", "hp", "status", "location"} <= set(boxed["unresolved_fields"])


def test_suggestion_edits_do_not_mutate_source_identity():
    """Keep the source record independent of changes to the review form."""
    extracted = extract_save(synthetic_save())
    original = deepcopy(extracted)
    draft = prepare_draft(extracted)
    boxed = draft["review_records"][1]
    boxed["suggested"]["ivs"][0] = 31
    boxed["derived_suggestions"]["evidence"]["inputs"]["evs"][0] = 255
    assert extracted == original


def test_accept_derived_unavailable_record_fails_and_exclusion_has_no_opt_in():
    """Reject unsupported derivation requests and contradictory exclusions."""
    draft = prepare_draft(extract_save(synthetic_save()))
    payload = include_boxed_payload(draft)
    draft["records"][1]["form"] = 1
    payload["decisions"][1]["pokemon"]["form"] = 1
    with pytest.raises(AnalysisError, match="No verified boxed derivation"):
        reviewed_run(draft, SaveReview.model_validate(payload))
    payload = review_payload(draft)
    payload["decisions"][1]["use_derived_stats"] = True
    with pytest.raises(ValueError, match="Excluded records"):
        SaveReview.model_validate(payload)


def test_unknown_numeric_ids_never_become_neutral():
    """Preserve unknown numeric identifiers as unresolved review items."""
    extracted = extract_save(synthetic_save())
    record = extracted["records"][0]
    record.update(ability_id=26, held_item_id=234, status_bits=8, species_id=25)
    record["moves"] = [{"move_id": 85, "pp": 5, "pp_ups": 0}]
    row = prepare_draft(extracted)["review_records"][0]
    mon = row["suggested"]
    assert mon["ability"] == "ability-26" and mon["held_item"] == "item-234"
    assert mon["moves"][0]["move"] == "move-85"
    assert mon["status"] is None and mon["types"] is None
    assert "Unmapped" in row["warnings"][1]


def test_upload_review_persistence_and_replay(client_repo):
    """Follow an uploaded save through review and retrieval of its stored decisions."""
    client, repo = client_repo
    response = client.post(
        "/api/v1/imports/saves",
        content=synthetic_save(),
        headers={"Content-Type": "application/octet-stream"},
    )
    assert response.status_code == 200, response.text
    draft = response.json()
    id_ = draft["draft_id"]
    assert client.get("/api/v1/runs").json()["items"] == []
    assert client.get(f"/api/v1/imports/saves/{id_}").json()["records"] == draft["records"]
    payload = review_payload(draft)
    response = client.post(f"/api/v1/imports/saves/{id_}/review", json=payload)
    assert response.status_code == 200, response.text
    run = response.json()["run"]
    assert run["reviewed"] and run["revision"] == 1
    assert run["roster"][0]["provenance"].startswith("raw-pt-coherent-v1:" + draft["source_hash"])
    assert client.get("/api/v1/runs/imported").json() == run
    assert response.json()["support_problems"] == []
    analysis = client.post(
        "/api/v1/battles/simulate",
        json={
            "player": run["roster"],
            "trainer_id": "synthetic-1",
            "budget": {"trials": 4},
        },
    )
    assert analysis.status_code == 200, analysis.text
    assert client.get("/api/v1/analyses/" + analysis.json()["analysis_id"]).status_code == 200
    saved = client.get(f"/api/v1/imports/saves/{id_}").json()
    assert (
        saved["review"]["decisions"][1]["exclusion_reason"]
        == payload["decisions"][1]["exclusion_reason"]
    )
    assert saved["reviewed_run_id"] == "imported"
    assert client.post(f"/api/v1/imports/saves/{id_}/review", json=payload).status_code == 409
    with repo.engine.connect() as connection:
        assert isinstance(connection.scalar(select(SaveImport.payload)), dict)


@pytest.mark.parametrize(
    "change", ["missing", "duplicate", "unknown", "identity", "unreviewed", "acknowledgment"]
)
def test_incomplete_review_cannot_create_run(client_repo, change):
    """Require one explicit decision per source record before writing a run."""
    client, repo = client_repo
    draft = prepare_draft(extract_save(synthetic_save()))
    id_ = repo.save_import(draft)
    payload = review_payload(draft)
    if change == "missing":
        payload["decisions"].pop()
    elif change == "duplicate":
        payload["decisions"].append(payload["decisions"][0])
    elif change == "unknown":
        payload["decisions"][1]["record_id"] = "unknown"
    elif change == "identity":
        payload["decisions"][0]["pokemon"]["species_id"] = 390
    elif change == "unreviewed":
        payload["decisions"][0]["pokemon"]["location"] = "unreviewed"
    else:
        payload["acknowledge_experimental"] = False
    response = client.post(f"/api/v1/imports/saves/{id_}/review", json=payload)
    assert response.status_code == 422, response.text
    assert client.get("/api/v1/runs").json()["items"] == []
    assert repo.get_import(id_)["reviewed_run_id"] is None


def test_egg_must_be_excluded_and_not_all_can_be_excluded():
    """Reject eggs in the roster and reviews that exclude every record."""
    draft = prepare_draft(extract_save(synthetic_save()))
    draft["records"][0]["egg"] = True
    payload = review_payload(draft)
    with pytest.raises(AnalysisError, match="eggs"):
        reviewed_run(draft, SaveReview.model_validate(payload))
    payload["decisions"][0] = {"record_id": draft["records"][0]["id"], "exclusion_reason": "Egg"}
    with pytest.raises(AnalysisError, match="at least one"):
        reviewed_run(draft, SaveReview.model_validate(payload))


def test_conflict_does_not_consume_draft_or_overwrite_dead_run(client_repo):
    """Leave both the existing run and the new draft intact after an ID collision."""
    client, repo = client_repo
    draft = prepare_draft(extract_save(synthetic_save()))
    payload = review_payload(draft)
    mon = Pokemon.model_validate(payload["decisions"][0]["pokemon"])
    original = Run(id="imported", reviewed=True, roster=(replace(mon, hp=0, location="dead"),))
    repo.save_run(original)
    id_ = repo.save_import(draft)
    response = client.post(f"/api/v1/imports/saves/{id_}/review", json=payload)
    assert response.status_code == 409
    assert repo.get_import(id_)["reviewed_run_id"] is None
    assert repo.get_run("imported") == original
    payload["run_id"] = "new-run"
    assert client.post(f"/api/v1/imports/saves/{id_}/review", json=payload).status_code == 200
    # Exercise the transactional claim independently of the HTTP precheck.
    with pytest.raises(AnalysisError, match="already reviewed"):
        repo.commit_import(id_, replace(original, id="replay"), payload)
    with pytest.raises(AnalysisError, match="not found"):
        repo.get_run("replay")


def test_reviewed_unsupported_member_is_stored_but_reported(client_repo):
    """Allow roster bookkeeping while reporting unsupported battle mechanics."""
    client, repo = client_repo
    draft = prepare_draft(extract_save(synthetic_save()))
    id_ = repo.save_import(draft)
    payload = review_payload(draft)
    payload["decisions"][0]["pokemon"]["held_item"] = "item-234"
    response = client.post(f"/api/v1/imports/saves/{id_}/review", json=payload)
    assert response.status_code == 200
    assert response.json()["support_problems"][0]["code"] == "UNSUPPORTED_ITEM"
    assert client.get("/api/v1/metadata").status_code == 200
