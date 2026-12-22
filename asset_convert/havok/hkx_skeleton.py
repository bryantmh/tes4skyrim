"""Generate a Skyrim LE skeleton.hkx (hkaSkeleton) from an Oblivion skeleton.nif.

Stage 1 of the creature behavior pipeline: emits the minimal packfile a
character project needs — hkRootLevelContainer → hkaAnimationContainer →
hkaSkeleton(name, parentIndices, bones, referencePose). Bone names and local
transforms are taken verbatim from the NIF's NiNode tree (faithful port — the
converted skeleton.nif keeps Oblivion bone names, so animations need no
retargeting).

The ragdoll stage (second hkaSkeleton + hkaSkeletonMappers + hkpPhysicsData +
hkaRagdollInstance, as in vanilla skeleton.hkx) is generated from the
Oblivion skeleton.nif's bhkBlendCollisionObject bodies + constraints by
asset_convert/havok/hkx_ragdoll.py and merged into the same packfile.

Conventions (validated against vanilla deer skeleton.hkx via hkxcmd XML dump):
  - referencePose entries are LOCAL transforms `(t)(q)(s)` with quaternions in
    Havok x,y,z,w order (NIF matrices are row-vector convention w-first —
    converted here).
  - Root bone has parentIndex -1; bones are emitted parent-before-child (DFS).
  - lockTranslation: false for the root + accumulation bones, true elsewhere
    (mirrors vanilla: only root/COM are unlocked).
"""

import math
import os
import sys
from dataclasses import dataclass

from asset_convert.character.skyrim_overrides import MORROWIND_SKIN_BONE_MAP
from asset_convert.game_paths import find_nocase
from asset_convert.havok.hkx_xml import (HkxPackfile, compile_hkx, decompile_hkx,
                                   fmt_vec)
from asset_convert.nif.nifcore import NifFormat
from asset_convert.sources import source_files

#: The rig's name in a creature folder that ships one, and in every converted project.
RIG_NIF = 'skeleton.nif'

UNLOCKED_BONES = {'Bip01', 'Bip01 NonAccum', 'Root Bone NonAccum'}

#: Root node name the engine binds the behavior graph through; a rig that keeps its authored root never binds.
ROOT_BONE_NAME = 'NPC Root [Root]'

#: The share of an actor's bound height Skyrim aims from (measured: Liberty Prime, 532 of 709) and Morrowind casts from.
AIM_HEIGHT = 0.75

#: Authored rig root spelling -> ROOT_BONE_NAME. See: docs/commentary/asset_convert_creature.md#root-bone-rename
BONE_RENAMES = {'Bip01': ROOT_BONE_NAME, 'Bip02': ROOT_BONE_NAME,
                'Root Bone': ROOT_BONE_NAME}

#: Oblivion sheath node -> Skyrim's; rig nodes and weapon-mesh Prns share it so the two cannot drift.
SHEATH_RENAMES = {'BackWeapon': 'WeaponBack', 'SideWeapon': 'WeaponSword'}
#: Authored attach node -> Skyrim's hard-coded name. See: docs/commentary/asset_convert_creature.md#equip-node-synthesis
ATTACH_RENAMES = {
    'Weapon': 'WEAPON',
    'Torch': 'SHIELD',
    'Quiver': 'QUIVER',
    'Shield': 'SHIELD',
    **SHEATH_RENAMES,
    **{bone: MORROWIND_SKIN_BONE_MAP[bone] for bone in ('Weapon Bone', 'Shield Bone')},
}
BONE_RENAMES.update(ATTACH_RENAMES)


@dataclass
class Bone:
    """One hkaSkeleton bone; `source` is the authored NIF node name before BONE_RENAMES."""

    name: str
    parent: int
    translation: tuple
    quat_xyzw: tuple
    scale: float
    source: str = ''


def rig_path(creature_dir: str, rig: str = RIG_NIF) -> str:
    """The folder's file `rig`, in whatever case it is spelled there."""
    exact = os.path.join(creature_dir, rig)
    return exact if source_files.exists(exact) else str(
        find_nocase(creature_dir, rig, kind=source_files.exists) or exact)


