"""Serve the built interface and API together on localhost, using one worker."""

import argparse
import os
from pathlib import Path

import uvicorn
from alembic import command
from alembic.config import Config
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from platinum.api import create_app
from platinum.domain import AnalysisError, Run, replace
from platinum.storage import Repository, database_engine

ROOT = Path(__file__).resolve().parents[1]


def seed_demo() -> None:
    """Seed a full-health team once and preserve subsequent edits."""
    engine = database_engine()
    repo = Repository(engine)
    try:
        current = repo.get_run("demo-training")
    except AnalysisError as exc:
        if any(problem.code != "NOT_FOUND" for problem in exc.problems):
            raise
        sample = Run.model_validate_json((ROOT / "examples/run.json").read_bytes())
        repo.save_run(replace(sample, id="demo-training"))
    else:
        # Update only untouched copies of the old built-in fixture, preserving history.
        sample = Run.model_validate_json((ROOT / "examples/run.json").read_bytes())
        starter = sample.roster[0]
        old_moves = (*starter.moves[:2], replace(starter.moves[2], move="water-gun", pp=25))
        for hp in (3, 32):
            old = replace(starter, nickname="Pip", moves=old_moves, hp=hp)
            if current == replace(sample, id="demo-training", roster=(old,)):
                repo.save_run(replace(sample, id="demo-training", revision=2))
                break
    finally:
        engine.dispose()


def main() -> None:
    """Prepare the selected database and serve the API with the optional local UI."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--demo", action="store_true", help="Use the clearly synthetic trainer example"
    )
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument(
        "--container",
        action="store_true",
        help="Serve only the API on the internal Compose network",
    )
    args = parser.parse_args()

    os.chdir(ROOT)
    frontend = ROOT / "frontend" / "dist"
    if not args.container and not (frontend / "index.html").is_file():
        parser.error(
            "Build the interface first: cd frontend; pnpm install --frozen-lockfile; pnpm build"
        )

    trainer_path = ROOT / (
        "examples/synthetic-trainers.json" if args.demo else "data/trainers.json"
    )
    if not trainer_path.is_file():
        parser.error("Import trainer data first, or add --demo for the synthetic training example")
    os.environ["TRAINER_PATH"] = str(trainer_path)
    (ROOT / "data").mkdir(exist_ok=True)

    if args.demo:
        # Select the demo database before migrations and seeding so both operations
        # use the same isolated database as the API.
        os.environ["DATABASE_URL"] = os.environ.get(
            "POKEPLANNER_DEMO_DATABASE_URL", "sqlite:///data/demo.db"
        )

    command.upgrade(Config(str(ROOT / "alembic.ini")), "head")
    if args.demo:
        seed_demo()

    app = create_app()
    if args.container:
        uvicorn.run(app, host="0.0.0.0", port=args.port)
        return

    # A bookmarked route reaches the HTTP server before React can read its path.
    def planner_page() -> FileResponse:
        """Serve the React shell for known pages while preserving asset and API 404s."""
        return FileResponse(frontend / "index.html")

    for route in ("demos", "roster", "saves", "battle", "planning"):
        app.add_api_route(f"/{route}", planner_page, include_in_schema=False)

    app.mount("/", StaticFiles(directory=frontend, html=True), name="interface")
    print(f"Open http://127.0.0.1:{args.port} in your browser. Press Ctrl+C here to stop.")
    uvicorn.run(app, host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
