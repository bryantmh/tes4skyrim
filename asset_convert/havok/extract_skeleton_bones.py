"""Extract bone world-space transforms from Oblivion and Skyrim skeleton NIFs.

Uses PyFFI's get_transform(root) to compute each bone's world-space transform
relative to the skeleton root node.  This ensures the extracted data matches
the exact convention used by PyFFI's update_bind_position() and the NIF
skinning pipeline.

The output is stored as the raw 4x4 matrix values from PyFFI's Matrix44
(row-vector convention: translation in row 4, R in upper-left 3x3).

Usage:
    python -m asset_convert.havok.extract_skeleton_bones

Output:
    asset_convert/generated/skeleton_bones_oblivion.json
    asset_convert/generated/skeleton_bones_falloutnv.json
    asset_convert/generated/skeleton_bones_morrowind.json
    asset_convert/generated/skeleton_bones_morrowind_female.json
    asset_convert/generated/skeleton_bones_skyrim_male.json
    asset_convert/generated/skeleton_bones_skyrim_female.json
"""
import json
import os

import numpy as np

from asset_convert.nif.pyffi_monkey_patch import apply_patches
apply_patches()
from asset_convert import paths
from asset_convert.character.body_slots import slot_shapes
from asset_convert.character.morrowind_body import bind_skeleton
from asset_convert.character.skin_retarget import skin_transform_to_np

from pyffi.formats.nif import NifFormat


def source_skeleton(plugin: str) -> str:
    """The exported human skeleton NIF for one source plugin."""
    return os.path.join(str(paths.REPO), 'export', plugin, 'meshes',
                        'characters', '_male', 'skeleton.nif')


OBLIVION_SKELETON = source_skeleton('Oblivion.esm')
FALLOUT_SKELETON = source_skeleton('FalloutNV.esm')
#: Vanilla Skyrim male skeleton, data-relative (auto-extracted from the SSE BSAs).
SKYRIM_SKELETON_MALE = ('meshes\\actors\\character\\character assets\\'
                        'skeleton.nif')
#: Vanilla Skyrim female skeleton, data-relative.
SKYRIM_SKELETON_FEMALE = ('meshes\\actors\\character\\'
                          'character assets female\\skeleton_female.nif')
#: Beast skeletons whose tail bones are added to the matching human table.
SKYRIM_BEAST_SKELETONS = {
    SKYRIM_SKELETON_MALE: 'meshes\\actors\\character\\character assets\\skeletonbeast.nif',
    SKYRIM_SKELETON_FEMALE: ('meshes\\actors\\character\\'
                             'character assets female\\skeletonbeast_female.nif'),
}
#: Vanilla body meshes whose skin binds are each Skyrim skeleton's bind pose.
SKYRIM_BODY_MESHES = {
    SKYRIM_SKELETON_MALE: ('malebody_1.nif', 'malehands_1.nif', 'malefeet_1.nif'),
    SKYRIM_SKELETON_FEMALE: ('femalebody_1.nif', 'femalehands_1.nif', 'femalefeet_1.nif'),
}
#: Prefix of the beast skeleton's tail bones.
_TAIL_PREFIX = 'TailBone'
#: The bone the beast tail hangs from in both skeletons.
_PELVIS = 'NPC Pelvis [Pelv]'

#: female -> the JSON the Morrowind bind skeleton is saved as.
MORROWIND_SKELETONS = ((False, 'skeleton_bones_morrowind.json'),
                       (True, 'skeleton_bones_morrowind_female.json'))


def _m44_to_list(m):
    """Convert a PyFFI Matrix44 to a flat list of 16 floats (row-major)."""
    return [
        [float(m.m_11), float(m.m_12), float(m.m_13), float(m.m_14)],
        [float(m.m_21), float(m.m_22), float(m.m_23), float(m.m_24)],
        [float(m.m_31), float(m.m_32), float(m.m_33), float(m.m_34)],
        [float(m.m_41), float(m.m_42), float(m.m_43), float(m.m_44)],
    ]


