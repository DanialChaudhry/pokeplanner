"""Run after migrations against DATABASE_URL, including real PostgreSQL in CI."""

from pathlib import Path
from uuid import uuid4

from platinum.domain import Run, replace
from platinum.importers import read_json
from platinum.storage import Repository, database_engine

repository = Repository(database_engine())
assert repository.ready()
run = replace(Run.model_validate(read_json(Path("examples/run.json"))), id=str(uuid4()))
repository.save_run(run)
assert repository.get_run(run.id) == run
analysis_id = repository.save_analysis("smoke", {"run": run.id}, {"ok": True})
assert repository.get_analysis(analysis_id)["result"]["ok"] is True
draft_id = repository.save_import({"source_hash": "synthetic-storage-check", "records": []})
reviewed = replace(run, id=str(uuid4()), reviewed=True)
repository.commit_import(draft_id, reviewed, {"fixture": "storage-contract-smoke"})
assert repository.get_import(draft_id)["reviewed_run_id"] == reviewed.id
assert repository.get_run(reviewed.id) == reviewed
print("Repository read/write smoke passed")
