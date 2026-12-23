"""
Where a Morrowind worn piece's Skyrim skin fill is cut, and seating its armor over it.

The fill is cut exactly along the Morrowind reference body's part borders,
fitted onto the Skyrim body: skin stays where the actor's own uncovered part
would show (`SkinFill.shown`).

See: docs/commentary/asset_convert_armor.md#morrowind-skin-fill
See: docs/commentary/asset_convert_armor.md#exact-skin-cut
"""

from functools import lru_cache

import numpy as np
from scipy.spatial import cKDTree

from asset_convert.character.body_slots import is_skin_shape, slot_shapes
from asset_convert.character.body_wrap import field_path
from asset_convert.character.mesh_cut import LabeledSurface
from asset_convert.character.wrap_mesh import (closest_point_on_triangles, group_mean, iter_skinned_geoms,
                                               weld_groups)

#: Armor this close to the skin fill's surface is tested for sinking behind it.
_SEAT_REACH = 2.0

#: How far outside the skin fill a seated armor vertex ends.
_SEAT_MARGIN = 0.2

#: Armor triangles tested beneath each skin point, and the rounds of pushing them out.
_COVER_K, _SEAT_PASSES = 16, 3


@lru_cache(maxsize=2)
def _reference(female: bool):
    """Morrowind's reference body fitted onto the Skyrim body, labeled by INDX slot, or None."""
    path = field_path(female, 'morrowind')
    if not path.exists():
        return None
    with np.load(path, allow_pickle=False) as z:
        if 'mw_slot' not in z:
            return None
        return LabeledSurface.from_vertex_labels(z['dst0'], z['tris'], z['mw_slot'])


def skin_field(fill, points, female: bool) -> np.ndarray:
    """Per Skyrim body point: negative where the actor's own skin shows under the piece."""
    reference = _reference(female)
    if reference is None:
        return np.ones(len(points))
    return reference.field(points, fill.shown())


def _vertices(shape) -> np.ndarray:
    """A shape's stored vertices as (n, 3)."""
    return np.array([[v.x, v.y, v.z] for v in shape.data.vertices], dtype=np.float64)


def _surface(shapes) -> tuple:
    """(verts, tris) of `shapes` stacked into one triangle soup."""
    verts, tris, offset = [], [], 0
    for shape in shapes:
        verts.append(_vertices(shape))
        tris.append(np.array([[t.v_1, t.v_2, t.v_3] for t in shape.data.triangles],
                             dtype=np.int64).reshape(-1, 3) + offset)
        offset += len(verts[-1])
    return np.vstack(verts), np.vstack(tris)


def _seat_offsets(points, surface) -> np.ndarray:
    """Per point: the push along the nearest fill normal out to _SEAT_MARGIN, zero if not sunk."""
    verts, tris = surface
    normals = np.cross(verts[tris[:, 1]] - verts[tris[:, 0]], verts[tris[:, 2]] - verts[tris[:, 0]])
    normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-12)
    k = min(8, len(tris))
    cand = cKDTree(verts[tris].mean(axis=1)).query(points, k=k)[1].reshape(len(points), k)
    cp = closest_point_on_triangles(points[:, None, :], verts[tris[cand, 0]],
                                    verts[tris[cand, 1]], verts[tris[cand, 2]])
    dist = np.linalg.norm(cp - points[:, None, :], axis=2)
    best = np.argmin(dist, axis=1)
    rows = np.arange(len(points))
    normal = normals[cand[rows, best]]
    signed = np.einsum('pi,pi->p', points - cp[rows, best], normal)
    sunk = (dist[rows, best] < _SEAT_REACH) & (signed < 0.0)
    return normal * ((_SEAT_MARGIN - signed) * sunk)[:, None]


def sunk(armor_shapes, fill_shapes) -> np.ndarray:
    """Per armor vertex (shapes stacked): whether it lies sunk behind the skin fill."""
    if not armor_shapes or not fill_shapes:
        return np.zeros(sum(s.data.num_vertices for s in armor_shapes), bool)
    points = np.vstack([_vertices(s) for s in armor_shapes])
    return np.linalg.norm(_seat_offsets(points, _surface(fill_shapes)), axis=1) > 0