def _walk_bones(root, node, result):
    """Recursively walk NiNode tree using get_transform(root) for world transforms.

    A bone get_transform cannot reach from the root is left out.
    """
    name = bytes(node.name).rstrip(b'\x00').decode('latin-1', errors='replace')
    if name and node is not root:
        try:
            W = node.get_transform(root)
            result[name] = _m44_to_list(W)
        except (ValueError, RuntimeError):
            pass

    if hasattr(node, 'children'):
        for child in node.children:
            if child is None:
                continue
            if isinstance(child, NifFormat.NiNode):
                _walk_bones(root, child, result)


def extract_skeleton(source):
    """Extract all bone world-space transforms from a skeleton NIF.

    source: a local file path, or a data-relative vanilla path (resolved and
    auto-extracted via skyrim_assets).  Returns dict: bone_name -> 4x4 matrix
    in PyFFI's Matrix44 convention (row-vector: R in upper-left, t in row 4).
    """
    from asset_convert.nif.sse_nif import read_nif
    if not os.path.isfile(source):
        from asset_convert.sources.skyrim_assets import get_asset_bytes
        raw = get_asset_bytes(source)
        if raw is None:
            raise FileNotFoundError(source)
        source = raw
    data = read_nif(source)

    result = {}
    for root in data.roots:
        if root is None:
            continue
        if isinstance(root, NifFormat.NiNode):
            _walk_bones(root, root, result)
    return result


def save_json(bones, path):
    """Save bone transforms to JSON."""
    clean = {}
    for name in sorted(bones.keys()):
        m = bones[name]
        clean[name] = [[round(v, 8) for v in row] for row in m]
    with open(path, 'w') as f:
        json.dump(clean, f, indent=2)
    print(f"  Saved {len(clean)} bones to {path}")


def _translation_from_m44(m):
    """Get translation (row 4) from 4x4 matrix list."""
    return m[3][0], m[3][1], m[3][2]


def with_beast_tail(bones: dict, beast: dict) -> dict:
    """`bones` plus the beast skeleton's tail bones, kept at their offset from the pelvis.

    Morrowind skins (a beast-race robe) bind to the tail, which only the beast
    skeleton carries; the human table needs it to place those bones.
    See: docs/commentary/asset_convert_armor.md#morrowind-armor-assembly
    """
    pelvis_in = np.linalg.inv(np.array(beast[_PELVIS]))
    pelvis = np.array(bones[_PELVIS])
    tail = {name: (np.array(m) @ pelvis_in @ pelvis).tolist()
            for name, m in beast.items() if name.startswith(_TAIL_PREFIX)}
    return {**bones, **tail}


def with_body_binds(bones: dict, meshes) -> dict:
    """`bones` with every bone a vanilla body mesh in `meshes` skins moved to that mesh's bind.

    The bind is inv(skin transform @ bone skin transform), as authored.
    See: docs/commentary/asset_convert_armor.md#skyrim-bind-skeleton
    """
    out = dict(bones)
    for mesh in meshes:
        for ss in slot_shapes(mesh):
            sd = ss.shape.skin_instance.data
            skin = skin_transform_to_np(sd.skin_transform)
            for i, name in enumerate(ss.bones):
                bind = skin @ skin_transform_to_np(sd.bone_list[i].skin_transform)
                out[name] = np.linalg.inv(bind).tolist()
    return out


def _emit(out_dir, label, source, out_name, samples=()):
    """Extract one skeleton (Skyrim's with its beast tail and body binds), save its JSON and print sample bones."""
    print(f"{label}: {source}")
    bones = extract_skeleton(source)
    if source in SKYRIM_BEAST_SKELETONS:
        bones = with_beast_tail(bones, extract_skeleton(SKYRIM_BEAST_SKELETONS[source]))
        bones = with_body_binds(bones, SKYRIM_BODY_MESHES[source])
    save_json(bones, os.path.join(out_dir, out_name))
    for name in samples:
        if name in bones:
            t = _translation_from_m44(bones[name])
            print(f"    {name}: t=({t[0]:.3f}, {t[1]:.3f}, {t[2]:.3f})")
    return bones


