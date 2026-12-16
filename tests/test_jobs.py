"""Queue races use barriers; HTTP uses an isolated file database."""

from threading import Event
from time import monotonic, sleep

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from platinum.api import create_app
from platinum.domain import AnalysisError, reject
from platinum.jobs import TERMINAL, JobManager
from platinum.simulation import Budget, simulate
from platinum.storage import Analysis, Base, Repository, database_engine
from platinum.work_control import WorkControl


@pytest.fixture
def repo(tmp_path):
    """Give the worker and test thread separate connections to a temporary database."""
    engine = database_engine(f"sqlite:///{tmp_path / 'jobs.db'}")
    Base.metadata.create_all(engine)
    yield Repository(engine)
    engine.dispose()


def finish(manager, job_id):
    """Wait up to three seconds for a job to reach a terminal state."""
    deadline = monotonic() + 3
    while monotonic() < deadline:
        result = manager.get(job_id)
        with manager.lock:
            drained = job_id not in manager.pending
        if result.status in TERMINAL and drained:
            return result
        sleep(0.005)
    pytest.fail("Job failed to settle")


def count(repo):
    """Count committed analyses independently of the queue's job status."""
    with Session(repo.engine) as session:
        return session.scalar(select(func.count()).select_from(Analysis))


def test_cancelled_queue_still_bounded_and_never_runs(repo):
    """Keep cancelled queue entries bounded while the only worker is occupied."""
    manager = JobManager(repo, capacity=2)
    entered, release, queued_called = Event(), Event(), Event()

    def running(control):
        """Hold the worker until the test has cancelled both pending jobs."""
        entered.set()
        assert release.wait(3)
        control.check()
        return {"ok": True}

    try:
        # Hold the only worker so the second job stays queued through cancellation.
        first = manager.submit({}, 1, running)
        assert entered.wait(3)
        second = manager.submit({}, 1, lambda c: queued_called.set() or {})
        assert manager.cancel(second.id).status == "cancelled"
        with pytest.raises(AnalysisError, match="queue is full"):
            manager.submit({}, 1, lambda c: {})
        assert manager.cancel(first.id).status == "cancelling"
        release.set()
        assert finish(manager, first.id).status == "cancelled"
        assert finish(manager, second.id).status == "cancelled"
        assert not queued_called.is_set()
        assert count(repo) == 0
    finally:
        release.set()
        manager.close()


def test_completion_progress_failure_eviction_and_shutdown(repo):
    """Exercise job retention, failure reporting and shutdown with a small queue."""
    manager = JobManager(repo, retained=1)

    def work(control):
        """Report full progress before returning a small result for persistence."""
        control.report(2, 2)
        return {"answer": 42}

    first = manager.submit({"seed": 4}, 2, work)
    result = finish(manager, first.id)
    assert result.status == "succeeded" and result.progress.completed == 2
    assert repo.get_analysis(result.analysis_id)["result"] == {"answer": 42}
    assert manager.cancel(first.id) == result

    def fail(control):
        """Raise a domain error to exercise the failed job response."""
        raise reject("UNSUPPORTED", "Unsupported test case")

    second = manager.submit({}, 1, fail)
    assert finish(manager, second.id).problems[0].code == "UNSUPPORTED"
    with pytest.raises(AnalysisError, match="expire"):
        manager.get(first.id)
    assert count(repo) == 1
    manager.close()
    with pytest.raises(AnalysisError, match="shutting down"):
        manager.submit({}, 1, work)


def test_progress_does_not_change_randomness_and_cancel_discards(player, trainer):
    """Verify that progress callbacks preserve seeded results and respect cancellation."""
    updates = []
    baseline = simulate((player,), trainer, Budget(trials=4, seed=12))
    actual = simulate(
        (player,),
        trainer,
        Budget(trials=4, seed=12),
        control=WorkControl(lambda done, total: updates.append((done, total))),
    )
    baseline.pop("runtime_seconds")
    actual.pop("runtime_seconds")
    assert actual == baseline
    assert updates == [(i, 4) for i in range(5)]
    control = WorkControl()
    control.progress = lambda done, total: control.cancelled.set() if done == 2 else None
    with pytest.raises(AnalysisError, match="cancelled"):
        simulate((player,), trainer, Budget(trials=4), control=control)


def test_http_job_result_and_preflight(repo, player, trainer):
    """Check HTTP job retrieval and reject invalid work before queuing it."""
    with TestClient(create_app(repo, (trainer,))) as client:
        payload = {
            "player": [player.model_dump(mode="json")],
            "trainer_id": trainer.id,
            "budget": {"trials": 3},
        }
        response = client.post("/api/v1/jobs/simulations", json=payload)
        assert response.status_code == 202
        job_id = response.json()["id"]
        deadline = monotonic() + 3
        while monotonic() < deadline:
            job = client.get("/api/v1/jobs/" + job_id).json()
            if job["status"] in TERMINAL:
                break
            sleep(0.005)
        assert job["status"] == "succeeded", job
        assert job["progress"] == {"completed": 3, "total": 3, "unit": "trials"}
        saved = client.get("/api/v1/analyses/" + job["analysis_id"]).json()
        assert saved["result"]["win_probability"] == 1
        assert client.post("/api/v1/jobs/" + job_id + "/cancel").json()["status"] == "succeeded"
        payload["player"][0]["held_item"] = "leftovers"
        assert client.post("/api/v1/jobs/simulations", json=payload).status_code == 422
        assert client.get("/api/v1/jobs/missing").status_code == 404


def test_cancel_wins_before_persist_even_if_work_returns(repo):
    """Cover the race between a completed calculation and its database write."""
    manager = JobManager(repo)

    def work(control):
        """Simulate cancellation just before a worker returns a partial result."""
        control.cancelled.set()
        return {"partial": "must not persist"}

    try:
        job = manager.submit({}, 1, work)
        assert finish(manager, job.id).status == "cancelled"
        assert count(repo) == 0
    finally:
        manager.close()


def test_last_trial_wall_clock_overrun_rejects_result(player, trainer, monkeypatch):
    """Check the deadline again after the final simulated battle."""
    # Start on time and cross the deadline during the only trial. A check
    # at the start of the next iteration would never run.
    times = iter((0.0, 0.0, 2.0))
    monkeypatch.setattr("platinum.simulation.perf_counter", lambda: next(times))
    with pytest.raises(AnalysisError, match="wall-clock"):
        simulate((player,), trainer, Budget(trials=1, max_seconds=1))
