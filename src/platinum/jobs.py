"""Bounded single-process jobs; final analyses persist, live job handles do not."""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from threading import RLock
from typing import Any, Literal
from uuid import uuid4

from platinum.domain import AnalysisError, Model, Problem, reject
from platinum.storage import Repository
from platinum.work_control import WorkControl


class Progress(Model):
    completed: int = 0
    total: int
    unit: Literal["trials"] = "trials"


class JobSnapshot(Model):
    id: str
    kind: Literal["simulation"] = "simulation"
    status: Literal["queued", "running", "cancelling", "cancelled", "succeeded", "failed"]
    progress: Progress
    analysis_id: str | None = None
    problems: tuple[Problem, ...] = ()


@dataclass
class Entry:
    snapshot: JobSnapshot
    control: WorkControl


TERMINAL = {"cancelled", "succeeded", "failed"}


class JobManager:
    def __init__(self, repo: Repository, capacity: int = 8, retained: int = 128):
        """Configure one worker and bound both queued work and retained job statuses."""
        self.repo = repo
        self.capacity = capacity
        self.retained = retained
        self.lock = RLock()
        self.entries: dict[str, Entry] = {}
        # A queued cancellation is visible immediately, but its task still occupies
        # space in the executor until the worker picks it up and exits.
        self.pending: set[str] = set()
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="platinum-analysis")
        self.closed = False

    def _update(self, entry: Entry, **changes: Any) -> None:
        """Replace a job's public snapshot while the caller holds the manager lock."""
        entry.snapshot = JobSnapshot.model_validate({**entry.snapshot.model_dump(), **changes})

    def get(self, id_: str) -> JobSnapshot:
        """Read the latest immutable status for a job still held in memory."""
        with self.lock:
            if id_ not in self.entries:
                raise reject(
                    "NOT_FOUND", "Job unavailable; live job handles expire on restart or eviction"
                )
            return self.entries[id_].snapshot

    def submit(
        self, request: dict[str, Any], total: int, work: Callable[[WorkControl], dict[str, object]]
    ) -> JobSnapshot:
        """Reserve capacity and enqueue work with a job-specific cancellation signal."""
        with self.lock:
            if self.closed:
                raise reject("JOB_SERVICE_CLOSED", "Job service is shutting down")
            if len(self.pending) >= self.capacity:
                raise reject(
                    "JOB_QUEUE_FULL", "Analysis queue is full; retry after a job completes"
                )

            while len(self.entries) >= self.retained:
                expired = next(
                    (
                        id_
                        for id_, e in self.entries.items()
                        if e.snapshot.status in TERMINAL and id_ not in self.pending
                    ),
                    None,
                )
                if expired is None:
                    raise reject("JOB_QUEUE_FULL", "Job capacity reached")
                del self.entries[expired]

            id_ = str(uuid4())
            snapshot = JobSnapshot(id=id_, status="queued", progress=Progress(total=total))
            entry = Entry(snapshot, WorkControl())
            self.entries[id_] = entry
            self.pending.add(id_)

            def progress(completed: int, maximum: int) -> None:
                """Publish a consistent pair of completed and total trial counts."""
                with self.lock:
                    self._update(entry, progress=Progress(completed=completed, total=maximum))

            entry.control.progress = progress
            self.executor.submit(self._run, entry, request, work)
            return snapshot

    def _run(
        self,
        entry: Entry,
        request: dict[str, Any],
        work: Callable[[WorkControl], dict[str, object]],
    ) -> None:
        """Execute one job and commit its result only if cancellation has not won the race."""
        try:
            with self.lock:
                entry.control.check()
                self._update(entry, status="running")

            # Run the calculation outside the lock so polling and cancellation stay responsive.
            result = work(entry.control)

            # Cancellation and successful persistence have one linearization point.
            # Cancel before this lock wins; after success it is an idempotent no-op.
            with self.lock:
                entry.control.check()
                id_ = self.repo.save_analysis("simulation", request, result)
                self._update(entry, status="succeeded", analysis_id=id_)
        except AnalysisError as exc:
            with self.lock:
                cancelled = entry.control.cancelled.is_set()
                self._update(
                    entry,
                    status="cancelled" if cancelled else "failed",
                    problems=() if cancelled else tuple(exc.problems),
                )
        except Exception:
            with self.lock:
                self._update(
                    entry,
                    status="failed",
                    problems=(
                        Problem(
                            code="JOB_FAILED",
                            path="job",
                            message="Analysis failed; retry or report this job ID",
                        ),
                    ),
                )
        finally:
            with self.lock:
                self.pending.discard(entry.snapshot.id)

    def cancel(self, id_: str) -> JobSnapshot:
        """Cancel queued work immediately or signal a running job to stop between trials."""
        with self.lock:
            snapshot = self.get(id_)
            if snapshot.status not in TERMINAL:
                entry = self.entries[id_]
                entry.control.cancelled.set()
                self._update(
                    entry, status="cancelled" if snapshot.status == "queued" else "cancelling"
                )
                return entry.snapshot
            return snapshot

    def close(self) -> None:
        """Stop accepting jobs, signal unfinished work and wait for the worker to exit."""
        with self.lock:
            self.closed = True
            for entry in self.entries.values():
                if entry.snapshot.status not in TERMINAL:
                    entry.control.cancelled.set()

        # Release the lock before waiting. The worker needs it to finish cleanup.
        self.executor.shutdown(wait=True)
