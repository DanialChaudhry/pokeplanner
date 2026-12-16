"""Real disposable API for frontend tests; never opens the user's database."""

import json
import os
import runpy
import subprocess
import sys
import tempfile
from pathlib import Path

import uvicorn
from platinum.api import create_app
from platinum.domain import Trainer
from platinum.storage import Repository, database_engine

ROOT = Path(__file__).resolve().parents[2]
os.chdir(ROOT)
artifacts = ROOT / "frontend" / ".artifacts"
artifacts.mkdir(exist_ok=True)
fixture = runpy.run_path(str(ROOT / "tests" / "test_raw_save.py"))["synthetic_save"]()
(artifacts / "synthetic.sav").write_bytes(fixture)
with tempfile.TemporaryDirectory(prefix="pokeplanner-api-") as directory:
    url = f"sqlite:///{Path(directory) / 'frontend.db'}"
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        env={**os.environ, "DATABASE_URL": url},
        check=True,
    )
    os.environ["DATABASE_URL"] = url
    runpy.run_path(str(ROOT / "scripts" / "serve_local.py"))["seed_demo"]()
    engine = database_engine(url)
    trainers = tuple(
        Trainer.model_validate(row)
        for row in json.loads((ROOT / "examples" / "synthetic-trainers.json").read_text())
    )
    print(f"Disposable migrated database: {directory}; synthetic test trainer only", flush=True)
    try:
        uvicorn.run(
            create_app(Repository(engine), trainers),
            host="127.0.0.1",
            port=8011,
            log_level="warning",
        )
    finally:
        engine.dispose()
