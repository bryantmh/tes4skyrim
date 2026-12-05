"""Morrowind thrown weapons: the shared ThrowWeapon animation as a FalloutRuntime gun class.

A dart or throwing star (WPDT type 11) is held like a one-handed weapon
(OpenMW falls back from the `1t` groups to `1h`) and throws with the
ThrowWeapon group's Equip, Unequip and Shoot segments. Those, and Idle1h as
the readied pose, are retargeted per view into the four clips New Vegas's
thrown class (`1gt`) plays, under its own hand type, so the gun graph and
FalloutRuntime's throw serve it unchanged. When the config asks for
Fallout's animations and a registered install has them, that game's whole
thrown class is retargeted instead.
See: docs/commentary/tes_runtime_guns.md#morrowind-thrown
"""

import os
import shutil
from pathlib import Path

import numpy as np

from asset_convert import paths
from asset_convert.havok.clip_retarget import retarget_clip, source_locals
from asset_convert.havok.creature_split_morrowind import (group_clips,
                                                          segment_clips,
                                                          write_skeleton)
from asset_convert.havok.gun_anim_falloutnv import (FIRST_PERSON_ARMS, LOCO_ACTIONS, anim_prefix,
                                                    classify_stem, clip_file, convert_gun_view,
                                                    drop_stale_clips, gun_layout, gun_rig, retarget_gun_clip)
from asset_convert.havok.gun_anim_falloutnv import VIEWS as FALLOUT_VIEWS
from asset_convert.havok.gun_vocabulary_falloutnv import MORROWIND_THROWN_HAND_TYPE
from asset_convert.havok.hkx_anim import write_clip_hkx
from asset_convert.havok.hkx_xml import convert_hkx_to_amd64
from asset_convert.havok.npc_anim_morrowind import SKYRIM_RIGS, morrowind_rig
from asset_convert.havok.thrown_source import (CHARS, NEW_VEGAS_GRIP, NEW_VEGAS_THROW, has_thrown_weapons,
                                               throw_source)
from asset_convert.sources import base_plugins
from asset_convert.sources.bsa_extract import read_bsa_directory, read_bsa_files
from asset_convert.sources.morrowind_assets import resolve_mesh
from output_layout import assets_for
from source_paths import load_config

#: What the graph patch names its root states and animation set file.
STATE_PREFIX, SET_FILE = 'TES3Throw', 'TES3Throw.txt'

#: The ThrowWeapon segments and the clip each becomes, in the thrown class's vocabulary.
SEGMENTS = {'equip': '1gtequip', 'unequip': '1gtunequip', 'shoot': '1gtattackthrow'}
#: Segment markers kept as text keys: the dart in hand, out of hand, and the next one in hand.
MARKERS = {'equip': {'equip attach': 'attach'}, 'unequip': {'unequip detach': 'detach'},
           'shoot': {'shoot follow attach': 'attach'}}
#: The readied pose: Morrowind's one-handed idle.
AIM_GROUP, AIM_STEM = 'idle1h', '1gtaim'
#: Per view: rig NIF, animation file, project subfolder, Skyrim rig, manifest section.
VIEWS = (('base_anim.nif', 'xbase_anim.kf', '', SKYRIM_RIGS[0], 'clips'),
         ('base_anim.1st.nif', 'xbase_anim.1st.kf', '_1stperson', SKYRIM_RIGS[1], 'first_person'))
_KEYS = ('attach', 'detach', 'release')
#: Morrowind's first-person camera node (OpenMW follows its position) and Skyrim's, which the root carries.
FIRST_PERSON_CAMERA = ('Camera', 'Camera1st [Cam1]')
#: Morrowind's held-weapon bone and Skyrim's, which the retarget copies verbatim: the throw's grip and release.
WEAPON_BONE = ('Weapon Bone', 'Weapon')

# ---------------------------------------------------------------------------
#  Morrowind's ThrowWeapon
# ---------------------------------------------------------------------------


def retarget_view(clip, rig: dict, first: bool):
    """The clip on the Skyrim rig, weapon bone verbatim; first person camera-relative, root still, hands by IK.

    See: docs/commentary/tes_runtime_guns.md#morrowind-first-person
    """
    bone_map = {**rig['bone_map'], WEAPON_BONE[0]: WEAPON_BONE[1]}
    if not first:
        return retarget_clip(clip, rig['src'], rig['dst'], bone_map, rig['deltas'])
    bone_map.pop('Bip01')
    return retarget_clip(clip, rig['src'], rig['dst'], bone_map, rig['deltas'], camera=FIRST_PERSON_CAMERA[0],
                         anchor=FIRST_PERSON_CAMERA, ik_chains=FIRST_PERSON_ARMS)


