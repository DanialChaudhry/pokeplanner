import binascii
import struct

import pytest
from hypothesis import given
from hypothesis import strategies as st

from platinum.domain import AnalysisError
from platinum.raw_save import decode_pk4, extract_save, shuffle_order, unshuffle_pk4
from platinum.saves import GENERAL_SIZE, RAW_SIZE, STORAGE_SIZE


def encrypt_words(raw, seed):
    """Encrypt fixture words independently of the production decoder."""
    words = struct.unpack("<" + "H" * (len(raw) // 2), raw)
    result = []
    for word in words:
        seed = (1103515245 * seed + 24691) % 4294967296
        result.append(word ^ (seed // 65536))
    return struct.pack("<" + "H" * len(words), *result)


def pk4_fixture(party=True, shuffle=False):
    """Build a party or PC record with an optional nontrivial block permutation."""
    personality = 4 << 13 if shuffle else 1
    payload = bytearray(128)
    struct.pack_into("<H", payload, 0, 393)
    struct.pack_into("<I", payload, 8, 560)
    payload[13] = 67  # Torrent
    struct.pack_into("<H", payload, 32, 55)  # Water Gun
    payload[40] = 25
    checksum = sum(struct.unpack("<64H", payload)) % 65536
    # PID shuffle index 4 is lexicographic [0,3,1,2].
    if shuffle:
        payload = payload[0:32] + payload[96:128] + payload[32:64] + payload[64:96]
    stored = struct.pack("<IHH", personality, 0, checksum) + encrypt_words(payload, checksum)
    if not party:
        return stored
    extension = bytearray(100)
    extension[4] = 10
    struct.pack_into("<7H", extension, 6, 32, 32, 16, 17, 14, 20, 18)
    return stored + encrypt_words(extension, personality)


def finalize(block, block_id, counter):
    """Write the save block counters, identity and checksum after fixture edits."""
    struct.pack_into("<4I", block, len(block) - 20, counter, counter, len(block), 0x20060623)
    block[-4] = block_id
    struct.pack_into("<H", block, len(block) - 2, binascii.crc_hqx(block[:-20], 0xFFFF))


def synthetic_save():
    """Create two valid save partitions with distinct counters for selection tests."""
    raw = bytearray(RAW_SIZE)
    for partition, counter in ((0, 1), (0x40000, 2)):
        general, storage = bytearray(GENERAL_SIZE), bytearray(STORAGE_SIZE)
        struct.pack_into("<I", general, 0x9C, 1)
        general[0xA0 : 0xA0 + 236] = pk4_fixture()
        storage[4:140] = pk4_fixture(party=False, shuffle=True)
        finalize(general, 0, counter)
        finalize(storage, 1, counter)
        raw[partition : partition + GENERAL_SIZE] = general
        raw[partition + GENERAL_SIZE : partition + GENERAL_SIZE + STORAGE_SIZE] = storage
    return bytes(raw)


def test_extract_party_and_pc_and_active_partition():
    """Select the newer partition and decode both party and box records."""
    raw = synthetic_save()
    result = extract_save(raw)
    assert result["selected_partitions"] == [0x40000, 0x40000]
    assert result["analysis_allowed"] is False
    party, boxed = result["records"]
    assert party["species_id"] == boxed["species_id"] == 393
    assert party["ability_id"] == boxed["ability_id"] == 67
    assert party["hp"] == 32
    assert party["stats"]["special_attack"] == 20
    assert boxed["hp"] is None and boxed["level"] is None
    assert party["moves"] == [{"move_id": 55, "pp": 25, "pp_ups": 0}]
    assert raw == synthetic_save()


def test_corrupt_and_ambiguous_rejected():
    """Reject corrupted blocks and conflicting payloads with equal counters."""
    raw = bytearray(synthetic_save())
    raw[0] ^= 1
    raw[0x40000] ^= 1
    with pytest.raises(AnalysisError, match="No valid"):
        extract_save(bytes(raw))
    raw = bytearray(synthetic_save())
    block = bytearray(raw[:GENERAL_SIZE])
    block[0] = 7
    finalize(block, 0, 2)
    raw[:GENERAL_SIZE] = block
    with pytest.raises(AnalysisError, match="Equal save"):
        extract_save(bytes(raw))


def test_pk4_corruption():
    """Reject an individual record whose checksum no longer matches."""
    raw = bytearray(pk4_fixture())
    raw[10] ^= 1
    with pytest.raises(AnalysisError, match="checksum"):
        decode_pk4(bytes(raw), "party", 0)


@given(st.binary(max_size=2000))
def test_raw_parser_boundary(raw):
    """Exercise the binary parser against generated inputs at its size boundary."""
    with pytest.raises(AnalysisError):
        extract_save(raw)


def test_retail_unverified_warning():
    """Keep the verification warning visible for synthetic save coverage."""
    assert any("retail-save" in w for w in extract_save(synthetic_save())["warnings"])


# A/B/C/D positions from the primary BoxPokemon_GetDataBlock switch. These are
# deliberately specified independently of the production permutation helper.
BLOCK_POSITIONS = (
    (0, 1, 2, 3),
    (0, 1, 3, 2),
    (0, 2, 1, 3),
    (0, 3, 1, 2),
    (0, 2, 3, 1),
    (0, 3, 2, 1),
    (1, 0, 2, 3),
    (1, 0, 3, 2),
    (2, 0, 1, 3),
    (3, 0, 1, 2),
    (2, 0, 3, 1),
    (3, 0, 2, 1),
    (1, 2, 0, 3),
    (1, 3, 0, 2),
    (2, 1, 0, 3),
    (3, 1, 0, 2),
    (2, 3, 0, 1),
    (3, 2, 0, 1),
    (1, 2, 3, 0),
    (1, 3, 2, 0),
    (2, 1, 3, 0),
    (3, 1, 2, 0),
    (2, 3, 1, 0),
    (3, 2, 1, 0),
)


@pytest.mark.parametrize("selector", range(32))
@pytest.mark.parametrize("party", [False, True])
def test_independent_all_shuffle_decoder_vectors(selector, party):
    """Decode every block ordering against independently constructed records."""
    # Unique markers make C/D swaps visible despite no nickname interpretation.
    blocks = [bytearray(bytes([marker]) * 32) for marker in (0x11, 0x22, 0x33, 0x44)]
    struct.pack_into("<HH", blocks[0], 0, 393, 234)
    struct.pack_into("<I", blocks[0], 8, 560)
    blocks[0][13] = 67
    blocks[0][16:22] = bytes((1, 2, 3, 4, 5, 6))
    struct.pack_into("<4H", blocks[1], 0, 55, 33, 45, 110)
    blocks[1][8:16] = bytes((25, 35, 40, 40, 0, 1, 2, 3))
    struct.pack_into(
        "<I", blocks[1], 16, sum(iv << (5 * i) for i, iv in enumerate((31, 2, 7, 9, 15, 23)))
    )
    blocks[1][24] = 0
    struct.pack_into("<H", blocks[1], 30, 321)
    canonical = b"".join(blocks)
    placed = [b""] * 4
    for block, position in zip(blocks, BLOCK_POSITIONS[selector % 24], strict=True):
        placed[position] = bytes(block)
    payload = b"".join(placed)
    pid = (selector << 13) | 0xF0000007
    checksum = sum(struct.unpack("<64H", canonical)) & 0xFFFF
    raw = struct.pack("<IHH", pid, 0, checksum) + encrypt_words(payload, checksum)
    if party:
        extension = bytearray(100)
        extension[4] = 10
        struct.pack_into("<7H", extension, 6, 7, 32, 16, 17, 14, 20, 18)
        raw += encrypt_words(extension, pid)
    assert unshuffle_pk4(payload, pid) == canonical
    result = decode_pk4(raw, "party" if party else "box-0", 0)
    assert result["species_id"] == 393 and result["held_item_id"] == 234
    assert result["experience"] == 560 and result["ability_id"] == 67
    assert result["ivs"] == [31, 2, 7, 9, 15, 23]
    assert result["evs"] == [1, 2, 3, 4, 5, 6]
    assert result["moves"][-1] == {"move_id": 110, "pp": 40, "pp_ups": 3}
    assert result["encounter_location_id"] == 321
    assert result["hp"] == (7 if party else None)
    assert result["level"] == (10 if party else None)


@pytest.mark.parametrize("personality", [-1, 0x100000000, True, 2.5])
def test_invalid_shuffle_personality(personality):
    """Reject personality values outside the unsigned 32-bit range."""
    with pytest.raises(ValueError):
        shuffle_order(personality)


def test_invalid_unshuffle_payload_size():
    """Require exactly four complete blocks before reversing the shuffle."""
    with pytest.raises(ValueError):
        unshuffle_pk4(bytes(127), 0)
