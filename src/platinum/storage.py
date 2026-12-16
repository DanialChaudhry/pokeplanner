"""SQLAlchemy adapter with immutable revisioned snapshots and stored analyses."""

import os
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from sqlalchemy import JSON, DateTime, Integer, String, create_engine, func, select, text, update
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from platinum.domain import Run, reject


class Base(DeclarativeBase):
    """Schema metadata consumed by Alembic."""


class Snapshot(Base):
    __tablename__ = "run_snapshots"
    run_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    revision: Mapped[int] = mapped_column(Integer, primary_key=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Analysis(Base):
    __tablename__ = "analyses"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    kind: Mapped[str] = mapped_column(String(40))
    request: Mapped[dict[str, Any]] = mapped_column(JSON)
    result: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class SaveImport(Base):
    __tablename__ = "save_imports"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)
    review: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    reviewed_run_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


def database_engine(url: str | None = None) -> Engine:
    """Create a SQLAlchemy engine using the supplied URL or local database settings."""
    return create_engine(
        url or os.environ.get("DATABASE_URL", "sqlite:///data/platinum.db"), pool_pre_ping=True
    )


class Repository:
    def __init__(self, engine: Engine):
        """Bind repository operations to the application's database engine."""
        self.engine = engine

    def ready(self) -> bool:
        """Check that the run and import tables are readable after migration."""
        with self.engine.connect() as connection:
            connection.execute(text("SELECT 1 FROM run_snapshots LIMIT 1"))
            connection.execute(text("SELECT 1 FROM save_imports LIMIT 1"))
        return True

    def save_import(self, payload: dict[str, Any]) -> str:
        """Store an extracted save draft and return its review ID."""
        id_ = str(uuid4())
        with Session(self.engine) as session, session.begin():
            session.add(SaveImport(id=id_, payload=payload, created_at=datetime.now(UTC)))
        return id_

    def get_import(self, id_: str) -> dict[str, Any]:
        """Fetch a draft together with its review status and linked run."""
        with Session(self.engine) as session:
            row = session.get(SaveImport, id_)
            if row is None:
                raise reject("NOT_FOUND", "Save import not found")
            return {
                **row.payload,
                "draft_id": row.id,
                "reviewed_run_id": row.reviewed_run_id,
                "review": row.review,
            }

    def commit_import(self, id_: str, run: Run, review: dict[str, Any]) -> None:
        """Claim a draft and create its first reviewed snapshot atomically."""
        if run.revision != 1 or not run.reviewed:
            raise reject("INVALID_REVIEW", "Save review creates a new reviewed run at revision 1")

        try:
            with Session(self.engine) as session, session.begin():
                if session.scalar(
                    select(Snapshot.run_id).where(Snapshot.run_id == run.id).limit(1)
                ):
                    raise reject("REVISION_CONFLICT", "Import review must use a new run ID")

                # Conditional update claims a draft exactly once, in the same
                # transaction as snapshot creation. Failure rolls both back.
                claimed = session.execute(
                    update(SaveImport)
                    .where(SaveImport.id == id_, SaveImport.reviewed_run_id.is_(None))
                    .values(reviewed_run_id=run.id, review=review)
                    .returning(SaveImport.id)
                ).scalar_one_or_none()
                if claimed is None:
                    raise reject("IMPORT_ALREADY_REVIEWED", "Draft is missing or already reviewed")

                session.add(
                    Snapshot(
                        run_id=run.id,
                        revision=1,
                        payload=run.model_dump(mode="json"),
                        created_at=datetime.now(UTC),
                    )
                )
        except IntegrityError as exc:
            raise reject(
                "REVISION_CONFLICT", "Run ID was claimed concurrently; choose another"
            ) from exc

    def save_run(self, run: Run) -> None:
        """Append the next revision while enforcing permanent deaths across edits."""
        try:
            with Session(self.engine) as session, session.begin():
                latest = session.scalar(
                    select(Snapshot.revision)
                    .where(Snapshot.run_id == run.id)
                    .order_by(Snapshot.revision.desc())
                    .limit(1)
                )

                # This check catches edits based on an old snapshot. If two writers pass it
                # at once, the (run_id, revision) primary key lets just one insert succeed.
                if run.revision != (latest or 0) + 1:
                    raise reject("REVISION_CONFLICT", "Use latest run revision plus one")

                previous = session.get(Snapshot, (run.id, latest)) if latest else None
                if previous:
                    old = Run.model_validate(previous.payload)
                    dead = {p.id for p in old.roster if p.location == "dead"}
                    current = {p.id: p for p in run.roster}
                    if any(pid not in current or current[pid].location != "dead" for pid in dead):
                        raise reject("PERMANENT_DEATH", "Dead Pokemon must remain recorded as dead")

                session.add(
                    Snapshot(
                        run_id=run.id,
                        revision=run.revision,
                        payload=run.model_dump(mode="json"),
                        created_at=datetime.now(UTC),
                    )
                )
        except IntegrityError as exc:
            raise reject("REVISION_CONFLICT", "Concurrent edit; reload latest revision") from exc

    def list_runs(self, limit: int = 25, after: str | None = None) -> dict[str, Any]:
        """Page through run summaries in stable ID order, starting after the cursor."""
        if not 1 <= limit <= 100:
            raise reject("INVALID_PAGE_SIZE", "Page size must be 1..100")

        # Select each run's latest revision before paging so a run with many edits
        # still occupies a single row in the library.
        latest = (
            select(Snapshot.run_id, func.max(Snapshot.revision).label("revision"))
            .group_by(Snapshot.run_id)
            .subquery()
        )
        statement = select(Snapshot).join(
            latest,
            (Snapshot.run_id == latest.c.run_id) & (Snapshot.revision == latest.c.revision),
        )
        if after is not None:
            statement = statement.where(Snapshot.run_id > after)

        # Fetch one extra row to tell whether the next page exists without a count query.
        with Session(self.engine) as session:
            rows = list(session.scalars(statement.order_by(Snapshot.run_id).limit(limit + 1)))

            return {
                "items": [self._summary(row) for row in rows[:limit]],
                "next_after": rows[limit - 1].run_id if len(rows) > limit else None,
            }

    @staticmethod
    def _summary(row: Snapshot) -> dict[str, Any]:
        """Summarize a snapshot for the library without returning its full roster."""
        run = Run.model_validate(row.payload)
        return {
            "id": run.id,
            "revision": run.revision,
            "reviewed": run.reviewed,
            "level_cap": run.level_cap,
            "ruleset": run.ruleset,
            "roster_counts": {
                location: sum(p.location == location for p in run.roster)
                for location in ("party", "box", "dead", "unreviewed")
            },
            "saved_at": row.created_at.replace(tzinfo=UTC).isoformat(),
        }

    def list_revisions(
        self, run_id: str, limit: int = 25, before: int | None = None
    ) -> dict[str, Any]:
        """List historical snapshots newest first, excluding the cursor revision."""
        if not 1 <= limit <= 100 or (before is not None and before < 1):
            raise reject("INVALID_PAGE", "Use page size 1..100 and positive revision cursor")
        with Session(self.engine) as session:
            if (
                session.scalar(select(Snapshot.run_id).where(Snapshot.run_id == run_id).limit(1))
                is None
            ):
                raise reject("NOT_FOUND", "Run not found")

            statement = select(Snapshot).where(Snapshot.run_id == run_id)
            if before is not None:
                statement = statement.where(Snapshot.revision < before)
            rows = list(
                session.scalars(statement.order_by(Snapshot.revision.desc()).limit(limit + 1))
            )

            return {
                "items": [self._summary(row) for row in rows[:limit]],
                "next_before": rows[limit - 1].revision if len(rows) > limit else None,
            }

    def get_run(self, run_id: str, revision: int | None = None) -> Run:
        """Read an exact revision or the latest snapshot when no revision is specified."""
        with Session(self.engine) as session:
            statement = select(Snapshot).where(Snapshot.run_id == run_id)
            if revision is not None:
                statement = statement.where(Snapshot.revision == revision)
            row = session.scalar(statement.order_by(Snapshot.revision.desc()).limit(1))
            if row is None:
                raise reject("NOT_FOUND", "Run or revision not found")
            return Run.model_validate(row.payload)

    def save_analysis(self, kind: str, request: dict[str, Any], result: dict[str, Any]) -> str:
        """Store one analysis and return the ID used to retrieve it."""
        return self.save_analyses([(kind, request, result)])[0]

    def save_analyses(self, rows: list[tuple[str, dict[str, Any], dict[str, Any]]]) -> list[str]:
        """Save a group of analyses atomically so a failed comparison leaves no partial set."""
        ids = []
        with Session(self.engine) as session, session.begin():
            for kind, request, result in rows:
                key = str(uuid4())
                ids.append(key)
                session.add(
                    Analysis(
                        id=key,
                        kind=kind,
                        request=request,
                        result=result,
                        created_at=datetime.now(UTC),
                    )
                )
        return ids

    def get_analysis(self, id_: str) -> dict[str, Any]:
        """Load the original inputs and result for a saved analysis."""
        with Session(self.engine) as session:
            row = session.get(Analysis, id_)
            if row is None:
                raise reject("NOT_FOUND", "Analysis not found")
            return {"id": row.id, "kind": row.kind, "request": row.request, "result": row.result}
