"""Native clean-start smoke against a real HTTP listener and migrated temp DB."""

import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

import uvicorn

from platinum.api import create_app
from platinum.domain import Trainer
from platinum.storage import Repository, database_engine

with tempfile.TemporaryDirectory(prefix="platinum-smoke-") as directory:
    url = f"sqlite:///{Path(directory) / 'smoke.db'}"
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        env={**os.environ, "DATABASE_URL": url},
        check=True,
    )
    engine = database_engine(url)
    trainers = tuple(
        Trainer.model_validate(t)
        for t in json.loads(Path("examples/synthetic-trainers.json").read_text())
    )
    app = create_app(Repository(engine), trainers)
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"
    try:
        for _ in range(100):
            if server.started:
                break
            if not thread.is_alive():
                raise RuntimeError("HTTP server exited during startup")
            time.sleep(0.1)
        else:
            raise RuntimeError("API did not become ready")
        with urllib.request.urlopen(base + "/api/v1/ready", timeout=2) as response:
            assert json.load(response)["database"] is True
        data = json.loads(Path("examples/battle.json").read_text())
        run = data["run"]
        for revision in (1, 2):
            run["revision"] = revision
            request = urllib.request.Request(
                base + "/api/v1/runs/" + run["id"],
                data=json.dumps(run).encode(),
                method="PUT",
                headers={"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(request, timeout=5) as response:
                assert json.load(response)["revision"] == revision
        with urllib.request.urlopen(base + "/api/v1/runs?limit=1", timeout=5) as response:
            assert json.load(response)["items"][0]["revision"] == 2
        with urllib.request.urlopen(
            base + "/api/v1/runs/" + run["id"] + "/revisions/1", timeout=5
        ) as response:
            assert json.load(response)["revision"] == 1
        payload = json.dumps(
            {
                "player": data["player"],
                "trainer_id": "synthetic-1",
                "budget": {"trials": 10, "seed": 42},
            }
        ).encode()
        request = urllib.request.Request(
            base + "/api/v1/battles/simulate",
            data=payload,
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=20) as response:
            result = json.load(response)
        with urllib.request.urlopen(
            base + "/api/v1/analyses/" + result["analysis_id"], timeout=5
        ) as response:
            assert json.load(response)["result"]["input_hash"] == result["input_hash"]
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        if thread.is_alive():
            raise RuntimeError("HTTP server did not shut down")
        sock.close()
        engine.dispose()
print(
    "PASS: fresh migration -> HTTP startup -> run editing/browsing/history "
    "-> simulation -> retrieval -> shutdown"
)
