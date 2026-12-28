"""FO3/FNV Pip-Boy: its sidecar, its draw priority over gloves, and its Prn shapes on the forearm.

See: docs/commentary/asset_convert_falloutnv.md#pipboy-sleeves
See: docs/commentary/asset_convert_armor.md#prn-bone-local-frame
"""
import json
import time

if not hasattr(time, 'clock'):
    time.clock = time.perf_counter

import numpy as np
from asset_convert.nif.nifcore import NifFormat

from types import SimpleNamespace

from asset_convert.character.body_wrap import _grow_with_limb
from asset_convert.character.skin_retarget import bake_bone_local_shape, m44_to_np
from asset_convert.character.wearable_plan_falloutnv import uses_weight_slider
from tes5_import.base.constants import ARMA_BODY_COVERAGE_EXTRA
from tes5_import.record_types import world_falloutnv
from tes5_import.record_types.equipment import arma_priority
from tes5_import.record_types.equipment_falloutnv import arma_coverage_table, write_armor_sidecar

_HANDS, _FOREARMS, _BODY = 1 << 3, 1 << 4, 1 << 2


def test_forearm_piece_draws_over_glove_coverage():
    """A piece worn on the forearms alone outranks a glove claiming them as coverage; body and gloves keep 5 and 10."""
    assert arma_priority(_FOREARMS) == 11
    assert arma_priority(_HANDS | _FOREARMS) == 10
    assert arma_priority(_HANDS) == 10
    assert arma_priority(_BODY | _FOREARMS) == 5


def test_fallout_hand_pieces_leave_the_forearm_to_the_pipboy(monkeypatch):
    """A FO3/FNV glove covers no forearm (the Pip-Boy Glove hid the Pip-Boy); other games' gloves still do."""
    own = arma_coverage_table(ARMA_BODY_COVERAGE_EXTRA)
    assert (own[3], own[29]) == ([4], [30])
    monkeypatch.setattr(world_falloutnv, '_IS_FALLOUT_SOURCE', [True])
    table = arma_coverage_table(ARMA_BODY_COVERAGE_EXTRA)
    assert table[3] == table[29] == [] and table[2] == [4, 30]


def test_pipboy_takes_weight_variants_and_a_fallout_weapon_does_not():
    """FO3/FNV (DNAM.DR) bit 6 is the Pip-Boy and bit 5 the weapon; in TES4 bit 5 is the foot."""
    assert uses_weight_slider({'BMDT.BipedFlags': '64', 'DNAM.DR': '0'})
    assert not uses_weight_slider({'BMDT.BipedFlags': '32', 'DNAM.DR': '0'})
    assert uses_weight_slider({'BMDT.BipedFlags': '32'})
    assert not uses_weight_slider({'BMDT.BipedFlags': '64'})


def test_armor_sidecar_lists_pipboys_and_unclaimed_addon_slots(tmp_path):
    """Pip-Boys (bit 6) are listed by local id; an outfit leaving addon slots unclaimed carries that mask."""
    records = [{'FormID': '00015038', 'BMDT.BipedFlags': '64'},
               {'FormID': '00025B83', 'BMDT.BipedFlags': '8'},
               {'FormID': '00075201', 'BMDT.BipedFlags': '4'}]
    unclaimed = {'00075201': _HANDS}.get
    path = write_armor_sidecar(records, str(tmp_path), 'Fallout3.esm', ['Skyrim.esm'], lambda r: unclaimed(r['FormID'], 0))
    with open(path, encoding='utf-8') as f:
        doc = json.load(f)
    assert doc['version'] == 1
    assert [p['id'] for p in doc['pipboys']] == ['015038']
    assert [(a['id'], a['slots']) for a in doc['addon_slots']] == [('075201', _HANDS)]
    assert write_armor_sidecar(records[1:2], str(tmp_path / 'none'), 'Fallout3.esm', ['Skyrim.esm'], lambda r: 0) == ''


def _piece():
    """root -> node (offset 10 on x) -> one-triangle shape at the node's origin."""
    root, node, shape, data = NifFormat.NiNode(), NifFormat.NiNode(), NifFormat.NiTriShape(), NifFormat.NiTriShapeData()
    for n in (root, node, shape):
        n.rotation.set_identity()
        n.scale = 1.0
    node.translation.x = 10.0
    data.num_vertices = 3
    data.vertices.update_size()
    for v, (x, y) in zip(data.vertices, ((0, 0), (1, 0), (0, 1))):
        v.x, v.y, v.z = float(x), float(y), 0.0
    shape.data = data
    root.add_child(node)
    node.add_child(shape)
    return root, node, shape


def test_bone_local_prn_shape_lands_along_its_rotated_bone_and_moves_to_root():
    """Verts in the bone's own frame come out as upright offsets from the Skyrim bone; the shape becomes a root child."""
    root, node, shape = _piece()
    frame = np.eye(4)
    frame[:3, :3] = [[0, 0, -1], [0, 1, 0], [1, 0, 0]]
    frame[3, :3] = [-20.0, 0.0, 80.0]
    bone = np.eye(4)
    bone[3, :3] = [-25.0, 0.0, 75.0]
    bake_bone_local_shape(shape, bone, root, frame)
    first = shape.data.vertices[0]
    world = np.array([first.x, first.y, first.z]) + m44_to_np(shape.get_transform(root))[3, :3]
    assert np.allclose(world, [-20.0, 0.0, 70.0])
    assert any(c is shape for c in root.children)
    assert not any(c is shape for c in node.children)


def _ring(radius, z, n=12):
    """`n` points on a circle of `radius` about the z axis at height `z`."""
    a = np.linspace(0, 2 * np.pi, n, endpoint=False)
    return np.stack([radius * np.cos(a), radius * np.sin(a), np.full(n, z)], axis=1)


def test_rigid_piece_grows_with_the_limb_it_encloses():
    """A rigid ring around a limb whose _1 radius is 1.5x its _0 one scales out 1.5x about the limb axis."""
    limb0 = np.vstack([_ring(2.0, z) for z in (-3.0, 0.0, 3.0)])
    field = SimpleNamespace(dst=[limb0, limb0 * [1.5, 1.5, 1.0]])
    root, shape, data = NifFormat.NiNode(), NifFormat.NiTriShape(), NifFormat.NiTriShapeData()
    for n in (root, shape):
        n.rotation.set_identity()
        n.scale = 1.0
    shape.translation.z = 1.0
    piece = np.vstack([_ring(4.0, z) for z in (-3.0, 1.0)])
    data.num_vertices = len(piece)
    data.vertices.update_size()
    for v, (x, y, z) in zip(data.vertices, piece):
        v.x, v.y, v.z = x, y, z
    shape.data = data
    root.add_child(shape)
    assert _grow_with_limb(field, [(shape, root)], np.eye(4)[[2, 0, 1, 3]]) == 1
    out = np.array([[v.x, v.y, v.z] for v in shape.data.vertices])
    assert np.allclose(np.linalg.norm(out[:, :2], axis=1), 6.0)
    assert np.allclose(out[:, 2], piece[:, 2])
