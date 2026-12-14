"""FO3/FNV hand-to-hand weapons (power fist, brass knuckles): worn on the fist, not held like a sword.

The weapon mesh hangs on the `Weapon` bone, and FNV's hand-to-hand clips move that bone onto the fist
(`h2haim` keys it 29 units down the hand, unrotated). Skyrim's unarmed clips never key `WEAPON`, so the
mesh root takes that pose, retargeted onto Skyrim's hand the way a gun clip carries `Weapon`, against
Skyrim's own `WEAPON` rest.

See: docs/commentary/asset_convert_falloutnv.md#fist-weapons
"""

import os

import numpy as np

from asset_convert.havok.clip_retarget import VERBATIM_BONES, source_locals
from asset_convert.havok.gun_anim_falloutnv import gun_rig, retarget_gun_clip
from asset_convert.havok.gun_vocabulary_falloutnv import HAND_TO_HAND_CLASS
from asset_convert.nif.gun_parts_falloutnv import clip_dir_for
from asset_convert.sources import source_files

#: clip folder -> the fist seat (4x4, row vectors) or None, per process.
_SEATS = {}


def fist_seat(src_path: str):
    """The mesh root transform that puts a fist weapon where FNV's hand-to-hand aim holds it, or None."""
    clip_dir = clip_dir_for(str(src_path))
    if clip_dir not in _SEATS:
        _SEATS[clip_dir] = _measure_seat(clip_dir) if clip_dir else None
    return _SEATS[clip_dir]


def _measure_seat(clip_dir: str):
    """The retargeted aim's `Weapon` local times the inverse of Skyrim's rest local, or None without the files."""
    skel_path = os.path.join(clip_dir, 'skeleton.nif')
    aim_path = os.path.join(clip_dir, f'{HAND_TO_HAND_CLASS}aim.kf')
    if not (source_files.exists(skel_path) and source_files.exists(aim_path)):
        return None
    dst = gun_rig(skel_path)['dst']
    i = dst.index[VERBATIM_BONES[0]]
    held = source_locals(retarget_gun_clip(aim_path, skel_path)[1], dst, 0)[i]
    return held @ np.linalg.inv(dst.local[i])
