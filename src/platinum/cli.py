"""One local command surface for imports, analysis, persistence and checks."""

import argparse
import json
import sys
from pathlib import Path

from pydantic import ValidationError

from platinum.domain import AnalysisError, Pokemon, Run, Trainer
from platinum.importers import MAX_JSON, import_trainers, read_json
from platinum.planning import SearchBudget, recommend_teams
from platinum.simulation import Budget, simulate


def emit(value: object) -> None:
    """Write a command result as JSON for terminal users and scripts."""
    print(json.dumps(value, indent=2, ensure_ascii=False))


def main() -> None:
    """Parse the local command and dispatch it to the same services used by the API."""
    parser = argparse.ArgumentParser(
        description="PokePlanner - Pokémon Platinum run and battle analysis"
    )
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("support")
    sub.add_parser("init-db")
    sub.add_parser("serve")
    imp = sub.add_parser("import-trainers")
    imp.add_argument("path", type=Path)
    imp.add_argument("--output", type=Path, default=Path("data/trainers.json"))

    for command in ("simulate", "teams", "score"):
        item = sub.add_parser(command)
        item.add_argument("path", type=Path, help="JSON with player or run, and trainer")
        item.add_argument("--trials", type=int, default=100)
        item.add_argument("--seed", type=int, default=0)
    for name in ("inspect-save", "import-save"):
        save = sub.add_parser(name)
        save.add_argument("path", type=Path)
    run = sub.add_parser("save-run")
    run.add_argument("path", type=Path)

    args = parser.parse_args()

    try:
        if args.command == "support":
            from platinum.support import registry

            emit(registry())
        elif args.command == "init-db":
            from alembic import command as migration_command
            from alembic.config import Config

            Path("data").mkdir(exist_ok=True)
            migration_command.upgrade(Config("alembic.ini"), "head")
            emit({"database": "migrated"})
        elif args.command == "serve":
            import uvicorn

            uvicorn.run("platinum.api:create_app", factory=True, host="127.0.0.1", port=8000)
        elif args.command == "import-trainers":
            with args.path.open("rb") as stream:
                trainers, report = import_trainers(stream.read(MAX_JSON + 1))
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(
                json.dumps([t.model_dump(mode="json") for t in trainers], indent=2),
                encoding="utf-8",
            )
            args.output.with_suffix(".coverage.json").write_text(
                json.dumps(report, indent=2), encoding="utf-8"
            )
            emit({k: v for k, v in report.items() if k != "trainers"})
        elif args.command in ("inspect-save", "import-save"):
            from platinum.raw_save import extract_save
            from platinum.saves import RAW_SIZE, inspect_save

            with args.path.open("rb") as stream:
                raw = stream.read(RAW_SIZE + 1)
                emit(inspect_save(raw) if args.command == "inspect-save" else extract_save(raw))
        elif args.command == "save-run":
            from platinum.storage import Repository, database_engine

            state = Run.model_validate(read_json(args.path))
            Repository(database_engine()).save_run(state)
            emit({"run": state.id, "revision": state.revision})
        else:
            data = read_json(args.path)
            if not isinstance(data, dict):
                raise ValueError("Expected JSON object")
            trainer = Trainer.model_validate(data["trainer"])

            if args.command == "teams":
                emit(
                    recommend_teams(
                        Run.model_validate(data["run"]),
                        trainer,
                        SearchBudget(trials=args.trials, seed=args.seed),
                    )
                )
            else:
                player = tuple(Pokemon.model_validate(row) for row in data["player"])
                if args.command == "score":
                    from platinum.domain import Battle
                    from platinum.policy import rank_player, trainer_decision
                    from platinum.support import preflight

                    preflight(player, trainer)
                    battle = Battle(player=player, opponent=trainer.team)
                    emit(
                        {
                            "opponent": trainer_decision(battle, trainer, args.seed),
                            "player": rank_player(battle, trainer),
                        }
                    )
                else:
                    emit(simulate(player, trainer, Budget(trials=args.trials, seed=args.seed)))
    except AnalysisError as exc:
        emit({"problems": [p.model_dump() for p in exc.problems]})
        sys.exit(2)
    except (ValidationError, ValueError, KeyError, OSError) as exc:
        emit({"error": str(exc)})
        sys.exit(2)


if __name__ == "__main__":
    main()
