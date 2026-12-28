"""The bare skin a Fallout child's clothes show, in Skyrim's child skin.

See: docs/commentary/asset_convert_falloutnv.md#childrens-clothes
"""

from functools import lru_cache

import numpy as np
from scipy.spatial import cKDTree

from asset_convert.character.skin_replacement import is_body_skin_geometry
from asset_convert.nif.nifcore import NifFormat
from asset_convert.nif.sse_nif import read_nif
from asset_convert.sources.skyrim_assets import get_asset_bytes

#: Skyrim's naked child, whose textures keep the layout of Fallout's, and its head.
_CHILD_BODY, _CHILD_HEAD = (f'meshes/actors/character/character assets/{name}.nif' for name in ('childbody', 'childhead'))

#: How far from the head's edge the skin's own neck edge can lie, and the distance over which drawing it there fades.
_NECK_REACH, _NECK_FADE = 5.0, 6.0

#: The shape of it that is skin.
_BODY = b'BODY'


@lru_cache(maxsize=1)
def _skin_properties() -> list:
    """The shader and alpha of Skyrim's child skin."""
    roots = read_nif(get_asset_bytes(_CHILD_BODY)).roots
    return next(list(b.bs_properties) for b in roots[0].tree() if isinstance(b, NifFormat.NiTriBasedGeom) and b.name == _BODY)


def _edge(verts: np.ndarray, faces: np.ndarray) -> np.ndarray:
    """The ids of a surface's vertices on an open edge, seam twins counted as one."""
    group = np.unique(verts.round(2), axis=0, return_inverse=True)[1].ravel()
    sides = np.sort(np.vstack([group[faces[:, pair]] for pair in ([0, 1], [1, 2], [2, 0])]), axis=1)
    pairs, uses = np.unique(sides, axis=0, return_counts=True)
    return np.flatnonzero(np.isin(group, pairs[uses == 1]))


def _points(shape) -> tuple:
    """(vertices, triangles) of a shape, placed by its own translation."""
    at = shape.translation
    return (np.array([(p.x, p.y, p.z) for p in shape.data.vertices]) + (at.x, at.y, at.z),
            np.array([t for t in shape.data.get_triangles() if len(set(t)) == 3]))


@lru_cache(maxsize=1)
def _head_edge() -> np.ndarray:
    """The open edge at the foot of Skyrim's child head, where a body begins."""
    roots = read_nif(get_asset_bytes(_CHILD_HEAD)).roots
    verts, faces = _points(next(b for b in roots[0].tree() if isinstance(b, NifFormat.NiTriBasedGeom)))
    edge = verts[_edge(verts, faces)]
    return edge[edge[:, 2] < (verts[:, 2].min() + verts[:, 2].max()) / 2]


def _meet_head(shape) -> None:
    """Draw the neck edge of a skin shape onto the head's, the skin around it following."""
    verts, faces = _points(shape)
    edge = _edge(verts, faces)
    apart, nearest = cKDTree(_head_edge()).query(verts[edge])
    edge, goal = edge[apart < _NECK_REACH], _head_edge()[nearest[apart < _NECK_REACH]]
    if not len(edge):
        return
    away, leader = cKDTree(verts[edge]).query(verts)
    moves = (goal - verts[edge])[leader] * np.clip(1 - away / _NECK_FADE, 0, 1)[:, None]
    for point, (x, y, z) in zip(shape.data.vertices, moves.tolist()):
        point.x, point.y, point.z = point.x + x, point.y + y, point.z + z
    shape.data.update_center_radius()


def wear_child_skin(data) -> int:
    """Give every body-skin shape of a converted outfit Skyrim's child skin and join it to the child head; how many."""
    skins = [b for root in data.roots for b in root.tree() if is_body_skin_geometry(b)]
    for shape in skins:
        _meet_head(shape)
        for slot, prop in enumerate(_skin_properties()):
            shape.bs_properties[slot] = prop
    return len(skins)