def _entry(stem: str, clip, out_hkx: str, rig: dict, first: bool) -> dict:
    """Retarget one clip to a 64-bit hkx; its gun manifest entry."""
    keys = {text.lower(): float(t) for t, text in clip.text_keys if text.lower() in _KEYS}
    write_clip_hkx(retarget_view(clip, rig, first), rig['dst_bones'], out_hkx)
    convert_hkx_to_amd64(out_hkx)
    return {'stem': stem, 'file': clip_file(stem), 'anim': f'{anim_prefix()}{clip_file(stem)}.hkx',
            'duration': float(clip.duration),
            'frames': len(clip.times), 'tracks': len(clip.tracks), 'sounds': [], 'feet': [],
            'hits': [], 'keys': keys, 'parts': [], 'motion': None}


def convert_view(roots: list, out_meshes_dir: str, work_dir: str, view) -> dict:
    """One view's manifest section; None when its rig or animation is missing."""
    nif_name, kf_name, sub, target, _section = view
    nif, kf = (resolve_mesh(roots, n, paths.EXPORT) for n in (nif_name, kf_name))
    if nif is None or kf is None:
        return None
    skeleton, root_name = write_skeleton(nif, os.path.join(work_dir, sub or 'third'))
    rig = morrowind_rig(skeleton, target)
    clips = dict(segment_clips(kf, root_name, 'throwweapon', SEGMENTS, MARKERS))
    clips.update({AIM_STEM: c for c in group_clips(kf, root_name, (AIM_GROUP,)).values()})
    layout = gun_layout(out_meshes_dir, sub)
    os.makedirs(layout['dir'], exist_ok=True)
    drop_stale_clips(layout['dir'], clips)
    entries = [_entry(stem, clip, os.path.join(layout['dir'], clip_file(stem) + '.hkx'), rig, bool(sub))
               for stem, clip in sorted(clips.items())]
    return {'anim_dir': layout['anim_dir'], 'clips': entries,
            'classes': {e['stem']: classify_stem(e['stem']) for e in entries},
            'camera_bone': None, 'hand_type': MORROWIND_THROWN_HAND_TYPE,
            'state_prefix': STATE_PREFIX, 'set_file': SET_FILE}


def _morrowind_sections(export_dir: str, out_meshes_dir: str, work_dir: str) -> list:
    """[(manifest key, section)] retargeted from Morrowind's ThrowWeapon, per view that has its rig."""
    dirs = [export_dir] + list(base_plugins.export_dirs(export_dir))
    roots = [Path(assets_for(d)) / 'meshes' for d in dirs]
    return [(view[4], convert_view(roots, out_meshes_dir, work_dir, view)) for view in VIEWS]


# ---------------------------------------------------------------------------
#  New Vegas's thrown class
# ---------------------------------------------------------------------------

#: The stem New Vegas's knife throw is stored under: the thrown sidecar's attack.
THROW_AS = 'attackthrow'
#: The one gun the clip plan selects for.
_BINDING = {'edid': 'MorrowindThrown', 'cls': '1gt', 'attack': THROW_AS, 'reload': 'a'}
#: The base locomotion a class without its own stands in with, and the knife's finger grip clip.
_BASE_LOCO = frozenset(f'mt{d}' for d in LOCO_ACTIONS)
_GRIP = f'1gt{NEW_VEGAS_GRIP}'
#: A right fist's bones, hand then the four finger bases: Morrowind's (New Vegas's too) and Skyrim's.
MORROWIND_FIST = ('Bip01 R Hand', *(f'Bip01 R Finger{k}' for k in range(1, 5)))
SKYRIM_FIST = ('NPC R Hand [RHnd]', *(f'NPC R Finger{k}0 [RF{k}0]' for k in range(1, 5)))


def new_vegas_target(rel: str):
    """Where a stored character file goes under the work folder, the knife throw renamed; None when unused."""
    parts = rel.split('\\')[2:]
    if len(parts) not in (2, 3) or parts[0] not in ('_male', '_1stperson') or parts[1:-1] not in ([], ['locomotion']):
        return None
    stem, ext = os.path.splitext(parts[-1])
    if parts[-1] == 'skeleton.nif' or (ext == '.kf' and stem in _BASE_LOCO | {_GRIP}):
        return os.path.join(*parts)
    c = classify_stem(stem) if ext == '.kf' else None
    if c is None or c['cls'] != '1gt' or (c['action'].startswith(THROW_AS) and c['action'] != NEW_VEGAS_THROW):
        return None
    return os.path.join(*parts[:-1], stem.replace(NEW_VEGAS_THROW, THROW_AS) + ext)


def extract_new_vegas_clips(bsa: str, work_dir: str) -> str:
    """The thrown class' character files from the one archive into a fresh `work_dir`; that folder."""
    with open(bsa, 'rb') as fh:
        stored = [entry[0].lower() for entry in read_bsa_directory(fh)[2]]
    wanted = {rel: new_vegas_target(rel) for rel in stored if rel.startswith(CHARS)}
    wanted = {rel: target for rel, target in wanted.items() if target}
    shutil.rmtree(work_dir, ignore_errors=True)
    for rel, data in read_bsa_files(bsa, wanted).items():
        out = os.path.join(work_dir, wanted[rel])
        os.makedirs(os.path.dirname(out), exist_ok=True)
        Path(out).write_bytes(data)
    return work_dir


