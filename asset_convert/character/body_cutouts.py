"""The openings Skyrim's body file has under its own underwear, and the skin patches a splice leaves out.

Skyrim's female body has no skin under its bra and briefs: the rims of those openings touch the
underwear shape. A splice that takes the skin alone shows them as holes.

See: docs/commentary/asset_convert_armor.md#ringed-skin
"""

from typing import NamedTuple

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

from asset_convert.character.skin_patch import patch_over
from asset_convert.character.skyrim_overrides import SBP_32_BODY

#: How near the underwear every point of an opening's rim lies; wrists, ankles and neck are 6 or more away.
_RIM_REACH = 1.5

#: The share of an opening's rim that must be spliced, and of its underwear left bare, for the underwear to be needed.
_SPLICED_RIM, _BARE_OPENING = 0.4, 0.3

#: The bare share of a bust opening from which skin fills it, and above which the underwear does.
_SKIN_FROM, _SKIN_TO = 0.02, 0.5

#: Armor this far along a rim point's normal, and this near its line, covers it.
_COVER_ALONG, _COVER_ASIDE = (-1.5, 6.0), 1.5

#: Armor this far along an underwear point's normal fills the opening, sunk below the skin or not.
_FILL_ALONG = (-5.0, 6.0)

#: How far under the armor's edge spliced underwear runs on.
_UNDERLAP = 6.0

#: Spacing of the points armor is sampled at, and the most cuts of one triangle edge.
_CLOUD_STEP, _MOST_CUTS = 1.0, 24


class Openings(NamedTuple):
    """A skin shape's welded triangles, their edges, the rims of the openings its underwear fills, and the
    skin that could fill each instead (None but for the bust)."""

    spots: np.ndarray
    edges: np.ndarray
    outer: np.ndarray
    rims: list
    patches: list


def placed(slot_shape) -> np.ndarray:
    """A body_slots.SlotShape's vertices in skeleton space."""
    t = slot_shape.shape.translation
    return slot_shape.arrays['verts'] + np.array([t.x, t.y, t.z])


def _weld(verts: np.ndarray) -> np.ndarray:
    """Each vertex's spot number; vertices in one place share it."""
    return np.unique(np.round(verts, 3), axis=0, return_inverse=True)[1].reshape(-1)


def _groups(pairs: np.ndarray, count: int) -> np.ndarray:
    """Each of `count` nodes' group number under the links `pairs`."""
    return connected_components(coo_matrix((np.ones(len(pairs)), pairs.T), shape=(count, count)), directed=False)[1]


def _vertex_parts(slot_shape) -> np.ndarray:
    """Each vertex's body part."""
    out = np.zeros(len(slot_shape.arrays['verts']), dtype=int)
    out[slot_shape.tris] = slot_shape.parts[:, None]
    return out


def find_openings(skin, underwear) -> Openings:
    """The openings of a skin SlotShape that the `underwear` SlotShapes of its file fill.

    `outer` flags, per edge, the borders that are not such a rim: neck, wrists and ankles.
    """
    points = placed(skin)
    spot = _weld(points)
    corners = spot[skin.tris]
    pairs = np.sort(np.concatenate((corners[:, :2], corners[:, 1:], corners[:, ::2])), axis=1)
    kinds, edges, uses = np.unique(pairs, axis=0, return_inverse=True, return_counts=True)
    border = uses == 1
    rims, patches, outer = [], [], border.copy()
    if underwear and border.any():
        cloth = cKDTree(np.concatenate([placed(u) for u in underwear]))
        part = np.concatenate([_vertex_parts(u) for u in underwear])
        loop = _groups(kinds[border], spot.max() + 1)
        for number in np.unique(loop[kinds[border][:, 0]]):
            rim = np.flatnonzero((loop[spot] == number) & np.isin(spot, kinds[border]))
            away, nearest = cloth.query(points[rim])
            if away.max() < _RIM_REACH:
                rims.append(rim)
                patches.append(patch_over(skin, rim) if (part[nearest] == SBP_32_BODY).all() else None)
                outer &= loop[kinds[:, 0]] != number
    return Openings(corners, edges.reshape(-1), outer, rims, patches)


def ringed_patches(openings: Openings, keep: np.ndarray) -> np.ndarray:
    """Per triangle: dropped, in a patch that reaches no outer border, so kept skin rings it."""
    dropped = np.flatnonzero(~keep)
    out = np.zeros(len(keep), dtype=bool)
    if not len(dropped):
        return out
    owner = np.tile(np.arange(len(keep)), 3)
    links = coo_matrix((np.ones(len(owner)), (owner, openings.edges)),
                       shape=(len(keep), len(openings.outer))).tocsr()[dropped]
    patch = connected_components(links @ links.T, directed=False)[1]
    open_side = (links @ openings.outer.astype(float)) > 0
    out[dropped] = ~np.isin(patch, patch[open_side])
    return out


def _normals(points: np.ndarray, tris: np.ndarray) -> np.ndarray:
    """Unit vertex normals from the triangles, seams welded."""
    spot, corner = _weld(points), points[tris]
    faces = np.cross(corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0])
    total = np.zeros((spot.max() + 1, 3))
    np.add.at(total, spot[tris], faces[:, None])
    return (total / np.maximum(np.linalg.norm(total, axis=1, keepdims=True), 1e-9))[spot]