def _body_skin(female: bool, weight: int, partitions) -> tuple:
    """(points, outward normals) sampled over the actor's own skin in `partitions`: triangle corners and centers."""
    points, normals = [], []
    for ss in slot_shapes(f"{'femalebody' if female else 'malebody'}_{weight}.nif"):
        tris = ss.tris[np.isin(ss.parts, list(partitions))]
        if not is_skin_shape(ss.shape) or not len(tris):
            continue
        t = ss.shape.translation
        corners = (ss.arrays['verts'] + np.array([t.x, t.y, t.z]))[tris]
        normal = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
        normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-12)
        points += [corners.reshape(-1, 3), corners.mean(axis=1)]
        normals += [np.repeat(normal, 3, axis=0), normal]
    return (np.vstack(points), np.vstack(normals)) if points else (np.zeros((0, 3)), np.zeros((0, 3)))


def _depths_under(points, normals, tris) -> np.ndarray:
    """(points x k) how far straight beneath each skin point its k nearest triangles lie, 0 for a miss; and their ids."""
    k = min(_COVER_K, len(tris))
    near = cKDTree(tris.mean(axis=1)).query(points, k=k)[1].reshape(len(points), k)
    a, e1, e2 = tris[near, 0], tris[near, 1] - tris[near, 0], tris[near, 2] - tris[near, 0]
    down = np.broadcast_to(-normals[:, None, :], a.shape)
    h = np.cross(down, e2)
    det = np.einsum('pki,pki->pk', e1, h)
    inv = np.where(np.abs(det) > 1e-9, 1.0 / np.where(np.abs(det) > 1e-9, det, 1.0), np.nan)
    s = points[:, None, :] - a
    q = np.cross(s, e1)
    u = inv * np.einsum('pki,pki->pk', s, h)
    v = inv * np.einsum('pki,pki->pk', down, q)
    depth = inv * np.einsum('pki,pki->pk', e2, q)
    hit = (u >= 0) & (v >= 0) & (u + v <= 1) & (depth > -_SEAT_MARGIN) & (depth < _SEAT_REACH)
    return np.where(hit, depth + _SEAT_MARGIN, 0.0), near


def seat_over_body(data, fill, female: bool, weight: int = 0) -> int:
    """Push a worn piece's faces out over the skin the body goes on drawing under it; how many vertices moved.

    See: docs/commentary/asset_convert_armor.md#knee-skin
    """
    armor = [shape for shape, _root in iter_skinned_geoms(data)]
    points, normals = _body_skin(female, weight, fill.over_body() if fill else ())
    if not armor or not len(points):
        return 0
    start, tris = _surface(armor)
    verts = start.copy()
    for _ in range(_SEAT_PASSES):
        depth, near = _depths_under(points, normals, verts[tris])
        row, col = np.nonzero(depth)
        order = np.argsort(depth[row, col])
        push = np.zeros_like(verts)
        push[tris[near[row, col][order]]] = (normals[row] * depth[row, col][:, None])[order][:, None, :]
        verts += push
    return _push_out(armor, verts - start)


def seat(armor_shapes, fill_shapes, fixed=None) -> int:
    """Push armor sunk behind the skin fill out over it, but for `fixed` vertices; how many moved."""
    if not armor_shapes or not fill_shapes:
        return 0
    return _push_out(armor_shapes, _seat_offsets(_stacked(armor_shapes), _surface(fill_shapes)), fixed)


def _stacked(shapes) -> np.ndarray:
    """The vertices of `shapes`, stacked in order."""
    return np.vstack([_vertices(s) for s in shapes])


def _push_out(armor_shapes, push, fixed=None) -> int:
    """Move the stacked vertices of `armor_shapes` by `push`, seam twins alike, but for `fixed`; how many moved."""
    points = _stacked(armor_shapes)
    wg = weld_groups(points)
    push = group_mean(push, wg, int(wg.max()) + 1)[wg]
    if fixed is not None:
        push[np.bincount(wg, weights=fixed, minlength=int(wg.max()) + 1)[wg] > 0] = 0.0
    offset = 0
    for shape in armor_shapes:
        n = shape.data.num_vertices
        for v, (x, y, z) in zip(shape.data.vertices, points[offset:offset + n]
                                + push[offset:offset + n]):
            v.x, v.y, v.z = float(x), float(y), float(z)
        offset += n
    return int((np.linalg.norm(push, axis=1) > 0).sum())
