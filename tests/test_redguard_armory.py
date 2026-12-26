"""The palace's arms as weapons and shields: the frames they are held in, and the wall they hang on."""
from collections import defaultdict
from types import SimpleNamespace

import numpy as np
import pytest

from tes4_export import redguard_armory as armory
from tes4_export.redguard_clutter import HELD, UNSETTLED
from tes4_export.redguard_scene import skyrim_rotation

#: A place on a halberd as it stands: the middle of its edge, out along its turned head, 106 up.
EDGE = (-7.5 * np.cos(np.radians(30.96)), -7.5 * np.sin(np.radians(30.96)), 106.0)


def test_a_halberd_is_held_by_its_shaft_edge_forward():
    """The edge comes to -X, the head up +Y from the grip, the head flat in the swing."""
    held = armory.moved(EDGE, *armory.held_frame(armory.TABLE['weapons']['ar-hlbrd']))
    assert held == pytest.approx((-7.5, 58, 0), abs=.01)


def test_a_worn_shield_faces_away_from_the_arm():
    """Its face comes to -Y, its top to -Z, and its back leans away from the arm toward the elbow."""
    frame, shift = armory.worn_frame(armory.TABLE['shields']['ar_sheld'])
    top, face, middle, elbow = (armory.moved(p, frame, shift) for p in ((0, 0, 32), (0, 1, 0), (0, 0, 0), (-10, 0, 0)))
    assert top[2] < middle[2] and face[1] < middle[1] and elbow[1] < middle[1]
    assert np.linalg.det(np.array(frame)) == pytest.approx(1)


def _run() -> SimpleNamespace:
    """An export with one of each arm on the wall and a scripted chest beside them."""
    out = defaultdict(list)
    out['STAT'] = [(f'stat:{stem}', [f'Model.MODL=palace00{chr(92) * 2}{stem}.nif']) for stem in ('ar-hlbrd', 'ar_sheld', 'ar_rack')]
    out['CELL'] = [('c', ['EditorID=RGPALACE'])]
    out['REFR'] = [(stem, [f'NAME=stat:{stem}', 'ParentCELL=c', 'PosX=-224.5', 'PosY=3020.0', 'PosZ=-111.0', 'RotX=0.04', 'RotY=6.25', 'RotZ=4.43'])
                   for stem in ('ar-hlbrd', 'ar_sheld', 'ar_rack')]
    return SimpleNamespace(out=out)


def test_the_arms_hang_where_they_hung(monkeypatch):
    """The halberd's edge is drawn at the very place, the shield is not turned, both stay put, and the rack is no arm."""
    run = _run()
    before = {fid: list(lines) for fid, lines in run.out['REFR']}
    for made in ('_weapon', '_shield'):
        monkeypatch.setattr(armory, made, lambda _run, stem, _arm: f'arm:{stem}')
    monkeypatch.setattr(armory, 'drop_unused', lambda *_a: None)
    armory.export_armory(run)
    after = dict(run.out['REFR'])
    held = armory.moved(EDGE, *armory.held_frame(armory.TABLE['weapons']['ar-hlbrd']))
    assert _drawn(after['ar-hlbrd'], held) == pytest.approx(_drawn(before['ar-hlbrd'], EDGE), abs=.02)
    assert f'RecordFlags={UNSETTLED}' in after['ar-hlbrd'] and after['ar_sheld'][2:] == before['ar_sheld'][1:] + HELD
    assert after['ar_rack'] == before['ar_rack']


def _drawn(lines: list, point: tuple) -> list:
    """Where a reference draws a place of its model."""
    held = dict(line.split('=', 1) for line in lines)
    at, turn = ([float(held[key + axis]) for axis in 'XYZ'] for key in ('Pos', 'Rot'))
    return list(np.array(point) @ np.array(skyrim_rotation(tuple(turn))) + at)
