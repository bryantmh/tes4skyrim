"""
Pose a Morrowind wearable onto Skyrim's rest, stretched to Skyrim's proportions.

The wear pose puts Morrowind's joints on Skyrim's, but a rigid turn keeps each
bone's length: the calf is 37 units against Skyrim's 28 and the trunk 38
against 44, so a boot overshoots the ankle and a cuirass ends above the
greaves. Each vertex's share on a segment is also moved along it, by the length
ratio between the joints. The upper arm is not here: morrowind_arm_fit seats it.

See: docs/commentary/asset_convert_armor.md#morrowind-wear-pose
"""

import numpy as np

from asset_convert.character.morrowind_arm_fit import bind_vertices, move_vertices, stretch_along
from asset_convert.character.skin_retarget import deform_vertices_animation_fk, get_block_name

#: (first bone, bone whose joint ends the segment, bones between that move with it).
_SEGMENTS = (('Bip01 Pelvis', 'Bip01 Neck', ('Bip01 Spine', 'Bip01 Spine1', 'Bip01 Spine2')),
             *((f'Bip01 {side} {bone}', f'Bip01 {side} {end}', ()) for side in 'LR'
               for bone, end in (('Forearm', 'Hand'), ('Thigh', 'Calf'), ('Calf', 'Foot'))))


def _stretches(deltas: dict, skeletons: tuple) -> dict:
    """{bone: (delta, posed joint, unit axis, Morrowind length, Skyrim length)} of every segment bone;
    `skeletons` is (Morrowind's rest, Skyrim's, bone map)."""
    src, dst, bone_map = skeletons
    out = {}
    for bone, end, between in _SEGMENTS:
        if not {bone, end} <= src.keys() & deltas.keys():
            continue
        joint = src[bone][3, :3] @ deltas[bone][:3, :3] + deltas[bone][3, :3]
        axis = (src[end][3, :3] - src[bone][3, :3]) @ deltas[bone][:3, :3]
        length = float(np.linalg.norm(axis))
        target = float(np.linalg.norm(dst[bone_map[end]][3, :3] - dst[bone_map[bone]][3, :3]))
        for name in (bone, *between):
            out[name] = (deltas[bone], joint, axis / length, length, target)
    return out


def _stretch_moves(block, bind, stretches: dict) -> np.ndarray:
    """(n, 3) weighted move of one shape's `bind` vertices along the segments they ride."""
    skin = block.skin_instance
    move, total = np.zeros_like(bind), np.zeros(len(bind))
    for bone, entry in zip(skin.bones, skin.data.bone_list):
        idx = np.array([vw.index for vw in entry.vertex_weights], dtype=np.int64)
        w = np.array([vw.weight for vw in entry.vertex_weights])
        np.add.at(total, idx, w)
        found = stretches.get(get_block_name(bone)) if bone is not None and len(idx) else None
        if found is None:
            continue
        delta, joint, axis, length, target = found
        offset = bind[idx] @ delta[:3, :3] + delta[3, :3] - joint
        np.add.at(move, idx, w[:, None] * (stretch_along(offset, axis, length, target) - offset))
    return move / np.maximum(total, 1e-6)[:, None]


def pose_wearable(skinned_geoms, skel_root, deltas: dict, skeletons: tuple) -> None:
    """Pose every non-Prn shape by `deltas`, each trunk, forearm and leg segment at Skyrim's length.

    `skeletons` is (Morrowind's rest skeleton, Skyrim's, bone map). The wrap
    field's reference body is posed by this same call, so the field measures
    only what is left.
    See: docs/commentary/asset_convert_armor.md#morrowind-wear-pose
    """
    stretches = _stretches(deltas, skeletons)
    bind = bind_vertices(skinned_geoms, skel_root)
    moves = [(block, _stretch_moves(block, bind[id(block)], stretches))
             for block, _prn, _bone in skinned_geoms if id(block) in bind]
    deform_vertices_animation_fk(skinned_geoms, skel_root, deltas)
    for block, move in moves:
        move_vertices(block, skel_root, move)
