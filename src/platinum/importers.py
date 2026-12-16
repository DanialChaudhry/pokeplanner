"""Local, size-bounded data adapters. No downloads and no executable imports."""

import hashlib
import json
import re
from pathlib import Path

from pydantic import ValidationError

from platinum.catalog import SPECIES
from platinum.domain import MoveSlot, Pokemon, Stats, Trainer, reject
from platinum.support import trainer_problems
from platinum.trainer_ai import canonical_flags
from platinum.trainer_evidence import UNUSED_IDS, evidence

MAX_JSON = 16 * 1024 * 1024


def read_json(path: Path) -> object:
    """Read at most one byte past the input limit to detect oversized files."""
    with path.open("rb") as stream:
        return decode_json(stream.read(MAX_JSON + 1))


def decode_json(raw: bytes) -> object:
    """Decode JSON and reject excessive nesting before processing its records."""
    if len(raw) > MAX_JSON:
        raise reject("INPUT_TOO_LARGE", "JSON exceeds 16 MiB")

    try:
        value = json.loads(raw)
        pending = [(value, 0)]
        while pending:
            node, depth = pending.pop()
            if depth > 32:
                raise ValueError("JSON nesting exceeds 32")
            if isinstance(node, dict):
                pending.extend((child, depth + 1) for child in node.values())
            elif isinstance(node, list):
                pending.extend((child, depth + 1) for child in node)
        return value
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise reject("INVALID_JSON", "Malformed or excessively nested JSON") from exc


def slug(value: str) -> str:
    """Normalize external names to the identifiers used in the battle catalog."""
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")


def import_trainers(raw: bytes) -> tuple[tuple[Trainer, ...], dict[str, object]]:
    """Convert trainer rows and report normalization and support issues per row."""
    data = decode_json(raw)
    if not isinstance(data, dict) or not isinstance(data.get("trainers"), list):
        raise reject("INVALID_DATASET", "Expected an object with a trainers array")
    if len(data["trainers"]) > 2000:
        raise reject("INVALID_DATASET", "Trainer count exceeds 2000")

    source = "sha256:" + hashlib.sha256(raw).hexdigest()
    accepted: list[Trainer] = []
    report: list[dict[str, object]] = []
    ids: set[int] = set()
    from platinum.catalog import MOVES

    for i, row in enumerate(data["trainers"]):
        try:
            if not isinstance(row, dict) or type(row.get("rom_id")) is not int:
                raise ValueError("rom_id must be an integer")
            rid = row["rom_id"]
            if rid < 0 or rid in ids:
                raise ValueError("negative or duplicate rom_id")
            ids.add(rid)

            if rid in UNUSED_IDS:
                report.append(
                    {
                        "row": i,
                        "id": f"pt-{rid}",
                        "supported": False,
                        "availability": "unused",
                        "problems": [
                            {
                                "code": "UNUSED_TRAINER",
                                "message": "Primary source marks this slot unused/dummy",
                            }
                        ],
                    }
                )
                continue

            team = []
            if not isinstance(row["pokemon"], list) or not 1 <= len(row["pokemon"]) <= 6:
                raise ValueError("team must have 1..6 Pokemon")
            for j, mon in enumerate(row["pokemon"]):
                types = SPECIES.get(mon["species_id"])
                if types is None:
                    raise ValueError(f"Species metadata not verified: {mon['species_id']}")
                names = [slug(m) for m in mon["moves"]]
                if any(m not in MOVES for m in names):
                    raise ValueError(
                        "Move definitions not verified: "
                        + ", ".join(m for m in names if m not in MOVES)
                    )
                team.append(
                    Pokemon(
                        id=f"trainer-{rid}-{j}",
                        species_id=mon["species_id"],
                        form=mon.get("forme") or 0,
                        level=mon["level"],
                        types=types,
                        stats=Stats(
                            hp=mon["hp"],
                            attack=mon["atk"],
                            defense=mon["def"],
                            special_attack=mon["spa"],
                            special_defense=mon["spd"],
                            speed=mon["spe"],
                        ),
                        hp=mon["hp"],
                        ability=slug(mon["ability"]) if mon.get("ability") else None,
                        moves=tuple(MoveSlot(move=m, pp=MOVES[m].pp) for m in names),
                        held_item=slug(mon["held_item"]) if mon.get("held_item") else None,
                        status="healthy",
                        nature=mon.get("nature_id"),
                        personality=mon.get("personality"),
                        provenance=source,
                    )
                )

            if row.get("double_battle") is not False or row.get("battle_type") != "Singles":
                raise ValueError("Only explicitly declared single battles are accepted")
            t = Trainer(
                id=f"pt-{rid}",
                name=row["trainer_name"],
                team=tuple(team),
                ai_flags=canonical_flags(tuple(row["ai_flags"])),
                source_ai_flags=tuple(row["ai_flags"]),
                items=tuple(row["items"]),
                battle_type=row["battle_type"],
                location="Route 201" if rid in (850, 851, 852) else row.get("trainer_location"),
                provenance=source,
                major=rid in (850, 851, 852),
            )

            problems = trainer_problems(t)
            report.append(
                {
                    "row": i,
                    "id": t.id,
                    "supported": not problems,
                    "matchup_check_required": len(t.team) > 1,
                    "problems": [p.model_dump() for p in problems],
                    "primary_evidence": evidence(t),
                }
            )
            # Keep readable teams in the catalog so the UI can explain any support gaps.
            accepted.append(t)
        except (KeyError, TypeError, ValueError, ValidationError) as exc:
            report.append(
                {
                    "row": i,
                    "supported": False,
                    "problems": [{"code": "UNNORMALIZED_TRAINER", "message": str(exc)[:300]}],
                }
            )

    return tuple(accepted), {
        "source_hash": source,
        "row_count": len(report),
        "normalized": len(accepted),
        "supported": sum(r["supported"] is True for r in report),
        "unused": sum(r.get("availability") == "unused" for r in report),
        "primary_matched": sum(
            isinstance(check := r.get("primary_evidence"), dict)
            and check.get("status") == "matched"
            for r in report
        ),
        "trainers": report,
    }
