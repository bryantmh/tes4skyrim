"""A FO3/FNV creature whose gun is embedded fires it from Skyrim's aim height.

Skyrim aims an actor's ranged weapon from 0.75 of its bound height and fires it from the `WEAPON` node along
that aim; for a held weapon the two nearly coincide. An embedded gun (no model in a hand: Liberty Prime's laser,
a protectron's) has no hand to stay at, so its creature's `WEAPON` node is placed there, on the centre line of
the gun's authored projectile node (WEAP NNAM). The authored hand keeps its animation under HAND_BONE.

See: docs/commentary/asset_convert_falloutnv.md#embedded-gun-origin
"""

import os

from asset_convert.havok.creature_sounds import crea_folder
from asset_convert.havok.hkx_skeleton import Bone
from asset_convert.havok.ragdoll_math import bone_worlds
from asset_convert.havok.gun_vocabulary_falloutnv import ANIM_TYPE_CLASS
from asset_convert.nif.pyffi_monkey_patch import apply_patches
apply_patches()
from pyffi.formats.nif import NifFormat
from asset_convert.sources import source_files

#: The engine's aim node, and the name the authored hand bone takes so the two never share a (case-blind) name.
WEAPON_BONE, HAND_BONE = 'WEAPON', 'TES4WeaponHand'
#: FO3/FNV WEAP DNAM Flags1 "Embedded Weapon".
_EMBEDDED = 0x20
#: The share of an actor's bound height Skyrim aims a ranged weapon from (measured: Liberty Prime, 532 of 709).
_AIM_HEIGHT = 0.75


def _embedded_gun_nodes(weap_path: str) -> dict:
    """{WEAP FormID: NNAM node} for every embedded gun that names its projectile node."""
    from tes5_import.base.text_reader import parse_export_file
    out = {}
    for rec in parse_export_file(weap_path):
        flags, anim = int(rec.get('DNAM.Flags1', 0) or 0), int(rec.get('DNAM.FalloutAnimType', -1) or -1)
        if flags & _EMBEDDED and anim in ANIM_TYPE_CLASS and rec.get('NNAM'):
            out[rec['FormID'].upper()] = rec['NNAM']
    return out


def embedded_gun_nodes(export_dir: str) -> dict:
    """folder(lower) -> the projectile node of the first embedded gun its CREA carry."""
    from tes5_import.base.text_reader import parse_export_file
    paths = [os.path.join(export_dir, f'{sig}.txt') for sig in ('WEAP', 'CREA')]
    if not all(os.path.exists(p) for p in paths):
        return {}
    guns = _embedded_gun_nodes(paths[0])
    out = {}
    for rec in parse_export_file(paths[1]):
        items = [(rec.get(f'Item[{i}].FormID') or '').upper() for i in range(int(rec.get('ItemCount', 0) or 0))]
        node = next((guns[f] for f in items if f in guns), None)
        if node and crea_folder(rec):
            out.setdefault(crea_folder(rec), node)
    return out


def bound_top(skeleton_nif: str) -> float:
    """The top of the skeleton's BSBound (centre z + half height), or 0 without one."""
    data = NifFormat.Data()
    with source_files.open_binary(skeleton_nif) as f:
        data.read(f)
    for root in data.roots:
        for extra in getattr(root, 'extra_data_list', []) or []:
            if isinstance(extra, NifFormat.BSBound):
                return float(extra.center.z + extra.dimensions.z)
    return 0.0


def aim_weapon(bones: list, node: str, top: float):
    """(`bones` with the hand renamed HAND_BONE, the manifest node for WEAPON_BONE), or (bones, None) when it
    cannot be placed.

    WEAPON_BONE is a skeleton.nif node only (no track moves it), under the root bone, where the engine looks it
    up; the root plays at the actor's frame, so its offset is `node`'s x / y and _AIM_HEIGHT of `top` as is.
    """
    names = [b.name for b in bones]
    if WEAPON_BONE not in names or top <= 0:
        return bones, None
    worlds = bone_worlds(bones)
    anchor = next((i for i, b in enumerate(bones) if b.source == node), names.index(WEAPON_BONE))
    renamed = [Bone(HAND_BONE, b.parent, b.translation, b.quat_xyzw, b.scale, b.source)
               if b.name == WEAPON_BONE else b for b in bones]
    model = [float(worlds[anchor][1][0]), float(worlds[anchor][1][1]), top * _AIM_HEIGHT]
    return renamed, {'parent': bones[0].name, 'translation': model, 'quat_xyzw': [0.0, 0.0, 0.0, 1.0]}
