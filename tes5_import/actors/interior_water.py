"""The visible water of an interior cell: Skyrim draws none from the cell's Has Water flag, only a placed plane.

See: docs/commentary/tes5_import_landscape.md#interior-water-plane
"""

import struct

from ..base.master_export import values_of
from ..base.text_reader import get_float, get_formid, get_int, get_str
from ..base.writer import pack_formid_subrecord, pack_obnd, pack_record, pack_string_subrecord, pack_subrecord
from ..record_types.common import water_activator_fields
from ..record_types.region import default_water
from ..record_types.world import cell_water_height
from .lava_placement import is_lava_watr

_INTERIOR_WITH_WATER = 0x03
_PERSISTENT = 0x400
#: Skyrim's own still water plane, and its side.
_PLANE_MESH, _PLANE_SIDE = 'Water\\Water2048.nif', 2048.0
#: How far a room piece may reach past its own origin.
_ROOM_REACH = 1024.0
#: A placement farther out than this is a stray, not part of the cell.
_FARTHEST = 131072.0
#: The largest scale a reference takes.
_MAX_SCALE = 10.0


class InteriorWater:
    """Gives each wet interior one water plane over its whole extent, at its authored height."""

    def __init__(self, by_type: dict, master_export, writer):
        """Find the lava waters and the bases that are water already, the masters' too."""
        def rows(*sigs):
            """The masters' records of `sigs`, then this plugin's."""
            return [*values_of(master_export, *sigs), *(rec for sig in sigs for rec in by_type.get(sig, ()))]
        self._writer = writer
        self._lava = {get_formid(rec, 'FormID') for rec in rows('WATR') if is_lava_watr(rec)}
        self._water_bases = {get_formid(rec, 'FormID') for rec in rows('ACTI', 'PWAT') if get_str(rec, 'DNAM.Water')}
        self._planes = {}
        self.placed = 0

    def refrs_for(self, cell_rec: dict, refs: list) -> list:
        """The cell's plane as a list of REFR records; none when it is dry, lava, empty or places water itself."""
        water = get_formid(cell_rec, 'XCWT.Water') or default_water()
        if get_int(cell_rec, 'DATA.Flags') & _INTERIOR_WITH_WATER != _INTERIOR_WITH_WATER or water in self._lava:
            return []
        span = _extent(refs)
        if span is None or any(get_formid(ref, 'NAME') in self._water_bases for ref in refs):
            return []
        x, y, scale = span
        subs = pack_formid_subrecord('NAME', self._plane(water))
        subs += pack_subrecord('XSCL', struct.pack('<f', scale))
        subs += pack_subrecord('DATA', struct.pack('<6f', x, y, cell_water_height(cell_rec), 0.0, 0.0, 0.0))
        self.placed += 1
        refr_fid = self._writer.derive_formid('INTERIOR_WATER_REFR', get_formid(cell_rec, 'FormID'))
        return [pack_record('REFR', refr_fid, _PERSISTENT, subs)]

    def _plane(self, water: int) -> int:
        """The activator drawing the WATR `water`, written once per plugin."""
        if water not in self._planes:
            half = int(_PLANE_SIDE / 2)
            self._planes[water] = self._writer.derive_formid('INTERIOR_WATER', water)
            subs = pack_string_subrecord('EDID', f'TES4InteriorWater{water:08X}')
            subs += pack_obnd(-half, -half, 0, half, half, 0) + pack_string_subrecord('MODL', _PLANE_MESH)
            self._writer.add_record('ACTI', pack_record('ACTI', self._planes[water], 0,
                                                        subs + water_activator_fields(water)))
        return self._planes[water]


def _extent(refs: list):
    """(center x, center y, plane scale) covering the cell's placements; None when it has none."""
    spots = [(get_float(ref, 'PosX'), get_float(ref, 'PosY')) for ref in refs]
    spots = [spot for spot in spots if max(abs(spot[0]), abs(spot[1])) < _FARTHEST]
    if not spots:
        return None
    xs, ys = zip(*spots)
    side = max(max(xs) - min(xs), max(ys) - min(ys)) + 2 * _ROOM_REACH
    return (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, min(_MAX_SCALE, side / _PLANE_SIDE)
