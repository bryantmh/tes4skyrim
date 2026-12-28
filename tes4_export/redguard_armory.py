"""The arms on the palace's walls as arms: halberds and spears to fight with, and shields to carry.

Redguard draws them as scenery. Each reference now stands on the weapon or the shield itself, turned so that it hangs as it
did, and is left unsettled, so it stays there until somebody takes it.

redguard_armory.json, by model: `weapons`, each with the kind it is swung as, the degrees its head lies `turn`ed about the
shaft, the height of the `grip` on it, and Skyrim's figures; and `shields`, each with where its middle is `seat`ed on the arm.
See: docs/commentary/tes4_export_redguard.md#armory
"""

import json
import math
from dataclasses import replace
from pathlib import Path

from .record_types.common import escape_value
from .redguard_additions import line_value
from .redguard_chests import drop_unused, model_stem_of
from .redguard_clutter import hang
from .redguard_nif import model_shapes, nif_bytes
from .redguard_owners import owner_lines
from .redguard_scene import matmul, skyrim_angles, skyrim_rotation, to_skyrim_dir, transform
from .redguard_weapons import weapon_lines

#: The arms by model.
TABLE = json.loads(Path(__file__).with_name('redguard_armory.json').read_text(encoding='utf-8'))
#: The scene they all hang in.
SCENE = 'PALACE'
#: TES4's biped flag for the shield, and its general flag for heavy armor.
SHIELD_FLAG, HEAVY = 1 << 13, 0x80
#: What the meshes stage does to a two-handed weapon's axes to hang it on the back.
SHEATHED = ((-1, 0, 0), (0, 1, 0), (0, 0, -1))


def export_armory(run) -> None:
    """The records and meshes of the arms, and every one on the walls standing on them."""
    models = {fid: line_value(lines, 'Model.MODL') for fid, lines in run.out['STAT']}
    made = {stem: _weapon(run, stem, arm) for stem, arm in TABLE['weapons'].items()}
    made |= {stem: _shield(run, stem, arm) for stem, arm in TABLE['shields'].items()}
    cells = {fid: line_value(lines, 'EditorID') for fid, lines in run.out['CELL']}
    bases, count = set(), 0
    for _, lines in run.out['REFR']:
        base = line_value(lines, 'NAME')
        stem = model_stem_of(models.get(base, ''))
        if stem not in made:
            continue
        lines[lines.index(f'NAME={base}')] = f'NAME={made[stem]}'
        if stem in TABLE['weapons']:
            _rehang(lines, *held_frame(TABLE['weapons'][stem]))
        hang(lines)
        lines += owner_lines(run, 'goods', cells[line_value(lines, 'ParentCELL')], lines)
        bases.add(base)
        count += 1
    drop_unused(run, bases, models)
    print(f'[Redguard.esm] Arms on the palace walls: {count} placed, {len(made)} kinds')


def held_frame(arm: dict) -> tuple:
    """(rotation, shift) from an upright weapon to a held one: its grip at the origin, shaft on +Y, edge at -X."""
    c, s = math.cos(math.radians(arm['turn'])), math.sin(math.radians(arm['turn']))
    return ((c, 0, s), (s, 0, -c), (0, 1, 0)), (0, -arm['grip'], 0)


def worn_frame(arm: dict) -> tuple:
    """(rotation, shift) from an upright shield to Oblivion's worn one: X on the forearm, face at -Y, top at -Z."""
    c, s = math.cos(math.radians(arm['tilt'])), math.sin(math.radians(arm['tilt']))
    return ((c, s, 0), (s, -c, 0), (0, 0, -1)), tuple(arm['seat'])


def moved(point: tuple, frame: tuple, shift: tuple) -> tuple:
    """`point` in the frame, a row vector turned and then shifted."""
    return tuple(a + b for a, b in zip(transform(point, frame), shift))


def _framed(run, stem: str, frame: tuple, shift: tuple) -> bytes:
    """The NIF of the model `stem` in another frame."""
    model = run.library.model(SCENE, stem.upper())
    points = [moved(to_skyrim_dir(v), frame, shift) for v in model.vertices]
    model = replace(model, vertices=[(x, -z, y) for x, y, z in points], frames=[])
    return nif_bytes(model_shapes(model, run.library.scene_palette(SCENE), run.textures, 'RGItem'))


def _weapon(run, stem: str, arm: dict) -> str:
    """A WEAP that is the arm `stem`; its FormID."""
    frame, shift = held_frame(arm)
    rel = run.write_mesh(f'weapons\\{arm["edid"].lower()}.nif', _framed(run, stem, matmul(frame, SHEATHED), transform(shift, SHEATHED)))
    fid = run.form_id(f'weap:armory:{stem}')
    run.out['WEAP'].append((fid, weapon_lines(arm['edid'], arm['name'], rel, arm)))
    return fid


def _shield(run, stem: str, arm: dict) -> str:
    """An ARMO that is the shield `stem`, worn on the forearm and lying as it hung; its FormID."""
    worn = run.write_mesh(f'armor\\{arm["edid"].lower()}.nif', _framed(run, stem, *worn_frame(arm)))
    laid = run.write_mesh(f'items\\{stem}.nif', _framed(run, stem, ((1, 0, 0), (0, 1, 0), (0, 0, 1)), (0, 0, 0)))
    fid = run.form_id(f'armo:armory:{stem}')
    run.out['ARMO'].append((fid, [
        f'EditorID={arm["edid"]}', f'FULL={arm["name"]}', f'BMDT.BipedFlags={SHIELD_FLAG}', f'BMDT.GeneralFlags={HEAVY}',
        f'Male.BipedModel.MODL={escape_value(worn)}', f'Male.WorldModel.MODL={escape_value(laid)}',
        f'DATA.ArmorRating={arm["armor"] * 100}', f'DATA.Value={arm["value"]}', f'DATA.Weight={arm["weight"]}']))
    return fid


def _rehang(lines: list, frame: tuple, shift: tuple) -> None:
    """Turn and move a reference so the model in its new frame is drawn where the old one was."""
    turn = matmul(tuple(zip(*frame)), skyrim_rotation(tuple(float(line_value(lines, f'Rot{axis}')) for axis in 'XYZ')))
    by = transform(shift, turn)
    at = [float(line_value(lines, f'Pos{axis}')) - by[k] for k, axis in enumerate('XYZ')]
    for key, values in (('Pos', [round(v, 3) for v in at]), ('Rot', skyrim_angles(turn))):
        for axis, value in zip('XYZ', values):
            old = f'{key}{axis}='
            lines[lines.index(old + line_value(lines, old[:-1]))] = f'{old}{value}'
