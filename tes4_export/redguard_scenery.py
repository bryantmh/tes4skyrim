"""The scenery the visual overhaul adds to Stros M'Kai: cliffs, the moat's masonry, aloe to pick, and palms in the wind.

All of it goes into the overhaul's own plugin. `redguard_scenery.json` is the authored list: `bounds` ({model: its box}), `land`
([row, column, height] of each vertex the masonry moves), `paved` ([row, first, last column] under it), `water` (the names of the moat's widened
water, which the island's activators show), `walk` (the ways on the masonry, as `scene_pathgrids` joins them to Redguard's) and `placed` ([{id, model, at, turn, scale}], in the island's world),
written by the overhaul's `scenery/place.py`.
See: docs/commentary/assets_redguard_visual_overhaul.md#scenery
"""
import json
from pathlib import Path, PurePosixPath

import numpy as np

from .record_types.common import escape_value
from .redguard_pathgrid import scene_pathgrids
from .redguard_world import CELL_UNITS, HALF_CELLS

SCENERY = Path(__file__).with_name('redguard_scenery.json')
#: The game's own ingredient that a picked aloe plant gives, and how the plants' models are named.
ALOE, PLANT = 'RGItem44Aloe', 'aloe'
#: The models that Skyrim's wind moves in the overhaul, which only a TREE lets it do.
PALM = 'PALMTR'
#: What the models of the moat's water are called, and the activators of the streams they widen.
WATER, STREAM = 'moatwater', 'RGWater_island_stream'
#: The keys of a record's own box, in the order of `bounds`.
BOX = ('OBND.X1', 'OBND.Y1', 'OBND.Z1', 'OBND.X2', 'OBND.Y2', 'OBND.Z2')


def export_scenery(run, site) -> None:
    """Add the scenery's bases and references to the overhaul's plugin; `site` is the island's."""
    plugin, listed = run.overhaul, json.loads(SCENERY.read_text('utf-8'))
    picked = next(fid for fid, lines in run.out['INGR'] if f'EditorID={ALOE}' in lines)
    bases = {}
    for model, box in listed['bounds'].items():
        path = PurePosixPath(model)
        plant = path.stem.startswith(PLANT)
        bases[model] = plugin.form_id(f'scenery:{path.stem}')
        mesh = str(path.relative_to('redguard')).replace('/', chr(92))
        lines = [f'EditorID=RGScenery_{path.stem}', f'Model.MODL={escape_value(mesh)}', *(f'{key}={v}' for key, v in zip(BOX, box))]
        plugin.out['FLOR' if plant else 'STAT'].append((bases[model], lines + ['FULL=Aloe', f'PFIG={picked}'] * plant))
    for one in listed['placed']:
        spot = [f'Pos{axis}={v}' for axis, v in zip('XYZ', one['at'])] + [f'Rot{axis}={v}' for axis, v in zip('XYZ', one['turn'])]
        plugin.out['REFR'].append((plugin.form_id(f'scenery:{one["id"]}'), [f'NAME={bases[one["model"]]}',
                                   f'ParentCELL={site.cell_at(one["at"])}', *spot, f'XSCL.Scale={one["scale"]}']))
    plugin.trees = {fid: plugin.form_id(f'tree:{palette}:{name}') for (palette, name), fid in run.statics.items()
                    if fid and name.startswith(PALM)}
    streams = {line: fid for fid, lines in run.out['ACTI'] for line in lines if line.startswith(f'EditorID={STREAM}')}
    plugin.models = {streams[f'EditorID={name.replace(WATER, STREAM)}']: chr(92).join(('redguard', 'scenery', f'{name}.nif'))
                     for name in listed['water']}
    plugin.out['PGRD'] += changed_paths(run, site, listed['walk'])
    plugin.out['LAND'] += changed_land(run, site, listed)


def changed_paths(run, site, walk: dict) -> list:
    """The PGRDs of the island's cells that the ways of `walk` cross, which are Redguard.esm's own but for a cell that has none."""
    held = {fid: lines for fid, lines in run.out['PGRD']}
    owners = {next(line for line in lines if line.startswith('ParentCELL=')): fid for fid, lines in held.items()}
    out = []
    for cell, lines in scene_pathgrids(run, 'ISLAND', site, walk):
        fid = owners.get(f'ParentCELL={cell}') or run.overhaul.form_id(f'pgrd:scenery:{cell}')
        if held.get(fid) != lines:
            out.append((fid, lines))
    return out


def changed_land(run, site, listed: dict) -> list:
    """The island's LANDs with the vertices of `listed` moved, and bare ground where masonry covers them."""
    heights, bare = site.land.copy(), np.zeros(site.land.shape, bool)
    for row, col, height in listed['land']:
        heights[row, col] = height
    for row, first, last in listed['paved']:
        bare[row, first:last + 1] = True
    lands = {line: fid for fid, lines in run.out['LAND'] for line in lines if line.startswith('ParentCELL=')}
    cells = {((col + east) // 32 - HALF_CELLS, (row + north) // 32 - HALF_CELLS)
             for row, col in np.argwhere(bare | (heights != site.land)).tolist() for east in (-1, 0, 1) for north in (-1, 0, 1)}
    return [(lands[f'ParentCELL={site.cell_at(((x + .5) * CELL_UNITS, (y + .5) * CELL_UNITS, 0))}'], site.ground(heights, bare, x, y))
            for x, y in sorted(cells)]