def bound_top(root) -> float:
    """The top of a rig root's BSBound (center z + half height), or 0 without one."""
    return next((float(extra.center.z + extra.dimensions.z) for extra in getattr(root, 'extra_data_list', None) or []
                 if isinstance(extra, NifFormat.BSBound)), 0.0)


def mat33_to_quat_xyzw(m) -> tuple:
    """PyFFI Matrix33 (row-vector convention) → unit quaternion (x,y,z,w).

    Shepperd's method on the row-convention matrix directly yields the
    rotation NIF applies to row vectors; validated below by reconstructing
    the matrix (see nif_local_transforms round-trip in tests).
    """
    m00, m01, m02 = m.m_11, m.m_12, m.m_13
    m10, m11, m12 = m.m_21, m.m_22, m.m_23
    m20, m21, m22 = m.m_31, m.m_32, m.m_33
    trace = m00 + m11 + m22
    if trace > 0:
        s = math.sqrt(trace + 1.0) * 2
        w = 0.25 * s
        x = (m12 - m21) / s
        y = (m20 - m02) / s
        z = (m01 - m10) / s
    elif m00 > m11 and m00 > m22:
        s = math.sqrt(1.0 + m00 - m11 - m22) * 2
        w = (m12 - m21) / s
        x = 0.25 * s
        y = (m10 + m01) / s
        z = (m20 + m02) / s
    elif m11 > m22:
        s = math.sqrt(1.0 + m11 - m00 - m22) * 2
        w = (m20 - m02) / s
        x = (m10 + m01) / s
        y = 0.25 * s
        z = (m21 + m12) / s
    else:
        s = math.sqrt(1.0 + m22 - m00 - m11) * 2
        w = (m01 - m10) / s
        x = (m20 + m02) / s
        y = (m21 + m12) / s
        z = 0.25 * s
    n = math.sqrt(w * w + x * x + y * y + z * z)
    return (x / n, y / n, z / n, w / n)


def quat_xyzw_to_mat33(q) -> list:
    """Inverse of mat33_to_quat_xyzw (row-convention 3x3), for validation."""
    x, y, z, w = q
    return [
        [1 - 2 * (y * y + z * z), 2 * (x * y + z * w), 2 * (x * z - y * w)],
        [2 * (x * y - z * w), 1 - 2 * (x * x + z * z), 2 * (y * z + x * w)],
        [2 * (x * z + y * w), 2 * (y * z - x * w), 1 - 2 * (x * x + y * y)],
    ]


def _node_name(node) -> str:
    return bytes(node.name).decode('latin-1').rstrip('\x00')


def find_skeleton_root(nif_data):
    """The rig root bone: the file root when it is one itself, else its child
    named as a rig root ('Bip01'), else the first child with children of its own.

    See: docs/commentary/asset_convert_creature.md#rig-root-by-name
    See: docs/commentary/tes4_export_morrowind.md#rig-root-is-the-file-root
    """
    for root in nif_data.roots:
        if not isinstance(root, NifFormat.NiNode):
            continue
        if _node_name(root) in BONE_RENAMES:
            return root
        candidates = [c for c in root.children
                      if isinstance(c, NifFormat.NiNode)]
        named = [c for c in candidates
                 if BONE_RENAMES.get(_node_name(c), _node_name(c)) == ROOT_BONE_NAME]
        for c in named + candidates:
            if any(isinstance(gc, NifFormat.NiNode) for gc in c.children):
                return c
        if candidates:
            return candidates[0]
    raise ValueError('no NiNode bone root found')


def collect_bones(root_node) -> list:
    """DFS the NiNode tree into a parent-before-child Bone list."""
    bones = []

    def visit(node, parent_idx):
        idx = len(bones)
        raw = _node_name(node)
        bones.append(Bone(
            name=BONE_RENAMES.get(raw, raw),
            parent=parent_idx,
            translation=(float(node.translation.x), float(node.translation.y),
                         float(node.translation.z)),
            quat_xyzw=mat33_to_quat_xyzw(node.rotation),
            scale=float(node.scale),
            source=raw,
        ))
        for child in node.children:
            if isinstance(child, NifFormat.NiNode):
                visit(child, idx)

    visit(root_node, -1)
    return bones


