"""Redguard's silverware, small baskets, bottles and mugs as things the player picks up, each worth what Skyrim's own is worth.

Redguard draws them as scenery. Each unscripted one, and each of a script the table lets through, stands on a MISC with a
mesh of its own, so the mesh stage gives it physics and the scenery that stays keeps none.

redguard_clutter.json: `items` by model (name, value, weight, the `scripts` it may carry, and `stands`, the radius and
height of the larger Skyrim mesh the visual overhaul draws; or what it `is`, an item made elsewhere), the start of the `cell`s
it counts in, `silent` when its script only has Cyrus speak and goes, and `hung` when nothing holds it up. Also
what is `moved` apart on a shelf, and the `gold` in each of the treasure `piles`, and what is `taken`: by script, the item (or the `purse`) that stands
where Redguard's script handed one over, and how it is `laid`.
See: docs/commentary/tes4_export_redguard.md#clutter
"""

import json
import math
import re
from dataclasses import replace
from pathlib import Path

from .record_types.common import escape_value
from .redguard_additions import form_named, line_value
from .redguard_chests import drop_unused, model_stem_of
from .redguard_containers import leveled
from .redguard_creatures import UNSETTLED
from .redguard_furniture import CELL_NAME
from .redguard_items import GOLD
from .redguard_script import TELLS_BLOWS, papyrus_lines
from .redguard_nif import model_shapes, nif_bytes
from .redguard_owners import owner_lines
from .redguard_scene import skyrim_rotation, to_skyrim_dir

#: The things and the ones moved.
TABLE = json.loads(Path(__file__).with_name('redguard_clutter.json').read_text(encoding='utf-8'))
#: The scripts that only hand Cyrus their object, whose work an item of the engine's does.
TAKEN = TABLE['taken']
#: Skyrim's medium coin purse, and the sound of taking one.
PURSE_MESH, PURSE_SOUND = f'Plants{chr(92)}CoinBagMed.nif', 'Skyrim:0899AE'
#: The palette an item is drawn through when it names no `palette`.
PALETTE = 'ISLAND'
#: Skyrim's own way to keep a hung thing up, with the return to its place that Oblivion.esm's scripts add.
HELD = papyrus_lines('TES4_HoldOnLoad', [('havokOnZKey', 'bool', '1')])


def export_clutter(run, replaced: dict) -> None:
    """Stand every one of the table's models on its MISC, and the taken things (`replaced`: {reference: script}) on their items."""
    models = {fid: line_value(lines, 'Model.MODL') for kind in ('STAT', 'ACTI') for fid, lines in run.out[kind]}
    cells = {fid: line_value(lines, 'EditorID') for fid, lines in run.out['CELL']}
    made, bases, count = {}, _take(run, {fid: TAKEN[script] for fid, script in replaced.items() if script in TAKEN}), 0
    for _, lines in run.out['REFR']:
        base = line_value(lines, 'NAME')
        stem = model_stem_of(models.get(base, ''))
        how = TABLE['items'].get(stem)
        cell = cells.get(line_value(lines, 'ParentCELL'), '')
        if how is None or line_value(lines, 'Papyrus.Script') not in ('', *how.get('scripts', ())) or not cell.startswith(how.get('cell', '')):
            continue
        if stem not in made:
            made[stem] = (_carried(run, how['is']), []) if 'is' in how else _item(run, CELL_NAME.match(cell)[1], stem, how)
        lines[lines.index(f'NAME={base}')] = f'NAME={made[stem][0]}'
        if 'is' in how or how.get('silent'):
            lines[:] = [ln for ln in lines if not ln.startswith('Papyrus.')]
        _set_down(lines, cell, how, made[stem][1])
        if how.get('hung'):
            hang(lines)
        lines += owner_lines(run, 'goods', cell, lines)
        bases.add(base)
        count += 1
    drop_unused(run, bases, models)
    print(f'[Redguard.esm] Things to pick up: {count} placed, {sum(s in TAKEN for s in replaced.values())} once handed over, {len(made)} kinds; {_fill_piles(run)} treasure piles')


def _take(run, things: dict) -> set:
    """Stand each reference of `things` ({FormID: its entry of TAKEN}) on its item; the bases they stood on.

    See: docs/commentary/tes4_export_redguard.md#taken
    """
    bases = set()
    for lines, how in ((lines, things[fid]) for fid, lines in run.out['REFR'] if fid in things):
        base = line_value(lines, 'NAME')
        bases.add(base)
        lines[lines.index(f'NAME={base}')] = f'NAME={_purse(run, how["purse"]) if "purse" in how else form_named(run, how["is"])}'
        if 'laid' in how:
            _lay(lines, *how['laid'])
        _shift(lines, (0.0, 0.0, how.get('up', 0.0)))
        if 'purse' not in how:
            hang(lines)
    return bases