def fist_frame(world, index, bones=MORROWIND_FIST) -> np.ndarray:
    """The right fist's 4x4 row-vector world frame from `bones` (hand, then the four finger bases): origin the
    knuckles' mean, x index to pinky, y wrist to knuckles."""
    hand, *fingers = (world[index[b]][3, :3] for b in bones)
    knuckles = np.mean(fingers, axis=0)
    x = fingers[3] - fingers[0]
    x /= np.linalg.norm(x)
    y = knuckles - hand - x * (x @ (knuckles - hand))
    y /= np.linalg.norm(y)
    frame = np.eye(4)
    frame[0, :3], frame[1, :3], frame[2, :3], frame[3, :3] = x, y, np.cross(x, y), knuckles
    return frame


def morrowind_grip(roots: list, work_dir: str):
    """Morrowind's held weapon (its Weapon Bone) in its right fist's frame at the ready pose, from the first-person
    rig, the one with all four fingers; None without it.

    See: docs/commentary/tes_runtime_guns.md#new-vegas-throw
    """
    view = VIEWS[1]
    nif, kf = (resolve_mesh(roots, n, paths.EXPORT) for n in view[:2])
    if nif is None or kf is None:
        return None
    skeleton, root_name = write_skeleton(nif, os.path.join(work_dir, 'grip'))
    src = morrowind_rig(skeleton, view[3])['src']
    ready = next(iter(group_clips(kf, root_name, (AIM_GROUP,)).values()))
    world = src.fk(source_locals(ready, src, 0))
    return world[src.index[WEAPON_BONE[0]]] @ np.linalg.inv(fist_frame(world, src.index))


def new_vegas_hold(grip: np.ndarray, chars: str, nv_view) -> list:
    """Morrowind's `grip` as a seat on the weapon bone, in the Skyrim fist of the view's retargeted, gripped aim
    pose (4x4, rotation orthonormalized)."""
    folder = os.path.join(chars, nv_view[0])
    skeleton = os.path.join(folder, 'skeleton.nif')
    _src, clip, *_ = retarget_gun_clip(os.path.join(folder, '1gtaim.kf'), skeleton,
                                       grip=os.path.join(folder, _GRIP + '.kf'))
    dst = gun_rig(skeleton)['dst']
    world = dst.fk(source_locals(clip, dst, 0))
    hold = grip @ fist_frame(world, dst.index, SKYRIM_FIST) @ np.linalg.inv(world[dst.index[WEAPON_BONE[1]]])
    u, _s, vt = np.linalg.svd(hold[:3, :3])
    hold[:3, :3] = u @ vt
    return hold.tolist()


def _new_vegas_sections(bsa: str, export_dir: str, out_meshes_dir: str, work_dir: str, log) -> list:
    """[(manifest key, section)] retargeted from New Vegas's thrown class, under the thrown hand type, the
    weapon held in the knife's finger grip at Morrowind's own place in the fist."""
    chars = extract_new_vegas_clips(bsa, os.path.join(work_dir, 'newvegas'))
    dirs = [export_dir] + list(base_plugins.export_dirs(export_dir))
    grip = morrowind_grip([Path(assets_for(d)) / 'meshes' for d in dirs], work_dir)
    out = []
    for nv_view in FALLOUT_VIEWS:
        hold = None if grip is None else new_vegas_hold(grip, chars, nv_view)
        section = convert_gun_view([_BINDING], chars, out_meshes_dir, nv_view, None, None, False, log,
                                   hold, _GRIP)
        if section is not None:
            section.update(hand_type=MORROWIND_THROWN_HAND_TYPE, state_prefix=STATE_PREFIX, set_file=SET_FILE)
        out.append((nv_view[2], section))
    return out


# ---------------------------------------------------------------------------
#  The manifest
# ---------------------------------------------------------------------------

def convert_thrown_clips(export_dir: str, out_meshes_dir: str, work_dir: str, log=print) -> dict:
    """The gun manifest of a plugin's thrown weapons (third person top level, `first_person` beside it).

    New Vegas's thrown class when the config asks for it and an install has it, else Morrowind's
    ThrowWeapon, into emptied clip folders. {} for a plugin without thrown weapons or without the animations.
    """
    if not has_thrown_weapons(export_dir):
        return {}
    for view in VIEWS:
        shutil.rmtree(gun_layout(out_meshes_dir, view[2])['dir'], ignore_errors=True)
    bsa = throw_source(load_config(), str(paths.EXPORT))
    if bsa:
        log(f'  Thrown weapons: New Vegas\'s throwing knife animations from {bsa}')
        sections = _new_vegas_sections(bsa, export_dir, out_meshes_dir, work_dir, log)
    else:
        sections = _morrowind_sections(export_dir, out_meshes_dir, work_dir)
    manifest = {}
    for key, section in sections:
        if section is None:
            continue
        if key == 'clips':
            manifest.update(section)
        else:
            manifest[key] = section
    if not manifest.get('clips'):
        return {}
    log(f'  Thrown weapons: {len(manifest["clips"])} clips -> {manifest["anim_dir"]}')
    return manifest
