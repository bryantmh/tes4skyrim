"""Gear authored on another game's head: the head-fit pack from that head onto Skyrim's.

Hair and head gear share it, so both fit through one field per source head.
See: docs/commentary/asset_convert_armor.md#hair-source-head
"""

from functools import lru_cache

import numpy as np

from asset_convert.character import head_fit
from asset_convert.character.wrap_mesh import block_name, geom_triangles, m44_to_np, read_nif
from asset_convert.nif.nifcore import NifFormat

#: The head bone's name, in Oblivion's and Fallout's rigs and in Skyrim's.
HEAD_BONES = ('Bip01 Head', 'NPC Head [Head]')


def head_bone_origin(shape) -> np.ndarray:
    """Where `shape`'s vertices put its head bone at bind; zero for a shape without one.

    See: docs/commentary/asset_convert_armor.md#source-head-space
    """
    skin = shape.skin_instance
    for bone, bind in zip(skin.bones, skin.data.bone_list) if skin is not None and skin.data is not None else ():
        if bone is not None and block_name(bone) in HEAD_BONES:
            return np.linalg.inv(m44_to_np(bind.get_transform()))[3, :3]
    return np.zeros(3)


def head_space(path: str) -> tuple:
    """(verts, tris) of a source head or head gear mesh about its head bone."""
    data = read_nif(path)
    parts = [(np.array([[v.x, v.y, v.z] for v in b.data.vertices], dtype=np.float64) - head_bone_origin(b),
              geom_triangles(b))
             for root in data.roots if root is not None for b in root.tree()
             if isinstance(b, (NifFormat.NiTriShape, NifFormat.NiTriStrips))
             and b.data is not None and b.data.num_vertices]
    offs = np.cumsum([0] + [len(v) for v, _t in parts])
    return (np.vstack([v for v, _t in parts]),
            np.vstack([t + offs[i] for i, (_v, t) in enumerate(parts)]))


@lru_cache(maxsize=None)
def read_head(path: str) -> tuple:
    """`head_space` of a source head, read once per process."""
    return head_space(path)


def fit_race(female: bool, source_head, race=None, group=None) -> tuple:
    """(race, group) to fit gear authored on `source_head` with; the inputs unchanged when it is None.

    The race is `source_head`'s pack onto the head `race`/`group` select (head_fit.register_source_pack).
    """
    if not source_head:
        return race, group
    sv, st = read_head(source_head)
    key = '%s|%s|%s' % (source_head, race, group)
    return head_fit.register_source_pack(female, key, sv, st, race=race, group=group), None
