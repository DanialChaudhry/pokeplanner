"""Check the Python project with an isolated, disposable pytest workspace."""

import subprocess
import sys
from tempfile import TemporaryDirectory


def run(module: str, *arguments: str) -> None:
    """Run one check in this interpreter and propagate its exit status."""
    result = subprocess.run([sys.executable, "-m", module, *arguments], check=False)
    if result.returncode:
        sys.exit(result.returncode)


def main() -> None:
    """Check formatting and types before measuring coverage in a disposable test run."""
    sources = ("src", "tests", "scripts", "migrations")
    run("ruff", "format", "--check", *sources)
    run("ruff", "check", *sources)
    run("mypy", "src")
    # Avoid sharing pytest's per-user temp root across Windows security contexts.
    with TemporaryDirectory(prefix="pokeplanner-tests-") as directory:
        run(
            "pytest", "--cov=platinum", "--cov-report=term-missing", f"--basetemp={directory}/cases"
        )


if __name__ == "__main__":
    main()
