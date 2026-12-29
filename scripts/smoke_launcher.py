"""Check the beginner launcher against a disposable database and a built UI."""

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.request import urlopen

with tempfile.TemporaryDirectory(prefix="platinum-launcher-", ignore_cleanup_errors=True) as folder:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = {
        **os.environ,
        "DATABASE_URL": "invalid://demo-must-be-isolated",
        "POKEPLANNER_DEMO_DATABASE_URL": f"sqlite:///{Path(folder) / 'demo.db'}",
    }
    with (Path(folder) / "server.log").open("w+") as log:
        process = subprocess.Popen(
            [sys.executable, "scripts/serve_local.py", "--demo", "--port", str(port)],
            env=env,
            stdout=log,
            stderr=log,
        )
        try:
            for _ in range(100):
                try:
                    with urlopen(f"http://127.0.0.1:{port}/api/v1/ready", timeout=1) as response:
                        assert json.load(response)["database"]
                    break
                except OSError:
                    if process.poll() is not None:
                        log.seek(0)
                        raise RuntimeError(log.read()) from None
                    time.sleep(0.1)
            else:
                raise RuntimeError("Server did not start")
            with urlopen(f"http://127.0.0.1:{port}/") as response:
                shell = response.read()
                assert b"<html" in shell.lower()
            for route in ("demos", "roster", "saves", "battle", "planning"):
                with urlopen(f"http://127.0.0.1:{port}/{route}") as response:
                    assert response.read() == shell
            with urlopen(f"http://127.0.0.1:{port}/api/v1/runs/demo-training") as response:
                run = json.load(response)
                assert run["reviewed"] and run["roster"][0]["hp"] == run["roster"][0]["stats"]["hp"]
            print("PASS: automatic migrations, demo run, ready endpoint, built interface")
        finally:
            process.terminate()
            process.wait(timeout=10)
