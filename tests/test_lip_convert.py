"""skyrim_lip: Oblivion/Fallout .lip tracks rewritten in LipGenerator's layout."""
import struct

from asset_convert.audio.lip_convert import FRAME_FLOATS, PHONEMES, SIZE_SLACK, SKYRIM_FLAGS, skyrim_lip

FRAMES = 4


def _payload(start: int = -3) -> bytes:
    """A track payload: frame count, start frame, frames of mostly-zero floats."""
    floats = [0.0] * (FRAMES * FRAME_FLOATS)
    floats[2] = 0.5
    floats[FRAME_FLOATS + 13] = 1.0
    return struct.pack('<Ii', FRAMES, start) + struct.pack(f'<{len(floats)}f', *floats)


def _zero_run(data: bytes) -> bytes:
    """Zero-run encode byte by byte, independent of the module's regex."""
    out, i = bytearray(), 0
    while i < len(data):
        if data[i]:
            out.append(data[i])
            i += 1
            continue
        j = i
        while j < len(data) and not data[j] and j - i < 0xFFFF:
            j += 1
        out += b'\0' + struct.pack('<H', j - i)
        i = j
    return bytes(out)


def _expanded(track: bytes) -> bytes:
    """Decode a compressed track's payload byte by byte."""
    body, out, i = track[12:], bytearray(), 0
    while i < len(body):
        if body[i]:
            out.append(body[i])
            i += 1
        else:
            out += bytes(struct.unpack_from('<H', body, i + 1)[0])
            i += 3
    return bytes(out)


def test_versioned_track_gets_skyrim_header_and_phoneme_count():
    """A version-1 compressed track keeps its frames, gains the count after the start frame and flags 0xD."""
    payload = _payload()
    src = struct.pack('<III', 1, len(payload) + SIZE_SLACK, 1) + _zero_run(payload)
    out = skyrim_lip(src)
    version, size, flags = struct.unpack_from('<III', out)
    expected = payload[:8] + struct.pack('<I', PHONEMES) + payload[8:]
    assert (version, flags) == (1, SKYRIM_FLAGS)
    assert size == len(expected) + SIZE_SLACK
    assert out[12:] == _zero_run(expected)
    assert _expanded(out) == expected


def test_uncompressed_and_headerless_tracks_convert_the_same():
    """Flags 0 (raw payload) and the headerless 0xFF form give the same track as the compressed one."""
    payload = _payload(-8)
    compressed = skyrim_lip(struct.pack('<III', 1, len(payload) + SIZE_SLACK, 1) + _zero_run(payload))
    assert skyrim_lip(struct.pack('<III', 1, len(payload), 0) + payload) == compressed
    assert skyrim_lip(b'\xff' + _zero_run(payload)) == compressed


def test_incomplete_or_foreign_tracks_are_refused():
    """A short payload, an unknown flag bit or an unknown first byte gives None."""
    payload = _payload()
    assert skyrim_lip(struct.pack('<III', 1, 0, 1) + _zero_run(payload[:-4])) is None
    assert skyrim_lip(struct.pack('<III', 1, 0, SKYRIM_FLAGS) + _zero_run(payload)) is None
    assert skyrim_lip(b'\x07' + _zero_run(payload)) is None
    assert skyrim_lip(b'') is None
