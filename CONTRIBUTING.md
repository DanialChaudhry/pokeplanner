# Local feedback loop

Read [README](README.md), [status](docs/project-status.md), then the
[code tour](docs/code-tour.md). Keep original external data under ignored `data/`;
use only original synthetic fixtures in tests/examples.

1. Install Python 3.12+, create `.venv`, install `requirements.lock`, then `pip install --no-deps -e .`.
2. Run `platinum init-db`. The examples work without a trainer dataset.
3. Run `platinum simulate examples/battle.json --trials 100 --seed 42`.
4. During changes use `python -m pytest tests/test_domain_engine.py -k damage`.
5. Format with `python -m ruff format src tests scripts migrations`; use
   `python scripts/quality.py` for lint, strict typing and all tests/coverage.
6. For schema changes use `alembic revision --autogenerate -m "description"`,
   inspect the migration, and test upgrade/check/downgrade against both adapters.
7. Update support registry, source evidence, status and code tour with behavior changes.
8. Benchmark with `python scripts/benchmark.py`; do not generalize the small fixture
   to unsupported major battles. Never weaken an assertion to hide an engine defect.

Follow the [frontend guide](docs/frontend.md) for browser tests and schema regeneration.
Before publishing, inspect `git status --short --untracked-files=all` and
`git diff --cached --stat`. Keep saves, research files, databases, credentials
and external trainer datasets out of commits.

The CI workflow includes PostgreSQL migration/read-write checks and both Compose stacks.
Its presence does not prove a remote run passed. Record actual evidence.
