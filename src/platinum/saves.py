"""Conservative save boundary. Never confuses an integrity check with extraction."""

import binascii
import hashlib
from typing import Protocol

from platinum.domain import Model, Run, reject

RAW_SIZE = 524288
GENERAL_SIZE = 0xCF2C
STORAGE_SIZE = 0x121E4


class SaveDraft(Model):
    run: Run
    parser: str
    source_hash: str
    warnings: tuple[str, ...]


class SaveParser(Protocol):
    """An optional parser must verify counters, checksums, identifiers and region."""

    def parse(self, raw: bytes) -> SaveDraft:
        """Extract an unreviewed draft from the supplied save bytes."""
        ...


def parse_with_adapter(raw: bytes, parser: SaveParser) -> SaveDraft:
    """Verify the adapter's draft belongs to this save and still requires review."""
    if len(raw) != RAW_SIZE:
        raise reject("UNSUPPORTED_SAVE_SIZE", "Expected a 524288-byte raw Platinum save")

    draft = SaveDraft.model_validate(parser.parse(bytes(raw)).model_dump())
    if draft.run.reviewed:
        raise reject("INVALID_SAVE_DRAFT", "Parser must not bypass user review")
    if draft.source_hash != hashlib.sha256(raw).hexdigest():
        raise reject("INVALID_SAVE_PROVENANCE", "Parser source hash does not match upload")
    return draft


def inspect_save(raw: bytes) -> dict[str, object]:
    """Inspect both block CRCs, without claiming a valid region or active-block choice.

    Layout references: PKHeX SAV4Pt/SAV4Sinnoh, pinned in data-sources.md.
    CRC-16/CCITT-FALSE is implemented by Python's standard-library crc_hqx.
    """
    if len(raw) != RAW_SIZE:
        raise reject(
            "UNSUPPORTED_SAVE_SIZE",
            "Only 524288-byte raw saves can be inspected; remove wrappers using your emulator",
        )
    blocks: list[dict[str, object]] = []
    for partition in (0, 0x40000):
        for name, offset, size in (
            ("general", 0, GENERAL_SIZE),
            ("storage", GENERAL_SIZE, STORAGE_SIZE),
        ):
            block = raw[partition + offset : partition + offset + size]
            crc = binascii.crc_hqx(block[:-20], 0xFFFF)
            saved = int.from_bytes(block[-2:], "little")
            blocks.append(
                {
                    "partition": partition,
                    "block": name,
                    "crc_valid": crc == saved,
                    "major_counter": int.from_bytes(block[-20:-16], "little"),
                    "minor_counter": int.from_bytes(block[-16:-12], "little"),
                }
            )

    return {
        "status": "inspection_only",
        "source_hash": hashlib.sha256(raw).hexdigest(),
        "blocks": blocks,
        "draft": None,
        "analysis_allowed": False,
        "warnings": [
            "RAW_SAVE_EXTRACTION_UNIMPLEMENTED",
            "Block CRCs alone do not establish Platinum region, authenticity or active state",
            "Use manual entry; a verified parser must be supplied through SaveParser",
            "No raw upload is retained or sent to a third party",
        ],
    }
