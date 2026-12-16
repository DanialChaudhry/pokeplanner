import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from platinum.api import create_app
from platinum.domain import Run, replace
from platinum.storage import Base, Repository


@pytest.fixture
def client():
    """Serve a fresh run library backed by an in-memory database."""
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    with TestClient(create_app(Repository(engine), ())) as http:
        yield http
    engine.dispose()


def save(client, run):
    """Submit a revision through HTTP and surface any validation failure."""
    response = client.put(f"/api/v1/runs/{run.id}", json=run.model_dump(mode="json"))
    assert response.status_code == 200, response.text


def test_browse_latest_only_and_stable_cursor(client, player):
    """Check that new revisions do not duplicate runs across library pages."""
    assert client.get("/api/v1/runs").json() == {"items": [], "next_after": None}
    for name in ("charlie", "alpha", "bravo"):
        save(client, Run(id=name, roster=(player,)))
    updated = Run(
        id="alpha",
        revision=2,
        reviewed=True,
        level_cap=20,
        roster=(replace(player, location="dead", hp=0),),
    )
    save(client, updated)
    first = client.get("/api/v1/runs?limit=2").json()
    assert [r["id"] for r in first["items"]] == ["alpha", "bravo"]
    alpha = first["items"][0]
    assert alpha["revision"] == 2 and alpha["reviewed"]
    assert alpha["roster_counts"] == {"party": 0, "box": 0, "dead": 1, "unreviewed": 0}
    assert alpha["saved_at"].endswith("+00:00")
    assert "roster" not in alpha  # Bounded summaries, not full saved payloads.
    final = client.get("/api/v1/runs", params={"limit": 2, "after": first["next_after"]}).json()
    assert [r["id"] for r in final["items"]] == ["charlie"]
    assert final["next_after"] is None


def test_history_snapshots_and_conflict_recovery(client, player):
    """Inspect history and recover a stale edit without undoing a recorded death."""
    original = Run(id="run", roster=(player,))
    save(client, original)
    save(client, replace(original, revision=2, reviewed=True))
    dead = replace(
        original, revision=3, reviewed=True, roster=(replace(player, location="dead", hp=0),)
    )
    save(client, dead)
    page = client.get("/api/v1/runs/run/revisions?limit=2").json()
    assert [r["revision"] for r in page["items"]] == [3, 2]
    page = client.get("/api/v1/runs/run/revisions", params={"before": page["next_before"]}).json()
    assert [r["revision"] for r in page["items"]] == [1]
    assert page["next_before"] is None
    assert client.get("/api/v1/runs/run/revisions/1").json() == original.model_dump(mode="json")
    stale = client.put(
        "/api/v1/runs/run", json=replace(original, revision=3).model_dump(mode="json")
    )
    assert stale.status_code == 409
    current = client.get("/api/v1/runs/run").json()
    assert current == dead.model_dump(mode="json")
    # Historical access must not weaken permanent-death protection on new revisions.
    revival = client.put(
        "/api/v1/runs/run", json=replace(original, revision=4).model_dump(mode="json")
    )
    assert revival.status_code == 422
    assert revival.json()["problems"][0]["code"] == "PERMANENT_DEATH"
    assert client.get("/api/v1/runs/run/revisions/4").status_code == 404


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/runs?limit=101",
        "/api/v1/runs?limit=0",
        "/api/v1/runs?after=bad%20id",
        "/api/v1/runs/a/revisions?before=0",
    ],
)
def test_invalid_pagination(client, path):
    """Reject pagination parameters outside the API limits."""
    assert client.get(path).status_code == 422


def test_missing_history(client):
    """Distinguish an unknown run from an exhausted page of revisions."""
    assert client.get("/api/v1/runs/missing/revisions").status_code == 404
    assert client.get("/api/v1/runs/missing/revisions/1").status_code == 404
