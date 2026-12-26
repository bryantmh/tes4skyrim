"""Redguard's silverware, baskets, bottles and mugs as things the player picks up, each worth what Skyrim's own is worth.

Redguard draws them as scenery. Each unscripted one, and each of a script the table lets through, stands on a MISC with a
mesh of its own, so the mesh stage gives it physics and the scenery that stays keeps none.

redguard_clutter.json: `items` by model (name, value, weight, the `scripts` it may carry, and `stands`, the radius and
height of the larger Skyrim mesh the visual overhaul draws; or what it `is`, a potion the player already carries), `owners` by cell, and what is `moved` apart on a shelf.
See: docs/commentary/tes4_export_redguard.md#clutter
"""

import json
import math
import re
from dataclasses import replace
from pathlib import Path

from .record_types.common import escape_value
from .redguard_additions import line_value
from .redguard_chests import drop_unused, model_stem_of
from .redguard_furniture import CELL_NAME
from .redguard_script import TELLS_BLOWS
from .redguard_nif import model_shapes, nif_bytes
from .redguard_scene import skyrim_rotation, to_skyrim_dir

#: The things, their owners and the ones moved.
TABLE = json.loads(Path(__file__).with_name('redguard_clutter.json').read_text(encoding='utf-8'))
#: The palette every item is drawn through.
PALETTE = 'ISLAND'


def export_clutter(run) -> None:
    """Stand every one of the table's models on its MISC."""
    models = {fid: line_value(lines, 'Model.MODL') for kind in ('STAT', 'ACTI') for fid, lines in run.out[kind]}
    cells = {fid: line_value(lines, 'EditorID') for fid, lines in run.out['CELL']}
    owners = {line_value(lines, 'EditorID'): fid for fid, lines in run.out['NPC_']}
    made, bases, count = {}, set(), 0
    for _, lines in run.out['REFR']:
        base = line_value(lines, 'NAME')
        stem = model_stem_of(models.get(base, ''))
        how = TABLE['items'].get(stem)
        if how is None or line_value(lines, 'Papyrus.Script') not in ('', *how.get('scripts', ())):
            continue
        cell = cells[line_value(lines, 'ParentCELL')]
        if stem not in made:
            made[stem] = (_carried(run, how['is']), []) if 'is' in how else _item(run, CELL_NAME.match(cell)[1], stem, how)
        lines[lines.index(f'NAME={base}')] = f'NAME={made[stem][0]}'
        _set_down(lines, cell, how, made[stem][1])
        owner = owners.get(TABLE['owners'].get(cell))
        lines += [f'XOWN.Owner={owner}'] if owner else []
        bases.add(base)
        count += 1
    drop_unused(run, bases, models)
    print(f'[Redguard.esm] Things to pick up: {count} placed, {len(made)} kinds')


def _carried(run, edid: str) -> str:
    """The potion `edid`, made already for the player's own things."""
    return next(fid for fid, lines in run.out['ALCH'] if line_value(lines, 'EditorID') == edid)


def _item(run, scene: str, stem: str, how: dict) -> tuple:
    """(MISC FormID, the points of the model `scene` holds in Skyrim's axes), its mesh written."""
    model = run.library.model(scene, stem.upper())
    points = [to_skyrim_dir(v) for v in model.vertices]
    if 'stands' in how:
        model = replace(model, vertices=grounded(model.vertices, points))
    rel = run.write_mesh(f'items\\{stem}.nif', nif_bytes(model_shapes(model, PALETTE, run.textures, 'RGItem')))
    fid = run.form_id(f'misc:clutter:{stem}')
    run.out['MISC'].append((fid, [f'EditorID=RGClutter{re.sub(r"[^A-Za-z]", "", how["name"])}', f'FULL={how["name"]}',
                                  f'Model.MODL={escape_value(rel)}', f'DATA.Value={how["value"]}',
                                  f'DATA.Weight={how["weight"]}', *(TELLS_BLOWS if 'scripts' in how else ())]))
    return fid, points


def grounded(vertices: list, points: list) -> list:
    """`vertices` (`points` in Skyrim's axes) with the middle of the foot at the origin."""
    x, y = ((min(p[k] for p in points) + max(p[k] for p in points)) / 2 for k in range(2))
    foot = min(p[2] for p in points)
    return [(v[0] - x, v[1] + foot, v[2] - y) for v in vertices]


def _set_down(lines: list, cell: str, how: dict, points: list) -> None:
    """Move a reference: apart from its neighbors, and so the larger mesh of `stands` rests where the model rested."""
    at = [float(line_value(lines, f'Pos{axis}')) for axis in 'XYZ']
    by = next((m['by'] for m in TABLE['moved'] if m['cell'] == cell and math.dist(m['from'], at[:2]) < 1
               and abs(m.get('height', at[2]) - at[2]) < 1), (0, 0))
    if 'stands' in how:
        turn = skyrim_rotation(tuple(float(line_value(lines, f'Rot{axis}')) for axis in 'XYZ'))
        at = standing(at, turn, points, how['stands'])
    for axis, value in zip('XYZ', (at[0] + by[0], at[1] + by[1], at[2])):
        lines[lines.index(f'Pos{axis}={line_value(lines, f"Pos{axis}")}')] = f'Pos{axis}={round(value, 3)}'


def standing(at: list, turn: tuple, points: list, stands: list) -> list:
    """Where a round body of `stands` (radius, height), its foot at its origin, rests where the model of `points` rests at
    `at`, both turned by `turn` (row vectors)."""
    turned = [[sum(p[k] * turn[k][axis] for k in range(3)) for axis in range(3)] for p in points]
    middle = [(min(p[k] for p in turned) + max(p[k] for p in turned)) / 2 for k in range(2)]
    up, (radius, height) = turn[2], stands
    lowest = min(0.0, height * up[2]) - radius * math.sqrt(max(0.0, 1 - up[2] ** 2))
    return [at[0] + middle[0] - up[0] * height / 2, at[1] + middle[1] - up[1] * height / 2,
            at[2] + min(p[2] for p in turned) - lowest]
