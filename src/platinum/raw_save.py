"""Original read-only PK4 extraction from a conservative Platinum raw-save subset.

Format facts referenced in docs/save-import.md; no third-party parser code is bundled.
The output is deliberately a draft of records, with unresolved fields kept null.
"""

import binascii
import hashlib
import itertools
import struct

from platinum.domain import reject
from platinum.saves import GENERAL_SIZE, RAW_SIZE, STORAGE_SIZE


def shuffle_order(personality: int) -> tuple[int, int, int, int]:
    """Return the Gen IV four-block order selected by PID bits 13..17."""
    if type(personality) is not int or not 0 <= personality <= 0xFFFFFFFF:
        raise ValueError("Invalid personality")
    a, b, c, d = list(itertools.permutations(range(4)))[((personality >> 13) & 31) % 24]
    return a, b, c, d


def unshuffle_pk4(payload: bytes, personality: int) -> bytes:
    """Restore A/B/C/D from an already decrypted 128-byte PK4 payload."""
    if len(payload) != 128:
        raise ValueError("Expected 128-byte decrypted PK4 payload")
    permutation = shuffle_order(personality)
    return b"".join(
        payload[permutation.index(i) * 32 : (permutation.index(i) + 1) * 32] for i in range(4)
    )


def crypt(raw: bytes, seed: int) -> bytes:
    """Symmetric Gen IV 16-bit XOR stream; never edits the supplied bytes."""
    result = bytearray()
    for offset in range(0, len(raw), 2):
        seed = (seed * 0x41C64E6D + 0x6073) & 0xFFFFFFFF
        word = int.from_bytes(raw[offset : offset + 2], "little") ^ (seed >> 16)
        result.extend(word.to_bytes(2, "little"))
    return bytes(result)


def decode_pk4(raw: bytes, location: str, index: int) -> dict[str, object] | None:
    """Decode a party or box slot, returning None for an empty record."""
    if len(raw) not in (136, 236):
        raise reject("INVALID_PK4_SIZE", "Expected 136 or 236 bytes")
    if not any(raw):
        return None

    personality, flags, checksum = struct.unpack_from("<IHH", raw)
    if flags & 4:
        raise reject("BAD_EGG", "Bad-egg flag detected")

    # The stored checksum seeds the four shuffled blocks. Their word sum
    # is independent of block order, so we can check it before unshuffling.
    payload = crypt(raw[8:136], checksum)
    if sum(struct.unpack("<64H", payload)) & 0xFFFF != checksum:
        raise reject("PK4_CHECKSUM", f"Pokemon checksum failed at {location}:{index}")

    decoded = raw[:8] + unshuffle_pk4(payload, personality)
    species, item = struct.unpack_from("<HH", decoded, 8)
    if species == 0:
        return None
    if species > 493:
        raise reject("INVALID_SPECIES", "PK4 species outside Gen IV range")

    iv_word = int.from_bytes(decoded[0x38:0x3C], "little")
    moves = list(struct.unpack_from("<4H", decoded, 0x28))
    if any(m > 467 for m in moves) or decoded[0x15] > 123:
        raise reject("INVALID_PK4_ID", "Move or ability ID outside Gen IV range")

    record: dict[str, object] = {
        "id": f"import-{location}-{index}",
        "species_id": species,
        "form": decoded[0x40] >> 3,
        "personality": personality,
        "nature": personality % 25,
        "held_item_id": item,
        "ability_id": decoded[0x15],
        "experience": int.from_bytes(decoded[0x10:0x14], "little"),
        "ivs": [(iv_word >> shift) & 31 for shift in range(0, 30, 5)],
        "evs": list(decoded[0x18:0x1E]),
        "stat_order": "hp,attack,defense,speed,special_attack,special_defense",
        "moves": [
            {"move_id": m, "pp": decoded[0x30 + i], "pp_ups": decoded[0x34 + i]}
            for i, m in enumerate(moves)
            if m
        ],
        "egg": bool(iv_word & (1 << 30)),
        "source_location": location,
        "source_slot": index,
        "location": "unreviewed",
        "nickname": None,
        "encounter_location_id": int.from_bytes(decoded[0x46:0x48], "little"),
        "level": None,
        "hp": None,
        "stats": None,
        "status_bits": None,
    }

    if len(raw) == 236:
        # Only party records have this extra section. Its stream starts over
        # with the personality value as the seed.
        party = crypt(raw[136:], personality)
        hp, maximum, attack, defense, speed, spa, spd = struct.unpack_from("<7H", party, 6)
        level = party[4]
        if (
            not 1 <= level <= 100
            or hp > maximum
            or not all(1 <= s <= 999 for s in (maximum, attack, defense, speed, spa, spd))
        ):
            raise reject("INVALID_PARTY_STATS", "Party extension contains invalid stats")
        record.update(
            level=level,
            hp=hp,
            status_bits=int.from_bytes(party[:4], "little"),
            stats={
                "hp": maximum,
                "attack": attack,
                "defense": defense,
                "speed": speed,
                "special_attack": spa,
                "special_defense": spd,
            },
        )

    return record