def _purse(run, amounts: list) -> str:
    """The FLOR of Skyrim's coin purse that gives one of `amounts` of gold, made once; its FormID."""
    fid = run.form_id('flor:purse')
    if all(made != fid for made, _ in run.out['FLOR']):
        gold = leveled(run, 'RGLooseGold', 0, 0, [(GOLD, n) for n in amounts])
        run.out['FLOR'].append((fid, ['EditorID=RGCoinPurse', 'FULL=Gold', f'Skyrim.GroundModel={escape_value(PURSE_MESH)}',
                                      f'PFIG={gold}', f'SNAM={PURSE_SOUND}']))
    return fid


def _lay(lines: list, along: float, up: float) -> None:
    """Lay an item whose length is its Y axis the way the model standing on its Z axis lay, moved `along` it and `up`."""
    x, y, _ = skyrim_rotation(tuple(float(line_value(lines, f'Rot{axis}')) for axis in 'XYZ'))[2]
    for axis, value in zip('XYZ', (0.0, 0.0, math.atan2(x, y) % math.tau)):
        lines[lines.index(f'Rot{axis}={line_value(lines, f"Rot{axis}")}')] = f'Rot{axis}={value}'
    _shift(lines, (x * along, y * along, up))


def _shift(lines: list, by: tuple) -> None:
    """Move a reference `by` (x, y, z)."""
    for axis, step in zip('XYZ', by):
        old = line_value(lines, f'Pos{axis}')
        lines[lines.index(f'Pos{axis}={old}')] = f'Pos{axis}={round(float(old) + step, 3)}'


def hang(lines: list) -> None:
    """Hold a reference where it is until it is hit, grabbed or taken.

    See: docs/commentary/tes4_export_redguard.md#clutter
    """
    flags = int(line_value(lines, 'RecordFlags') or 0) | UNSETTLED
    lines[:] = [f'RecordFlags={flags}', *(ln for ln in lines if not ln.startswith('RecordFlags=')), *HELD]


def _fill_piles(run) -> int:
    """Give each treasure pile its gold, once, and the scenery it is afterwards; how many there are.

    See: docs/commentary/tes4_export_redguard.md#carry-limits
    """
    scenery = {line_value(lines, 'Model.MODL'): fid for fid, lines in run.out['STAT']}
    models = {fid: line_value(lines, 'Model.MODL') for fid, lines in run.out['ACTI']}
    piles = [lines for _, lines in run.out['REFR'] if line_value(lines, 'Papyrus.Script') == TABLE['piles']['script']]
    for lines in piles:
        emptied = scenery[models[line_value(lines, 'NAME')]]
        lines[:] = [ln for ln in lines if not ln.startswith('Papyrus.')] + papyrus_lines('RGTreasurePile', [
            ('Gold', 'object', GOLD), ('Amount', 'int', str(TABLE['piles']['gold'])), ('Emptied', 'object', emptied)])
    return len(piles)


def _carried(run, edid: str) -> str:
    """The item `edid`, made already."""
    return next(fid for kind in ('ALCH', 'INGR', 'MISC') for fid, lines in run.out[kind] if line_value(lines, 'EditorID') == edid)


def _item(run, scene: str, stem: str, how: dict) -> tuple:
    """(MISC FormID, the points of the model `scene` holds in Skyrim's axes), its mesh written."""
    model = run.library.model(scene, stem.upper())
    points = [to_skyrim_dir(v) for v in model.vertices]
    if 'stands' in how:
        model = replace(model, vertices=grounded(model.vertices, points))
    rel = run.write_mesh(f'items\\{stem}.nif', nif_bytes(model_shapes(model, how.get('palette', PALETTE), run.textures, 'RGItem')))
    fid = run.form_id(f'misc:clutter:{stem}')
    run.out['MISC'].append((fid, [f'EditorID=RGClutter{re.sub(r"[^A-Za-z]", "", how["name"])}', f'FULL={how["name"]}',
                                  f'Model.MODL={escape_value(rel)}', f'DATA.Value={how["value"]}',
                                  f'DATA.Weight={how["weight"]}', *(TELLS_BLOWS if 'scripts' in how and not how.get('silent') else ())]))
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
