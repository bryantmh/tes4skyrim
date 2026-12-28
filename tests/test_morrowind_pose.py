"""The Morrowind wear pose: joints on Skyrim's, segments at Skyrim's length, fitted parts and their cull spheres."""

import numpy as np
import pytest

from asset_convert.character.morrowind_armor import assemble, rest_skeletons
from asset_convert.character.morrowind_pose import _SEGMENTS, _stretches
from asset_convert.character.skin_retarget import (SKEL_MORROWIND, SKYRIM, load_animation_deltas, load_skeleton,
                                                   retarget_skin_to_skyrim, skin_transform_to_np)
from asset_convert.character.wrap_mesh import geom_world, iter_skinned_geoms


def _rigs(female: bool) -> tuple:
    """(Morrowind rest, Skyrim rest, bone map) of one gender."""
    src = load_skeleton(SKEL_MORROWIND[female])
    return src, load_skeleton(SKYRIM.skeletons[female]), SKYRIM.bone_map(src)


@pytest.mark.parametrize('female', [False, True])
def test_segments_run_from_joint_to_joint(female):
    """Every stretched segment starts on Skyrim's joint and, stretched, ends on the next one."""
    src, dst, bone_map = _rigs(female)
    found = _stretches(load_animation_deltas(src), (src, dst, bone_map))
    for bone, end, _between in _SEGMENTS:
        _delta, joint, axis, _length, target = found[bone]
        assert np.abs(joint - dst[bone_map[bone]][3, :3]).max() < 0.01, bone
        assert np.abs(joint + axis * target - dst[bone_map[end]][3, :3]).max() < 0.01, bone


@pytest.mark.parametrize('female', [False, True])
def test_sides_mirror(female):
    """The right side poses as the left's mirror image."""
    deltas = load_animation_deltas(_rigs(female)[0])
    flip = np.diag([-1.0, 1.0, 1.0, 1.0])
    for bone in ('Hand', 'Finger1', 'Finger21', 'Forearm', 'Calf'):
        assert np.allclose(deltas[f'Bip01 R {bone}'], flip @ deltas[f'Bip01 L {bone}'] @ flip, atol=1e-6)


def test_rigid_bracer_encloses_the_forearm_and_is_not_culled():
    """A rigid bracer is fitted around Skyrim's forearm, inside its bones' culling spheres."""
    skeletons = rest_skeletons([])
    if not skeletons:
        pytest.skip('needs the Morrowind install')
    data = assemble(skeletons[False], [(9, chr(92).join(('c', 'C_M_Bracer_W_leather01.nif')))], [], 'bracer')
    assert retarget_skin_to_skyrim(data, src_path='armor/m/bracer.nif', morrowind=True) == 1
    (block, root), = iter_skinned_geoms(data)
    verts, _g = geom_world(block, root)
    dst = load_skeleton(SKYRIM.skeletons[False])
    start, end = dst['NPC L Forearm [LLar]'][3, :3], dst['NPC L Hand [LHnd]'][3, :3]
    axis = (end - start) / np.linalg.norm(end - start)
    off = verts - start - np.outer((verts - start) @ axis, axis)
    side = np.cross(axis, [0.0, 1.0, 0.0])
    angles = np.sort(np.arctan2(off @ np.cross(axis, side), off @ side))
    assert np.diff(np.append(angles, angles[0] + 2 * np.pi)).max() < np.pi / 2
    local = np.hstack([[[v.x, v.y, v.z] for v in block.data.vertices], np.ones((len(verts), 1))])
    for entry in block.skin_instance.data.bone_list:
        idx = [w.index for w in entry.vertex_weights if w.weight > 1e-4]
        if idx:
            o = entry.bounding_sphere_offset
            reach = (local[idx] @ skin_transform_to_np(entry.skin_transform))[:, :3] - [o.x, o.y, o.z]
            assert np.linalg.norm(reach, axis=1).max() <= entry.bounding_sphere_radius + 0.01
