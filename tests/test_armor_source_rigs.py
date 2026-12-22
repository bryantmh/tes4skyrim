"""Armor fits against its own source rig: head gear's head origin and Morrowind's extra skin bones.

See: docs/commentary/asset_convert_armor.md#head-gear-fit
"""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pytest

from asset_convert import paths
from asset_convert.character import head_fit, wearable_plan
from asset_convert.character.body_wrap import authored_head, head_origin
from asset_convert.character.source_head import fit_race, read_head
from asset_convert.character.wrap_mesh import read_nif
from asset_convert.character.skin_retarget import (SKEL_MORROWIND, SKEL_OBLIVION, SKEL_SKYRIM_FEMALE,
                                                   SKEL_SKYRIM_MALE, load_skeleton)
from asset_convert.character.skyrim_overrides_falloutnv import bone_map_for
from asset_convert.havok.extract_skeleton_bones import with_beast_tail, with_body_binds


def _at(x, y, z) -> np.ndarray:
    """A 4x4 row-vector transform translated to (x, y, z)."""
    m = np.eye(4)
    m[3, :3] = (x, y, z)
    return m


def _skin_transform(m: np.ndarray) -> SimpleNamespace:
    """A stand-in pyffi SkinTransform holding 4x4 `m`."""
    r = m[:3, :3]
    rotation = SimpleNamespace(**{f'm_{i + 1}{j + 1}': r[i, j] for i in range(3) for j in range(3)})
    return SimpleNamespace(rotation=rotation, scale=1.0,
                           translation=SimpleNamespace(x=m[3, 0], y=m[3, 1], z=m[3, 2]))


def test_head_origin_reads_the_source_rig_head():
    """The rig's Bip01 Head translation; the default when the rig has no head."""
    assert head_origin({'Bip01 Head': _at(1, 2, 118)}, None).tolist() == [1, 2, 118]
    assert head_origin({}, 'fallback') == 'fallback'


def test_oblivion_rig_head_is_the_fit_origin():
    """Oblivion's own head is the origin head_fit was built about, so Oblivion head gear is unchanged."""
    if not head_fit.fit_available(False) or not load_skeleton(SKEL_OBLIVION):
        pytest.skip('head fit or Oblivion skeleton table not generated')
    np.testing.assert_allclose(head_origin(load_skeleton(SKEL_OBLIVION), None), head_fit._get(False).o_ob,
                               atol=1e-3)


def test_morrowind_rig_head_sits_higher_than_oblivions():
    """Morrowind's head is several units above Oblivion's: fitted about Oblivion's, helmets floated."""
    mw, ob = load_skeleton(SKEL_MORROWIND[False]), load_skeleton(SKEL_OBLIVION)
    if not mw or not ob:
        pytest.skip('skeleton tables not generated')
    assert head_origin(mw, None)[2] - head_origin(ob, None)[2] > 5.0


def test_beast_tail_keeps_its_offset_from_the_pelvis():
    """Tail bones move with the human pelvis; other beast bones are not copied."""
    pelvis = 'NPC Pelvis [Pelv]'
    beast = {pelvis: _at(0, 0, 60), 'TailBone01': _at(0, -5, 58), 'NPC Head [Head]': _at(0, 0, 120)}
    human = {pelvis: _at(0, 1, 64), 'NPC Head [Head]': _at(0, 0, 125)}
    out = with_beast_tail(human, beast)
    np.testing.assert_allclose(np.array(out['TailBone01'])[3, :3], [0, -4, 62])
    assert out['NPC Head [Head]'] is human['NPC Head [Head]']


@pytest.mark.parametrize('table', [SKEL_SKYRIM_MALE, SKEL_SKYRIM_FEMALE])
def test_skyrim_tables_carry_the_beast_tail(table):
    """Both generated Skyrim tables hold the tail bones a beast-race Morrowind robe binds to."""
    bones = load_skeleton(table)
    if not bones:
        pytest.skip('Skyrim skeleton table not generated')
    assert {'TailBone01', 'TailBone02', 'TailBone03', 'TailBone04'} <= set(bones)


