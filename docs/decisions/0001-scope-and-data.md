# ADR 0001: original engine, gated subset, local data

Date: 2026-10-03. Status: accepted for initial implementation.

Trainer-data permission assumption updated by [ADR 0002](0002-trainer-data-permission.md).

The repository was empty. Build original Python mechanics and rule handlers,
using primary references for behavior. Keep unlicensed trainer/source research
copies ignored; accept user-supplied data through a validated offline importer.
Do not bundle decompilation or PKHeX code. License original project code MIT.

Use immutable Pydantic contracts and explicit RNG, with transport/storage outside
the core. Use Python 3.12, FastAPI, SQLAlchemy/Alembic/PostgreSQL, pytest/Hypothesis,
Ruff and strict mypy. Pin resolved dependencies once in requirements.lock.

Support only a provable early single-opponent slice initially. Unknown effects
must reject. This makes the application useful for verifying mechanics without
misrepresenting complete Platinum support. The [implementation status](../project-status.md) tracks current coverage.

Docker is unavailable locally. Provide SQLite for native verification while
retaining PostgreSQL migrations and CI smoke checks. Container commands are
documented but cannot be marked verified until run on a Docker host.

Save extraction is original, read-only and narrow: coherent valid block selection,
PK4 decrypt/checksum/unshuffle, party/PC records, explicit unknowns and review.
Synthetic fixtures establish parser behavior, not retail compatibility. Never
classify PC boxes as alive/dead automatically or derive invented missing stats.