def load_skeleton_bones(skeleton_nif_path: str) -> list:
    data = NifFormat.Data()
    with source_files.open_binary(skeleton_nif_path) as f:
        data.read(f)
    return collect_bones(find_skeleton_root(data))


def build_skeleton_xml(bones: list, skeleton_nif_path: str = None) -> str:
    """Render the skeleton packfile XML: anim hkaSkeleton, plus the full
    ragdoll stage (ragdoll skeleton, mappers, physics, ragdoll instance —
    see hkx_ragdoll.py) when the source nif carries one."""
    # vanilla convention: referenced objects defined BEFORE referencers,
    # root container last (hkxcmd's parser crashes on forward references)
    pf = HkxPackfile(first_id=8)

    # The ragdoll must be extracted BEFORE the anim skeleton is emitted: the
    # bone its ROOT part maps to has to ship lockTranslation=false (see below),
    # and that bone is only known once the ragdoll tree is built.
    parts = None
    if skeleton_nif_path:
        from asset_convert.havok.hkx_ragdoll import extract_ragdoll
        parts = extract_ragdoll(skeleton_nif_path, bones)

    # **THE TELEPORT-ON-DEATH ROOT CAUSE (2026-08-08).**  `lockTranslation` on
    # an anim bone tells the engine "this bone's translation never changes —
    # use the reference pose".  The ragdoll's ROOT body drives its mapped anim
    # bone's TRANSLATION (that is how a corpse moves as one rigid unit), so if
    # that bone is LOCKED the translation is discarded and snapped back to
    # bind — displacing the corpse by exactly the bone's offset the frame
    # physics takes over.  Vanilla ships `Canine_COM`, the dog ragdoll's root
    # bone, with lockTranslation **false** for precisely this reason (its
    # bone 0 `NPC Root [Root]` is unlocked too).
    #
    # Our `UNLOCKED_BONES` only covered `Bip01`/`Bip01 NonAccum`, so rigs whose
    # ragdoll roots at `Bip01 Spine0`/`Bip01 Pelvis` shipped a LOCKED root.
    # In-game census (2026-08-08, 15/15 match):
    #   root = NonAccum (unlocked): scamp, rat, zombie, minotaur, skeleton
    #       -> NO teleport
    #   root = Spine0/Pelvis (locked): spriggan 0.29, lich 0.72, mudcrab 10.3,
    #       boar 45, dog 55.8, goblin 66, lion 67, troll 74.8, deer 78,
    #       horse 106 -> teleport BY EXACTLY THAT OFFSET
    unlocked = set(UNLOCKED_BONES)
    if parts:
        unlocked.add(bones[parts[0].anim_index].name)

    skel = pf.add('hkaSkeleton')
    skel.param('name', bones[0].name)
    skel.param_array('parentIndices', [b.parent for b in bones])
    skel.param_structs('bones', [
        [('name', b.name),
         ('lockTranslation', b.name not in unlocked and b.parent != -1)]
        for b in bones])
    pose_lines = [
        fmt_vec(*b.translation) + fmt_vec(*b.quat_xyzw)
        + fmt_vec(b.scale, b.scale, b.scale)
        for b in bones]
    skel.param_raw('referencePose', '\n'.join(pose_lines),
                   numelements=len(bones))
    skel.param_array('referenceFloats', [])
    skel.param_raw('floatSlots', '', numelements=0)
    skel.param_raw('localFrames', '', numelements=0)

    ragdoll_skel = None
    extra_variants = []
    if parts:                       # extracted above, before the anim skeleton
        from asset_convert.havok.hkx_ragdoll import emit_ragdoll
        ragdoll_skel, extra_variants = emit_ragdoll(pf, bones, parts,
                                                    skel.ref)

    anim_container = pf.add('hkaAnimationContainer')
    top = pf.add('hkRootLevelContainer')

    skeletons = [skel.ref] + ([ragdoll_skel.ref] if ragdoll_skel else [])
    anim_container.param_array('skeletons', skeletons)
    anim_container.param_array('animations', [])
    anim_container.param_array('bindings', [])
    anim_container.param_array('attachments', [])
    anim_container.param_array('skins', [])

    top.param_structs('namedVariants', [
        [('name', 'Merged Animation Container'),
         ('className', 'hkaAnimationContainer'),
         ('variant', anim_container.ref)],
    ] + extra_variants)
    return pf.render(top)


