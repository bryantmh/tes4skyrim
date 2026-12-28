"""Skyrim IMAD (Image Space Modifier) records from the curves they move."""

import struct

from ..base.writer import pack_record, pack_string_subrecord, pack_subrecord

#: IMAD's subrecords without a multiplier, and DNAM's order of the curves before and after its radial blur center.
_PLAIN = (b'BNAM', b'VNAM', b'TNAM', b'NAM3', b'RNAM', b'SNAM', b'UNAM', b'NAM1', b'NAM2', b'WNAM', b'XNAM', b'YNAM',
          b'NAM4')
_BEFORE_CENTER = (b'TNAM', b'BNAM', b'VNAM', b'RNAM', b'SNAM', b'UNAM')
_AFTER_CENTER = (b'WNAM', b'XNAM', b'YNAM')
_LAST = (b'NAM1', b'NAM2', b'NAM3', b'NAM4')


def screen_modifier(fid: int, edid: str, seconds: float, moved: dict) -> bytes:
    """An animatable IMAD lasting `seconds`; `moved` is {subrecord: its (time, value...) keys}, every other curve flat.

    See: docs/commentary/tes_runtime_limbs.md#concussion
    """
    pairs = [bytes([kind + i]) + b'IAD' for i in range(0x15) for kind in (0, 0x40)]
    curves = {name: ((0, 0), (1, 0)) for name in _PLAIN}
    curves.update({name: ((0, 1), (1, 1)) if name[0] < 0x40 else ((0, 0), (1, 0)) for name in pairs})
    curves.update(moved)

    def counts(names) -> bytes:
        """The number of keys of each named curve."""
        return struct.pack(f'<{len(names)}I', *(len(curves[name]) for name in names))

    data = (struct.pack('<If', 1, seconds) + counts(pairs) + counts(_BEFORE_CENTER)
            + struct.pack('<Iff', 0, 0.5, 0.5) + counts(_AFTER_CENTER) + bytes(4) + counts(_LAST))
    keys = b''.join(name + struct.pack('<H', 4 * sum(map(len, curves[name])))
                    + b''.join(struct.pack(f'<{len(key)}f', *key) for key in curves[name])
                    for name in (*_PLAIN, *pairs))
    return pack_record('IMAD', fid, 0, pack_string_subrecord('EDID', edid) + pack_subrecord('DNAM', data) + keys)