def test_body_binds_replace_the_skeleton_pose():
    """A bone a body mesh skins takes that mesh's bind; other bones keep the skeleton's."""
    bind = _at(1, 2, 3)
    bind[:3, :3] *= 2.0
    shape = SimpleNamespace(skin_instance=SimpleNamespace(data=SimpleNamespace(
        skin_transform=_skin_transform(np.eye(4)),
        bone_list=[SimpleNamespace(skin_transform=_skin_transform(np.linalg.inv(bind)))])))
    with patch('asset_convert.havok.extract_skeleton_bones.slot_shapes',
               return_value=[SimpleNamespace(shape=shape, bones=['Hand'])]):
        out = with_body_binds({'Hand': _at(0, 0, 0), 'Head': _at(0, 0, 9)}, ['hands.nif'])
    np.testing.assert_allclose(out['Hand'], bind, atol=1e-9)
    assert out['Head'].tolist() == _at(0, 0, 9).tolist()


def test_skyrim_female_hand_bones_bind_unscaled():
    """The female table binds the hands at scale 1, as femalehands_1.nif does (the skeleton shrinks them to 0.852)."""
    bones = load_skeleton(SKEL_SKYRIM_FEMALE)
    if not bones:
        pytest.skip('Skyrim skeleton table not generated')
    for name in ('NPC R Hand [RHnd]', 'NPC L Finger12 [LF12]'):
        assert abs(np.linalg.norm(bones[name][0, :3]) - 1.0) < 1e-3


def test_morrowind_skin_bones_map_onto_skyrim():
    """Morrowind's attach and tail bones map to Skyrim's weapon, shield and tail bones."""
    names = bone_map_for(load_skeleton(SKEL_OBLIVION))
    assert names['Weapon Bone'] == 'WEAPON'
    assert names['Shield Bone'] == 'SHIELD'
    assert names['Bip01 Tail'] == 'TailBone01'


_FO3 = Path(paths.EXPORT) / 'Fallout3.esm' / 'meshes'


def _nose(v) -> np.ndarray:
    """The front-most vertex on the head's center line."""
    mid = v[np.abs(v[:, 0]) < 0.5]
    return mid[np.argmax(mid[:, 1])]


def test_authored_head_is_the_meshes_own_head_node():
    """A head-only FO3 mask names no Fallout-only bone; its own Bip01 Head node is still FO3's."""
    path = _FO3 / 'armor' / 'chargen' / 'surgicalmask.nif'
    if not path.is_file():
        pytest.skip('Fallout3.esm export not present')
    root = read_nif(path).roots[0]
    shapes = [(b, False, None) for b in root.tree() if getattr(b, 'skin_instance', None) is not None]
    np.testing.assert_allclose(authored_head(shapes, root), [0.0, 0.2903, 112.8435], atol=1e-3)


def test_source_head_pack_lines_up_the_nose():
    """A Fallout face maps its nose tip onto Skyrim's, not onto Skyrim's brow 3.5 units higher."""
    path = _FO3 / 'characters' / 'head' / 'headhuman.nif'
    if not path.is_file() or not head_fit.fit_available(False):
        pytest.skip('Fallout3.esm export or head fit not present')
    race, group = fit_race(False, str(path))
    assert group is None
    nose = _nose(read_head(str(path))[0])
    mapped = nose + head_fit.field_deltas(nose[None], False, race=race)[0]
    assert abs(mapped[2] - _nose(head_fit._get(False).sk_v)[2]) < 0.3


def test_source_head_latches_with_the_plan():
    """The plan's per-gender source head reaches the mesh being converted; no plan means the shipped head."""
    plan = {wearable_plan.SOURCE_HEAD_KEY: {False: 'm.nif', True: None}}
    wearable_plan.latch_variants(plan, 'a.nif', '.')
    assert (wearable_plan.mesh_source_head(False), wearable_plan.mesh_source_head(True)) == ('m.nif', None)
    wearable_plan.latch_variants(None, 'a.nif', '.')
    assert wearable_plan.mesh_source_head(False) is None


def test_source_head_is_measured_about_its_head_bone():
    """A head stored in skeleton space reads the same as one stored about its head bone."""
    from asset_convert.character.source_head import head_bone_origin
    from asset_convert.nif.nifcore import NifFormat
    skin = NifFormat.NiSkinData()
    skin.num_bones = 1
    skin.bone_list.update_size()
    bind = skin.bone_list[0].skin_transform
    bind.rotation.set_identity()
    bind.scale = 1.0
    bind.translation.z = -112.84
    shape = SimpleNamespace(skin_instance=SimpleNamespace(bones=[SimpleNamespace(name=b"Bip01 Head")], data=skin))
    assert np.allclose(head_bone_origin(shape), (0.0, 0.0, 112.84))
    assert np.allclose(head_bone_origin(SimpleNamespace(skin_instance=None)), 0.0)
