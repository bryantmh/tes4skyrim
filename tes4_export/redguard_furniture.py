"""Redguard's chairs, benches and beds as furniture people sit and sleep on.

Redguard draws them as scenery. Each upright one stands on a FURN whose mesh is the model with its floor at zero and
Oblivion's entry markers (BSFurnitureMarker), which the converter turns into Skyrim's seats. A bed belongs to whoever
lives there. redguard_furniture.json gives each model's name, seat (`at`, x and y), the way its user faces (`facing`,
degrees; a sleeper's head to feet), the height its user's root stands at (`floor`) and a seat brought down (`lowered`:
from, to, by).
See: docs/commentary/tes4_export_redguard.md#furniture
"""

import json
import math
import re
from dataclasses import replace
from pathlib import Path

from asset_convert.nif.furniture_markers import SIT_FRONT_DIST, SIT_SIDE_DIST
from asset_convert.nif.nifcore import NifFormat

from .record_types.common import escape_value
from .redguard_additions import line_value
from .redguard_chests import drop_unused, model_stem_of
from .redguard_nif import model_shapes, nif_bytes

#: The models and the beds' owners.
TABLE = json.loads(Path(__file__).with_name('redguard_furniture.json').read_text(encoding='utf-8'))
#: TES4 FURN MNAM flags: sat on, slept in.
SIT, SLEEP = 0x40000000, 0x80000000
#: A bed's entries, one a side: Oblivion's position ref, the approach's turn from the user's facing, its distance.
BED_ENTRIES = ((1, 90, 80.0), (2, -90, 80.0))
#: A seat's entries: both sides and the front.
SEAT_ENTRIES = ((11, 90, SIT_SIDE_DIST), (12, -90, SIT_SIDE_DIST), (14, 180, SIT_FRONT_DIST))
#: A reference turned more than this about X or Y (radians) has fallen over: it stays scenery.
UPRIGHT = 0.1
#: An owner's `near` spot is within this of the bed.
NEAR = 64.0
#: A cell's EditorID: `RG`, its scene, and an exterior cell's grid.
CELL_NAME = re.compile(r'RG(.+?)(?:XN?\d+YN?\d+)?$')


def export_furniture(run) -> None:
    """Stand every upright chair, bench and bed on its FURN, and give the beds their owners."""
    models = {fid: line_value(lines, 'Model.MODL') for kind in ('STAT', 'ACTI') for fid, lines in run.out[kind]}
    cells = {fid: line_value(lines, 'EditorID') for fid, lines in run.out['CELL']}
    made, left, count = {}, set(), 0
    for _, lines in run.out['REFR']:
        base = line_value(lines, 'NAME')
        how = TABLE['models'].get(model_stem_of(models.get(base, '')))
        if how is None or not _is_upright(lines):
            continue
        cell, model = cells[line_value(lines, 'ParentCELL')], models[base]
        if model not in made:
            made[model] = _furniture(run, CELL_NAME.match(cell)[1], model)
        left.add(base)
        _stand(lines, made[model], how['floor'])
        if 'sleep' in how:
            lines += owner_lines(run, cell, lines)
        count += 1
    drop_unused(run, left, models)
    print(f'[Redguard.esm] Furniture: {count} placed, {len(made)} kinds')


def _is_upright(lines: list) -> bool:
    """Whether a reference stands on its feet."""
    return all(abs(math.remainder(float(line_value(lines, f'Rot{axis}')), math.tau)) < UPRIGHT for axis in 'XY')


def _stand(lines: list, base: str, floor: float) -> None:
    """Point a reference at `base`, moved to the model's new origin, its user's floor."""
    lines[lines.index(f'NAME={line_value(lines, "NAME")}')] = f'NAME={base}'
    height = line_value(lines, 'PosZ')
    lines[lines.index(f'PosZ={height}')] = f'PosZ={float(height) + floor}'


def owner_lines(run, cell: str, lines: list) -> list:
    """The owner of a bed in `cell`: the first the table gives there, by the spot it names if it names one."""
    at = [float(line_value(lines, f'Pos{axis}')) for axis in 'XY']
    owner = next((o['owner'] for o in TABLE['owners']
                  if o['cell'] == cell and math.dist(o.get('near', at), at) < NEAR), None)
    return [f'XOWN.Owner={fid}' for fid, npc in run.out['NPC_'] if line_value(npc, 'EditorID') == owner]


def _furniture(run, scene: str, model: str) -> str:
    """The FURN of a model, as `scene` draws it, and its mesh; its FormID."""
    palette, stem = (part.split('.')[0] for part in re.split(r'\\+', model))
    how = TABLE['models'][stem]
    shapes = model_shapes(grounded(run.library.model(scene, stem.upper()), how), palette.upper(), run.textures)
    rel = run.write_mesh(f'furniture\\{palette}_{stem}.nif', nif_bytes(shapes, extra=entry_markers(how)))
    fid = run.form_id(f'furn:{palette}:{stem}')
    run.out['FURN'].append((fid, [f'EditorID=RGFurn_{palette}_{stem}', f'FULL={how["name"]}',
                                  f'Model.MODL={escape_value(rel)}', f'MNAM.Flags={SLEEP if "sleep" in how else SIT}']))
    return fid


def grounded(model, how: dict):
    """The model with its user's floor at zero and its seat brought down; Redguard's y points down."""
    low, high, by = how.get('lowered', (0, 0, 0))
    return replace(model, vertices=[(x, y + how['floor'] + (by if low < -y < high else 0), z)
                                    for x, y, z in model.vertices])


def entry_markers(how: dict):
    """The BSFurnitureMarker of where a user stands before sitting or lying down."""
    entries = BED_ENTRIES if 'sleep' in how else SEAT_ENTRIES
    block = NifFormat.BSFurnitureMarker()
    block.num_positions = len(entries)
    block.positions.update_size()
    for spot, (ref, turn, reach) in zip(block.positions, entries):
        way = math.radians(how['facing'] + turn) % math.tau
        spot.offset.x = how['at'][0] - reach * math.sin(way)
        spot.offset.y = how['at'][1] - reach * math.cos(way)
        spot.orientation = round(way * 1000)
        spot.position_ref_1 = spot.position_ref_2 = ref
    return block
