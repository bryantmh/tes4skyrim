"""
Morroblivion's hand-placed map markers, copied into a hybrid vanilla master.

Morrowind authors no map markers, so an authored export synthesizes them from
its interiors' doors. Morroblivion's builders placed, named and typed 486 over
the same world; a hybrid Morrowind, Tribunal or Bloodmoon takes those instead,
each plugin the ones standing in its own exterior cells.

See: docs/commentary/tes4_export_morrowind.md#hybrid-map-markers
"""

import os

from output_layout import record_dir
from tes5_import.base.text_reader import parse_export_file

from .morrowind_world import WORLDSPACE_EDID, cell_grid
from .record_types.common import escape_value

#: Lines the copy rewrites rather than carrying over.
_DROPPED = ('Signature', 'FormID', 'ParentWRLD', 'ParentCELL')


def read_markers(export_root: str, exports) -> list:
    """Every map marker in Morroblivion's Morrowind worldspace, a later export's override winning."""
    found = {}
    for name in exports:
        folder = str(record_dir(export_root, name))
        worlds = {r['FormID'].upper() for r in _records(folder, 'WRLD') if r.get('EditorID') == WORLDSPACE_EDID}
        for rec in _records(folder, 'REFR'):
            if rec.get('MapMarker') == '1' and rec.get('ParentWRLD', '').upper() in worlds:
                found[rec['FormID'].upper()] = rec
    return [found[k] for k in sorted(found)]


def _records(folder: str, sig: str) -> list:
    """The `sig` records of one export folder; none when it has no such file."""
    path = os.path.join(folder, sig + '.txt')
    return parse_export_file(path) if os.path.isfile(path) else []


def copied_markers(markers, ctx, parent: str) -> list:
    """(FormID, lines) of each marker standing in an exterior cell the plugin itself adds, under `parent`."""
    out = []
    for rec in markers:
        grid = cell_grid(float(rec['PosX']), float(rec['PosY']))
        if grid in ctx.known_grids and not ctx.index.lookup_exterior(grid):
            lines = [f'{k}={escape_value(v)}' for k, v in rec.items() if k not in _DROPPED]
            out.append((ctx.derive('morroblivionmarker:' + rec['FormID']), lines + [f'ParentCELL={parent}']))
    return out
