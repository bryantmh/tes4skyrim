"""Placements the author lost: a position outside any world.

See: docs/commentary/tes5_import_world.md#a-placement-outside-the-world
"""
from ..overrides.ref_state import INITIALLY_DISABLED
from .common import get_float, get_int

#: No authored cell of any source game reaches this far from the origin.
_EDGE_OF_ANY_WORLD = 1_000_000


def placement_flags(rec: dict) -> int:
    """The record flags of a placed reference: its own, and Initially Disabled when it stands outside any world."""
    inside = all(abs(get_float(rec, axis)) < _EDGE_OF_ANY_WORLD for axis in ('PosX', 'PosY', 'PosZ'))
    return get_int(rec, 'RecordFlags') | (0 if inside else INITIALLY_DISABLED)