def generate_skeleton_hkx(skeleton_nif_path: str, out_hkx_path: str,
                          keep_xml: bool = False, bones=None) -> list:
    """skeleton.nif → skeleton.hkx (LE 32-bit, incl. ragdoll stage when the
    nif has one). Returns the Bone list.

    `bones` is the already-loaded list, extended past the NIF's own bones
    only at the end so no authored index moves (a mount's saddle bone).
    """
    bones = bones if bones is not None else load_skeleton_bones(skeleton_nif_path)
    try:
        xml = build_skeleton_xml(bones, skeleton_nif_path=skeleton_nif_path)
    except Exception as e:
        # ragdoll stage is best-effort — never block the whole project
        print(f'  [warn] ragdoll stage failed for {skeleton_nif_path}: '
              f'{type(e).__name__}: {e}; emitting anim skeleton only')
        xml = build_skeleton_xml(bones)
    xml_path = os.path.splitext(out_hkx_path)[0] + '.hkx.xml'
    os.makedirs(os.path.dirname(os.path.abspath(out_hkx_path)), exist_ok=True)
    with open(xml_path, 'w', encoding='ascii', errors='replace',
              newline='\n') as f:
        f.write(xml)
    compile_hkx(xml_path, out_hkx_path)
    if not keep_xml:
        os.remove(xml_path)
    return bones


def add_skeleton_node(skeleton_nif: str, name: str, entry: dict, renames: dict = None) -> bool:
    """Insert NiNode `name` into a converted skeleton.nif, after renaming nodes per `renames`; False without its parent.

    `entry` is a manifest node: {'parent', 'translation', 'quat_xyzw'}.
    """
    from asset_convert.nif.nif_flags import NIF_FLAGS
    data = NifFormat.Data()
    with source_files.open_binary(skeleton_nif) as f:
        data.read(f)
    nodes = {bytes(b.name).rstrip(b'\x00').decode('latin-1'): b
             for root in data.roots if root is not None
             for b in root.tree() if isinstance(b, NifFormat.NiNode)}
    for old, new in (renames or {}).items():
        if old in nodes:
            nodes[old].name = new.encode('latin-1')
            nodes[new] = nodes.pop(old)
    parent = nodes.get(entry['parent'])
    if parent is None:
        return False
    node = nodes.get(name)
    if node is None:
        node = NifFormat.NiNode()
        node.name = name.encode('latin-1')
        node.flags = NIF_FLAGS
        parent.add_child(node)
    for i, row in enumerate(quat_xyzw_to_mat33(entry['quat_xyzw']), 1):
        for j, v in enumerate(row, 1):
            setattr(node.rotation, f'm_{i}{j}', float(v))
    node.translation.x, node.translation.y, node.translation.z = entry['translation']
    node.scale = 1.0
    with open(skeleton_nif, 'wb') as f:
        data.write(f)
    return True


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser(
        description='Generate Skyrim LE skeleton.hkx from Oblivion skeleton.nif')
    ap.add_argument('skeleton_nif')
    ap.add_argument('out_hkx')
    ap.add_argument('--keep-xml', action='store_true')
    ap.add_argument('--verify', action='store_true',
                    help='round-trip the output through hkxcmd and report')
    args = ap.parse_args()

    bones = generate_skeleton_hkx(args.skeleton_nif, args.out_hkx,
                                  keep_xml=args.keep_xml)
    print(f'{args.out_hkx}: {len(bones)} bones, root {bones[0].name!r}')
    for b in bones[:8]:
        print(f'  [{bones.index(b):2d}] parent={b.parent:3d} {b.name}')
    if args.verify:
        back = args.out_hkx + '.roundtrip.xml'
        decompile_hkx(args.out_hkx, back)
        with open(back, encoding='ascii', errors='replace') as f:
            txt = f.read()
        ok = all(b.name in txt for b in bones)
        print(f'round-trip XML: {os.path.getsize(back)} bytes, '
              f'all bone names present: {ok}')
