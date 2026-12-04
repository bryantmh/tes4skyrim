"""
Weight-1 positions of spliced body-skin fill: the same spot on the vanilla _1 body.

The _1 worn mesh is the _0 mesh moved by a smooth fitted body morph, which
lands body-skin fill up to ~0.5 units off the real _1 body and opens slits
where it meets the actor's own skin. Vanilla `_0`/`_1` skin meshes share
topology, so a vertex lying on a _0 skin triangle has an exact place on the
_1 one: the same barycentric point.

See: docs/commentary/asset_convert_armor.md#weight-slider-variants
"""

from functools import lru_cache
from typing import NamedTuple

import numpy as np
from scipy.spatial import cKDTree

from asset_convert.character.body_slots import HEAD_NECKS, is_skin_shape, skin_bytes
from asset_convert.character.morrowind_fill import seat, sunk
from asset_convert.character.wrap_mesh import (closest_point_on_triangles, geom_triangles, geom_world,
                                               iter_skinned_geoms, read_nif)

#: Gender -> the vanilla skin mesh stems a fill is spliced from, every race's head neck included.
SKIN_STEMS = {female: body + tuple(stem for (f, _race), stem in HEAD_NECKS.items() if f == female)
              for female, body in ((False, ('malebody', 'malehands', 'malefeet')),
                                   (True, ('femalebody', 'femalehands', 'femalefeet')))}

#: A vertex this close to a _0 skin triangle lies on it.
ON_SKIN = 1e-3

#: A shape with more than this share of its vertices on the _0 skin is fill.
FILL_SHARE = 0.5

#: Nearest triangles (by centroid) searched per vertex.
_K = 8


def _shape_pairs(stem: str):
    """(triangles, _0 verts, _1 verts) per skin shape (`is_skin_shape`) of `stem` whose pair matches."""
    raws = [skin_bytes(f'{stem}_{w}.nif') for w in (0, 1)]
    if None in raws:
        return
    zero, one = (list(iter_skinned_geoms(read_nif(raw))) for raw in raws)
    for (s0, r0), (s1, r1) in zip(zero, one):
        if is_skin_shape(s0) and s0.data.num_vertices == s1.data.num_vertices:
            yield geom_triangles(s0), geom_world(s0, r0)[0], geom_world(s1, r1)[0]


@lru_cache(maxsize=2)
def skin_pair(female: bool):
    """(_0 triangle corners (m,3,3), _1 corners, centroid tree) of the gender's skin meshes, or None."""
    zero, one = [], []
    for stem in SKIN_STEMS[female]:
        for tris, v0, v1 in _shape_pairs(stem):
            zero.append(v0[tris])
            one.append(v1[tris])
    if not zero:
        return None
    zero, one = np.vstack(zero), np.vstack(one)
    return zero, one, cKDTree(zero.mean(axis=1))


def _barycentric(p, a, b, c) -> np.ndarray:
    """(n, 3) barycentric weights of points `p` on triangles (a, b, c)."""
    ab, ac, ap = b - a, c - a, p - a
    d00, d01, d11 = (ab * ab).sum(1), (ab * ac).sum(1), (ac * ac).sum(1)
    d20, d21 = (ap * ab).sum(1), (ap * ac).sum(1)
    den = np.where(np.abs(d00 * d11 - d01 * d01) < 1e-12, 1.0, d00 * d11 - d01 * d01)
    v = (d11 * d20 - d01 * d21) / den
    w = (d00 * d21 - d01 * d20) / den
    return np.stack([1.0 - v - w, v, w], axis=1)


class SkinPlaces(NamedTuple):
    """A weight-0 mesh's on-skin vertices and their _1 places, its fill and armor, and armor sunk at _0."""

    places: list
    fill: list
    armor: list
    sunk: np.ndarray


def skin_places(data, female: bool) -> SkinPlaces:
    """`SkinPlaces` of the weight-0 `data`: (shape, on-skin mask, _1 places) per shape touching the _0 skin."""
    places = []
    for shape, _root in iter_skinned_geoms(data):
        points = np.array([[v.x, v.y, v.z] for v in shape.data.vertices], dtype=np.float64)
        on, ones = carry_to_weight1(points, female)
        if on.any():
            places.append((shape, on, ones))
    fill = [shape for shape, on, _ones in places if on.mean() > FILL_SHARE]
    armor = [shape for shape, _root in iter_skinned_geoms(data)
             if shape.skin_instance.num_bones > 1 and not any(shape is f for f in fill)]
    return SkinPlaces(places, fill, armor, sunk(armor, fill))


def put_places(found: SkinPlaces) -> None:
    """Write the _1 places, then seat armor sunk behind the fill that was clear of it at _0."""
    for shape, on, points in found.places:
        for i, (x, y, z) in zip(np.flatnonzero(on), points):
            vertex = shape.data.vertices[i]
            vertex.x, vertex.y, vertex.z = float(x), float(y), float(z)
    seat(found.armor, found.fill, fixed=found.sunk)


def carry_to_weight1(points: np.ndarray, female: bool):
    """(mask of `points` on the _0 skin, their places on the _1 skin)."""
    pair = skin_pair(female)
    if pair is None or not len(points):
        return np.zeros(len(points), bool), np.zeros((0, 3))
    zero, one, tree = pair
    cand = tree.query(points, k=min(_K, len(zero)))[1].reshape(len(points), -1)
    corners = zero[cand]
    cp = closest_point_on_triangles(points[:, None, :], corners[..., 0, :], corners[..., 1, :],
                                    corners[..., 2, :])
    dist = np.linalg.norm(cp - points[:, None, :], axis=2)
    best = cand[np.arange(len(points)), dist.argmin(axis=1)]
    on = dist.min(axis=1) < ON_SKIN
    bary = _barycentric(points[on], *(zero[best[on], i] for i in range(3)))
    return on, np.einsum('pi,pij->pj', bary, one[best[on]])