def armor_cloud(shapes) -> np.ndarray:
    """Points at most `_CLOUD_STEP` apart over the armor's (vertices, triangles) shapes, as a KD-tree; None if empty."""
    out = []
    for verts, tris in shapes:
        corner = verts[tris]
        longest = np.linalg.norm(corner - np.roll(corner, 1, axis=1), axis=2).max(axis=1, initial=0)
        cuts = np.clip(np.ceil(longest / _CLOUD_STEP), 1, _MOST_CUTS).astype(int)
        for n in np.unique(cuts):
            a, b = np.array([(i, j) for i in range(n + 1) for j in range(n + 1 - i)]).T / n
            weights = np.stack((a, b, 1 - a - b), axis=1)
            out.append(np.einsum('wc,tcx->twx', weights, corner[cuts == n]).reshape(-1, 3))
    return cKDTree(np.concatenate(out)) if out else None


def _under(points: np.ndarray, normals: np.ndarray, cloud, along: tuple) -> np.ndarray:
    """Per point: armor lies within `along` of it on its normal, `_COVER_ASIDE` to the side at most."""
    out = np.zeros(len(points), dtype=bool)
    if cloud is None:
        return out
    for i, near in enumerate(cloud.query_ball_point(points, np.hypot(max(along), _COVER_ASIDE))):
        rel = cloud.data[near] - points[i]
        depth = rel @ normals[i]
        aside = np.linalg.norm(rel - depth[:, None] * normals[i], axis=1)
        out[i] = ((depth > along[0]) & (depth < along[1]) & (aside < _COVER_ASIDE)).any()
    return out


def covered(skin, cloud) -> np.ndarray:
    """Per vertex of a skin SlotShape: the armor `cloud` lies over it."""
    points = placed(skin)
    return _under(points, _normals(points, skin.tris), cloud, _COVER_ALONG)


def _bare_shares(skin, openings: Openings, kept_points: np.ndarray, underwear, cloud) -> list:
    """Per opening, the share of its underwear no armor covers; 0 where most of its rim is not spliced."""
    points, kept = placed(skin), cKDTree(kept_points)
    cloth = np.concatenate([placed(u) for u in underwear])
    facing = np.concatenate([_normals(placed(u), u.tris) for u in underwear])
    out = []
    for rim in (points[r] for r in openings.rims):
        middle = rim.mean(0)
        over = np.linalg.norm(cloth - middle, axis=1) < np.linalg.norm(rim - middle, axis=1).max()
        spliced = (kept.query(rim)[0] < 0.01).mean() >= _SPLICED_RIM
        out.append((~_under(cloth[over], facing[over], cloud, _FILL_ALONG)).mean() if spliced and over.any() else 0.0)
    return out


def _bare_part(piece, cloud) -> np.ndarray:
    """Per triangle of a SlotShape: within `_UNDERLAP` of a part of it no armor covers."""
    verts = placed(piece)
    bare = ~_under(verts, _normals(verts, piece.tris), cloud, _FILL_ALONG)
    if not bare.any():
        return np.zeros(len(piece.tris), dtype=bool)
    return (cKDTree(verts[bare]).query(verts)[0] < _UNDERLAP)[piece.tris].any(axis=1)


def opening_fills(skin, openings: Openings, kept_points: np.ndarray, underwear, cloud, claimed=None) -> list:
    """(SlotShape, its triangles) filling the bare part of every opening: skin over a bust the armor mostly
    covers, else the underwear.

    `kept_points` are the spliced skin's vertices and `cloud` the armor, both in skeleton space. Only the
    `claimed` body parts are filled (None: all): the actor's own body still draws the rest.
    See: docs/commentary/asset_convert_armor.md#skin-patch
    """
    shares = _bare_shares(skin, openings, kept_points, underwear, cloud) if underwear else []
    by_skin = [patch is not None and share < _SKIN_TO for share, patch in zip(shares, openings.patches)]
    out = [(patch, np.ones(len(patch.tris), dtype=bool)) for share, patch, own in
           zip(shares, openings.patches, by_skin) if own and share > _SKIN_FROM]
    rims = [placed(skin)[rim] for share, rim, own in zip(shares, openings.rims, by_skin)
            if share > _BARE_OPENING and not own]
    for cloth in underwear if rims else ():
        verts, spot = placed(cloth), _weld(placed(cloth))
        links = np.concatenate((spot[cloth.tris[:, :2]], spot[cloth.tris[:, 1:]]))
        piece = _groups(links, spot.max() + 1)[spot]
        wanted = np.unique(np.concatenate([piece[cKDTree(verts).query(rim)[1]] for rim in rims]))
        out.append((cloth, np.isin(piece[cloth.tris[:, 0]], wanted)))
    fills = []
    for piece, chosen in out:
        mine = np.isin(piece.parts, piece.parts if claimed is None else list(claimed))
        tris = piece.tris[chosen & mine & _bare_part(piece, cloud)]
        fills += [(piece, tris)] if len(tris) else []
    return fills
