"""Oblivion and Fallout `.lip` tracks rewritten in the layout Skyrim's LipGenerator writes.

See: docs/commentary/asset_convert_audio.md#source-lip-conversion
"""
import re
import struct

#: Floats per frame: 16 phoneme weights, then 17 modifiers.
FRAME_FLOATS = 33
#: Header flags every LipGenerator track carries: bit 0 zero-run compressed, bit 2 phoneme count present.
SKYRIM_FLAGS = 0xD
#: Phoneme channels per frame, stored after the start frame (SKYRIM_FLAGS bit 2).
PHONEMES = 16
#: Bytes a header's uncompressed size counts beyond its payload, in every version-1 track of both games.
SIZE_SLACK = 16
_RUN = re.compile(rb'\x00(..)', re.S)
_ZEROS = re.compile(rb'\x00{1,65535}')


def _expand(body: bytes) -> bytes:
    """Zero-run decode: each 0 byte and the u16 after it become that many zeros."""
    return _RUN.sub(lambda m: bytes(int.from_bytes(m[1], 'little')), body)


def _pack(payload: bytes) -> bytes:
    """Zero-run encode, as LipGenerator does: each run of zeros becomes 0 and a u16 count."""
    return _ZEROS.sub(lambda m: b'\0' + struct.pack('<H', len(m[0])), payload)


def _source_payload(data: bytes) -> 'bytes | None':
    """The uncompressed payload of a version-1 track (flags 0 or 1), or of a headerless one (a 0xFF byte, then
    zero-run data)."""
    if len(data) >= 12 and struct.unpack_from('<I', data)[0] == 1:
        flags = struct.unpack_from('<I', data, 8)[0]
        if flags & ~1:
            return None
        return _expand(data[12:]) if flags & 1 else data[12:]
    return _expand(data[1:]) if data[:1] == b'\xff' else None


def skyrim_lip(data: bytes) -> 'bytes | None':
    """`data`, a source game's .lip, as Skyrim's track bytes; None when it is not a complete track."""
    payload = _source_payload(data)
    if payload is None or len(payload) < 8:
        return None
    count = struct.unpack_from('<I', payload)[0]
    end = 8 + count * FRAME_FLOATS * 4
    if len(payload) != end:
        return None
    out = payload[:8] + struct.pack('<I', PHONEMES) + payload[8:]
    return struct.pack('<III', 1, len(out) + SIZE_SLACK, SKYRIM_FLAGS) + _pack(out)
