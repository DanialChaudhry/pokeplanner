"""Generate/check client request schema snapshots from authoritative Pydantic models."""

import json
import sys
from pathlib import Path
from platinum.api import (
    DemoOpening,
    SimulationRequest,
    TeamRequest,
    CampaignRequest,
    EncounterRequest,
    CounterfactualRequest,
)
from platinum.domain import Run
from platinum.matchups import MatchupRequest
from platinum.save_review import SaveReview

target = Path(__file__).resolve().parents[1] / "src" / "generated" / "contracts.json"
models = (
    Run,
    MatchupRequest,
    DemoOpening,
    SaveReview,
    SimulationRequest,
    TeamRequest,
    CampaignRequest,
    EncounterRequest,
    CounterfactualRequest,
)
contents = (
    json.dumps({m.__name__: m.model_json_schema() for m in models}, indent=2, sort_keys=True) + "\n"
)
if "--check" in sys.argv:
    if not target.exists() or target.read_text() != contents:
        raise SystemExit("Request contracts changed; regenerate with frontend/scripts/contracts.py")
    print("PASS: frontend request schemas match authoritative backend models")
else:
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(contents)
    print(f"Generated {target}")