def extract_save(raw: bytes) -> dict[str, object]:
    """Accept only coherent, CRC-valid blocks; reject recovery/rollover ambiguity."""
    if len(raw) != RAW_SIZE:
        raise reject("UNSUPPORTED_SAVE_SIZE", "Select a raw 524288-byte Platinum save")

    # Choose the newest valid copy of each block independently. Party and PC
    # can come from different partitions but must agree on the major counter.
    selected: list[tuple[int, bytes, int]] = []
    for block_id, offset, size in ((0, 0, GENERAL_SIZE), (1, GENERAL_SIZE, STORAGE_SIZE)):
        candidates = []
        for partition in (0, 0x40000):
            block = raw[partition + offset : partition + offset + size]
            major, minor, declared_size, signature = struct.unpack_from("<4I", block, size - 20)
            valid = (
                declared_size == size
                and signature == 0x20060623
                and block[-4] == block_id
                and binascii.crc_hqx(block[:-20], 0xFFFF) == int.from_bytes(block[-2:], "little")
            )
            if valid:
                if major >= 0xFFFFFFFE or minor >= 0xFFFFFFFE:
                    raise reject(
                        "SAVE_COUNTER_ROLLOVER",
                        "Counter rollover requires a verified recovery parser",
                    )
                candidates.append((major, minor, partition, block))

        if not candidates:
            raise reject("SAVE_INTEGRITY", f"No valid Platinum block {block_id}")
        candidates.sort(key=lambda c: (c[0], c[1]), reverse=True)
        if (
            len(candidates) == 2
            and candidates[0][:2] == candidates[1][:2]
            and candidates[0][3] != candidates[1][3]
        ):
            raise reject("AMBIGUOUS_SAVE", "Equal save counters contain different payloads")
        major, _, partition, block = candidates[0]
        selected.append((major, block, partition))

    if selected[0][0] != selected[1][0]:
        raise reject(
            "INCOHERENT_SAVE", "General and PC save counters disagree; recovery is unsupported"
        )

    general, storage = selected[0][1], selected[1][1]
    count = int.from_bytes(general[0x9C:0xA0], "little")
    if not 1 <= count <= 6:
        raise reject("INVALID_PARTY_COUNT", "Party count must be 1..6")

    records: list[dict[str, object]] = []
    for i in range(count):
        record = decode_pk4(general[0xA0 + i * 236 : 0xA0 + (i + 1) * 236], "party", i)
        if record is None:
            raise reject("EMPTY_PARTY_SLOT", "Declared party contains an empty slot")
        records.append(record)

    for i in range(18 * 30):
        record = decode_pk4(storage[4 + i * 136 : 4 + (i + 1) * 136], f"box-{i // 30}", i % 30)
        if record:
            records.append(record)

    return {
        "status": "review_required",
        "parser": "raw-pt-coherent-v1",
        "source_hash": hashlib.sha256(raw).hexdigest(),
        "format": "raw-512KiB-Platinum-layout",
        "selected_partitions": [s[2] for s in selected],
        "records": records,
        "analysis_allowed": False,
        "warnings": [
            "Synthetic fixtures and source layout verified; "
            "retail-save compatibility not yet verified",
            "Region cannot be authenticated from this layout alone",
            "Review all records and create a Run with canonical move/ability IDs",
            "PC levels/stats/HP and nicknames remain unknown; do not infer alive/dead boxes",
            "Eggs, encounter consumption, custom rules and form data need review",
            "No raw save bytes are stored",
        ],
    }