_OB_SAMPLES = ('Bip01', 'Bip01 Pelvis', 'Bip01 Spine2', 'Bip01 Head',
               'Bip01 R Clavicle', 'Bip01 L Thigh')
_SK_SAMPLES = ('NPC Root [Root]', 'NPC Pelvis [Pelv]', 'NPC Spine2 [Spn2]',
               'NPC Head [Head]', 'NPC R Clavicle [RClv]', 'NPC L Thigh [LThg]')


def _print_comparison(ob_bones, sk_male):
    """Print each mapped bone's Oblivion vs Skyrim world translation."""
    from asset_convert.character.skyrim_overrides import OBLIVION_TO_SKYRIM_BONE_MAP
    print("--- Bone position comparison (Oblivion -> Skyrim male) ---")
    for ob_name, sk_name in sorted(OBLIVION_TO_SKYRIM_BONE_MAP.items()):
        ob = ob_bones.get(ob_name)
        sk = sk_male.get(sk_name)
        if ob and sk:
            ob_t = _translation_from_m44(ob)
            sk_t = _translation_from_m44(sk)
            delta = [sk_t[i] - ob_t[i] for i in range(3)]
            print(f"  {ob_name:30s} -> {sk_name:30s}  "
                  f"ob=({ob_t[0]:8.2f},{ob_t[1]:8.2f},{ob_t[2]:8.2f})  "
                  f"sk=({sk_t[0]:8.2f},{sk_t[1]:8.2f},{sk_t[2]:8.2f})  "
                  f"d=({delta[0]:7.2f},{delta[1]:7.2f},{delta[2]:7.2f})")
        elif ob and not sk:
            print(f"  {ob_name:30s} -> {sk_name:30s}  ** MISSING in Skyrim **")


def _emit_morrowind(out_dir):
    """Save both Morrowind bind skeletons, when the Morrowind install is registered.

    The skinned rest is the T-posed bind skeleton every vanilla skinned part
    shares, read from the reference body's chest part.
    See: docs/commentary/asset_convert_armor.md#morrowind-pose-cache
    """
    for female, out_name in MORROWIND_SKELETONS:
        try:
            bones = bind_skeleton(female)
        except FileNotFoundError:
            return
        if bones:
            save_json({n: m.tolist() for n, m in bones.items()},
                      os.path.join(out_dir, out_name))


def main():
    """Write every skeleton bone table under asset_convert/generated."""
    out_dir = os.path.join(str(paths.REPO), 'asset_convert', 'generated')
    os.makedirs(out_dir, exist_ok=True)

    ob_bones = _emit(out_dir, 'Reading Oblivion skeleton', OBLIVION_SKELETON,
                     'skeleton_bones_oblivion.json', _OB_SAMPLES)
    if os.path.isfile(FALLOUT_SKELETON):
        _emit(out_dir, 'Reading FO3/FNV skeleton', FALLOUT_SKELETON,
              'skeleton_bones_falloutnv.json', _OB_SAMPLES)
    _emit_morrowind(out_dir)
    sk_male = _emit(out_dir, 'Reading Skyrim male skeleton',
                    SKYRIM_SKELETON_MALE, 'skeleton_bones_skyrim_male.json',
                    _SK_SAMPLES)
    _emit(out_dir, 'Reading Skyrim female skeleton', SKYRIM_SKELETON_FEMALE,
          'skeleton_bones_skyrim_female.json', _SK_SAMPLES[:4])
    _print_comparison(ob_bones, sk_male)


if __name__ == '__main__':
    main()
