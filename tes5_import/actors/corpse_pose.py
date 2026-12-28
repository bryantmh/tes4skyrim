"""The pose a placed corpse keeps: the ragdoll data (XRGD) of its reference.

See: docs/commentary/tes4_export_redguard.md#corpse-poses
"""
import struct

from ..base.text_reader import get_str
from ..base.writer import pack_subrecord

#: The body part of each ragdoll bone of a person, in the order all 434 posed corpses of people in Skyrim.esm have them.
PARTS = (2, 8, 9, 10, 14, 15, 16, 2, 3, 4, 0, 1, 11, 12, 13, 5, 6, 7)


def ragdoll_subrecord(rec: dict) -> bytes:
    """XRGD from `Ragdoll`, a person's 18 bones as x,y,z and three angles from the parent bone; b'' without one."""
    rows = [tuple(map(float, row.split(','))) for row in get_str(rec, 'Ragdoll').split(';') if row]
    return pack_subrecord('XRGD', b''.join(struct.pack('<I6f', part, *row) for part, row in zip(PARTS, rows, strict=True))) if rows else b''
