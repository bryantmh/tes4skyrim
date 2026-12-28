"""The skin that shows beside clothes of ours, added to them from the player's own Skyrim body.

An item that claims a part of the body hides all of it, so what its cloth leaves bare must be in its own mesh. The mesh
that ships names only which triangles of Skyrim's body those are; the Meshes step copies them in.
See: docs/commentary/assets_redguard_visual_overhaul.md#worn-skin
"""
from functools import lru_cache

import numpy as np

from asset_convert.character.body_slots import skin_bytes, slot_shapes, write_geometry, write_weights
from asset_convert.character.wrap_mesh import iter_skinned_geoms, read_nif
from asset_convert.nif.sse_nif import NifFormat

#: What the names of shapes borrowed from Skyrim start with; a pack never holds them.
BORROWED = 'Skyrim:'
#: The files of the body by sex (`c` for a child), in the order their triangles are numbered; %d is the weight.
SKINS = {'m': ('malebody_%d.nif', 'malehands_%d.nif', 'malefeet_%d.nif'), 'f': ('femalebody_%d.nif', 'femalehands_%d.nif', 'femalefeet_%d.nif'), 'c': ('childbody.nif',)}
#: Bones per partition and per point, as Skyrim's bodies have.
PER_PARTITION, PER_POINT = 18, 4


@lru_cache(None)
def skin_triangles(sex: str, weight: int = 0) -> tuple:
    """((slot shape, its place in the file, the number of its first triangle), ...) of a sex's body."""
    out, start = [], 0
    for name in SKINS[sex]:
        for place, skin in enumerate(slot_shapes(name.replace('%d', str(weight)))):
            out.append((name, place, skin, start))
            start += len(skin.tris)
    return tuple(out)


def add_skin(data, shown, sex: str, weight: int) -> None:
    """Add the triangles `shown` (their numbers) of a sex's body to the worn mesh `data`, each in its own biped slot."""
    root, shown = data.roots[0], np.asarray(shown, int)
    bones = {block.name: block for block in root.tree() if isinstance(block, NifFormat.NiNode)}
    for name, place, skin, start in skin_triangles(sex, weight):
        wanted = shown[(shown >= start) & (shown < start + len(skin.tris))] - start
        if len(wanted):
            shape = fresh_shape(name.replace('%d', str(weight)), place)
            _trim(shape, skin, wanted)
            _hang(shape, root, bones)


def fresh_shape(name: str, place: int):
    """The skin shape at `place` of one of Skyrim's body files, from a new read of it."""
    return [shape for shape, _ in iter_skinned_geoms(read_nif(skin_bytes(name)))][place]


def _trim(shape, skin, wanted) -> None:
    """Leave only the triangles `wanted` of `skin` in its new `shape`."""
    used = write_geometry(shape, skin.arrays, skin.tris[wanted])
    write_weights(shape.skin_instance.data, skin.arrays['weights'][used])
    shape.skin_instance.skin_partition = None
    shape.update_skin_partition(maxbonesperpartition=PER_PARTITION, maxbonespervertex=PER_POINT, trianglepartmap=skin.parts[wanted].tolist())
    for part in shape.skin_instance.partitions:
        part.part_flag.pf_editor_visible = 1
    if 'tangents' not in skin.arrays:
        shape.update_tangent_space()
    shape.name = (BORROWED + shape.name.decode('latin1')).encode('latin1')


def _hang(shape, root, bones: dict) -> None:
    """Hang a skin `shape` on the `bones` of `root`, adding those the clothes do not use."""
    held = shape.skin_instance
    held.skeleton_root = root
    for k, bone in enumerate(held.bones):
        if bone.name not in bones:
            bone.set_children([])
            root.add_child(bone)
            bones[bone.name] = bone
        held.bones[k] = bones[bone.name]
    root.add_child(shape)


def borrowed(shape) -> bool:
    """Whether a shape of a worn mesh is Skyrim's."""
    return bytes(shape.name).decode('latin1').startswith(BORROWED)
