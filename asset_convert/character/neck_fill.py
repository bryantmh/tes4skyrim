"""The skin between Skyrim's neck and a collar cut for the source game's longer one.

See: docs/commentary/asset_convert_armor.md#neck-fill
"""

import numpy as np
from scipy.spatial import cKDTree

from asset_convert.character.body_cutouts import placed
from asset_convert.character.dismember_falloutnv import is_cap_skin
from asset_convert.character.mesh_rays import ray_hits
from asset_convert.character.wrap_mesh import geom_triangles, geom_world, iter_skinned_geoms

#: How much lower the source heads' necks end than Skyrim's: Fallout's at z 105.4, Oblivion's at 106.8, Skyrim's at 109.3.
_REACH = 3.9

#: Height above which a body's open edge is the one its head meets.
_NECK_FLOOR = 105.0

#: How far a look down at the neck reaches.
_SIGHT = 60.0


def cloth(data) -> np.ndarray:
    """(n,3,3) corners of what a worn piece shows: not the wound caps, unseen until a limb is cut off."""
    out = [np.zeros((0, 3, 3))]
    for shape, root in iter_skinned_geoms(data):
        if not is_cap_skin(shape.skin_instance):
            out.append(geom_world(shape, root)[0][geom_triangles(shape)])
    return np.concatenate(out)


def with_neck(skin_info: dict, body_nif: str) -> dict:
    """`collect_skin_info`'s result, asking for the neck of `body_nif` too."""
    entry = skin_info.get(body_nif) or {'bones': set(), 'sections': [], 'section_tris': []}
    return {**skin_info, body_nif: {**entry, 'neck': True}}


def _seen(points: np.ndarray, middle: np.ndarray, corners: np.ndarray) -> np.ndarray:
    """Per point around `middle`: someone looking down at it from outside sees it past the cloth `corners`."""
    out = points - middle
    out[:, 2] = 0.0
    out /= np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-6)
    return ~ray_hits(points, out + np.array([0.0, 0.0, 1.0]), corners, 1e-3, _SIGHT).any(axis=1)


def neck_band(skin, openings, corners: np.ndarray):
    """The triangles of a skin SlotShape a source neck would reach over; None when the cloth `corners` hide them all."""
    points = placed(skin)
    sides = skin.tris[:, [[0, 1], [1, 2], [0, 2]]].transpose(1, 0, 2).reshape(-1, 2)
    edge = np.unique(sides[openings.outer[openings.edges]])
    edge = edge[points[edge, 2] > _NECK_FLOOR]
    if not len(edge):
        return None
    apart = cKDTree(points[edge]).query(points)[0]
    band = (apart[skin.tris] <= _REACH).any(axis=1)
    spots = np.unique(skin.tris[band])
    return band if _seen(points[spots], points[edge].mean(axis=0), corners).any() else None
