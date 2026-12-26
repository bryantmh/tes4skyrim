"""World-space bark, leaf cards and collision of one tree, built from the native SpeedTree generator's output.

See: docs/commentary/asset_convert_speedtree.md#native-generator
"""
from dataclasses import dataclass, field
from math import gcd

import numpy as np

from asset_convert.speedtree.spt_leaves import leaf_groups
from asset_convert.speedtree.spt_native import EngineTree, generate
from asset_convert.speedtree.spt_parser import SptTree

#: World units per SpeedTree unit.
WORLD_SCALE = 10.0
#: Median tube radius (world units) a branch needs to be solid.
COLLISION_MIN_RADIUS = 5.0
#: Share of a repaired block's faces that must agree with the generator's own normals.
REPAIR_MIN_AGREE = 0.60
#: Share of the vertices the strips must reach before the rest is repaired.
REPAIR_MIN_COVERAGE = 0.50
#: Longest edge a repair triangle may have, as a share of the tree's diagonal.
REPAIR_MAX_EDGE = 0.10


# ---------------------------------------------------------------------------
# Strips to triangles
# ---------------------------------------------------------------------------

def strips_to_triangles(strips) -> np.ndarray:
    """Triangle strips as triangles, without the degenerate joins and with a strip's alternating winding."""
    tris = []
    for strip in strips:
        for k in range(len(strip) - 2):
            a, b, c = int(strip[k]), int(strip[k + 1]), int(strip[k + 2])
            if a != b and b != c and a != c:
                tris.append((a, b, c) if k % 2 == 0 else (a, c, b))
    return np.asarray(tris, np.int32).reshape(-1, 3)


# ---------------------------------------------------------------------------
# Tubes the strips leave out
# ---------------------------------------------------------------------------

def _no_triangles() -> np.ndarray:
    """An empty triangle array."""
    return np.zeros((0, 3), np.int32)


def _median_radius(offsets: np.ndarray) -> float:
    """The median length of `offsets` along their last axis."""
    return float(np.median(np.linalg.norm(offsets, axis=-1)))


def _orphan_blocks(coords: np.ndarray, strips) -> list:
    """(start, length) of each vertex run no strip references; none when the strips reach too little."""
    covered = np.zeros(len(coords), bool)
    for strip in strips:
        covered[strip] = True
    finite = np.isfinite(coords).all(1)
    loose = np.flatnonzero(~covered & finite)
    if not len(loose) or covered.sum() / finite.sum() < REPAIR_MIN_COVERAGE:
        return []
    runs = np.split(loose, np.flatnonzero(np.diff(loose) > 1) + 1)
    return [(int(run[0]), len(run)) for run in runs]


def _ring_misfit(rings: np.ndarray) -> float:
    """How far (rings, vertices, 3) is from thin round slices of one tube; 0 is a perfect fit."""
    centers = rings.mean(1)
    offsets = rings - centers[:, None]
    radii = np.linalg.norm(offsets, axis=2)
    misfit = float(np.mean(radii.std(1) / (radii.mean(1) + 1e-9)))
    axis = centers[-1] - centers[0]
    length = np.linalg.norm(axis)
    if length > 1e-9:
        along = np.abs(offsets @ (axis / length))
        step = float(np.mean(np.linalg.norm(np.diff(centers, axis=0), axis=1)))
        misfit += float(np.mean(along)) / (step + 1e-9)
    return misfit


def _ring_size(block: np.ndarray, shared: int) -> int:
    """The vertices per ring that best make `block` a tube, or 0; `shared` divides every block's length."""
    count = len(block)
    sizes = [k for k in range(3, min(count // 2, 64) + 1) if count % k == 0]
    if shared not in sizes and count >= 2 * shared:
        sizes.append(shared)
    return min(sizes, key=lambda k: _ring_misfit(block.reshape(-1, k, 3)), default=0)


def _stitch(coords: np.ndarray, start: int, count: int, shared: int) -> np.ndarray:
    """Triangles joining the rings of one vertex run, facing away from the tube's axis; empty if it is no tube."""
    size = _ring_size(coords[start:start + count], shared)
    if not size:
        return _no_triangles()
    rings = coords[start:start + count].reshape(-1, size, 3)
    centers = rings.mean(1)
    steps = np.linalg.norm(np.diff(centers, axis=0), axis=1)
    typical = float(np.median(steps))
    if typical <= 1e-9 or _median_radius(rings - centers[:, None]) > typical * 6.0:
        return _no_triangles()
    tris = []
    for r in np.flatnonzero(steps <= max(typical * 3.0, 1e-6)):
        a = start + r * size + np.arange(size - 1, dtype=np.int64)
        near = np.stack([a, a + size, a + 1], 1)
        far = np.stack([a + 1, a + size, a + size + 1], 1)
        pa, pb, pc = coords[near[:, 0]], coords[near[:, 1]], coords[near[:, 2]]
        outward = (pa + pb + pc) / 3.0 - 0.5 * (centers[r] + centers[r + 1])
        if np.sum(np.einsum('ij,ij->i', np.cross(pb - pa, pc - pa), outward)) < 0.0:
            near, far = near[:, ::-1], far[:, ::-1]
        tris += [near, far]
    return np.concatenate(tris)


def _agrees(coords: np.ndarray, normals: np.ndarray, tris: np.ndarray) -> bool:
    """Whether enough of `tris` face the way the generator's normals at their corners point."""
    pa, pb, pc = coords[tris[:, 0]], coords[tris[:, 1]], coords[tris[:, 2]]
    corner = (normals[tris[:, 0]] + normals[tris[:, 1]] + normals[tris[:, 2]]) / 3.0
    votes = np.einsum('ij,ij->i', np.cross(pb - pa, pc - pa), corner)
    votes = votes[np.isfinite(votes)]
    return bool(len(votes)) and (votes > 0).mean() >= REPAIR_MIN_AGREE


def _drop_long(coords: np.ndarray, tris: np.ndarray) -> np.ndarray:
    """`tris` without those having an edge long for the tree, which are always mis-stitches."""
    corners = coords[tris]
    edges = np.linalg.norm(corners - np.roll(corners, 1, axis=1), axis=2).max(1)
    finite = coords[np.isfinite(coords).all(1)]
    return tris[edges <= REPAIR_MAX_EDGE * float(np.linalg.norm(finite.max(0) - finite.min(0)))]


def orphan_ring_triangles(coords: np.ndarray, strips, normals: np.ndarray) -> np.ndarray:
    """Triangles for the tubes the strips leave out, a flared trunk base among them.

    See: docs/commentary/asset_convert_speedtree.md#missing-strips
    """
    blocks = _orphan_blocks(coords, strips)
    shared = gcd(*(count for _, count in blocks))
    if shared < 3:
        return _no_triangles()
    made = [_stitch(coords, start, count, shared) for start, count in blocks]
    kept = [tris for tris in made if len(tris) and _agrees(coords, normals, tris)]
    return _drop_long(coords, np.concatenate(kept).astype(np.int32)) if kept else _no_triangles()


# ---------------------------------------------------------------------------
# Texture coordinates
# ---------------------------------------------------------------------------

def _root(parent: np.ndarray, x: int) -> int:
    """The vertex standing for `x`'s island, shortening the path to it."""
    while parent[x] != x:
        parent[x] = parent[parent[x]]
        x = parent[x]
    return x


def rebase_uvs(uvs: np.ndarray, tris: np.ndarray) -> np.ndarray:
    """`uvs` less the whole tiles each connected island is offset by, which cost float precision.

    See: docs/commentary/asset_convert_speedtree.md#bark-uv-offset
    """
    parent = np.arange(len(uvs), dtype=np.int64)
    for a, b, c in tris:
        for other in (b, c):
            parent[_root(parent, other)] = _root(parent, a)
    roots = np.array([_root(parent, i) for i in range(len(uvs))], dtype=np.int64)
    out = uvs.copy()
    for root in np.unique(roots):
        island = roots == root
        out[island] -= np.floor(uvs[island].min(0))
    return out


# ---------------------------------------------------------------------------
# Tree geometry
# ---------------------------------------------------------------------------

@dataclass
class TreeGeometry:
    """One tree in world units; `leaf_groups` holds a dict of arrays per leaf texture."""

    bark_verts: np.ndarray
    bark_normals: np.ndarray
    bark_uvs: np.ndarray
    bark_colors: np.ndarray
    bark_tris: np.ndarray
    clear_trunk: float
    leaf_groups: list
    collision_verts: list = field(default_factory=list)
    collision_tris: list = field(default_factory=list)


def _add_collision(geo: TreeGeometry, strips, remap: np.ndarray) -> None:
    """Make every branch thick enough solid, or the whole bark when none is; one strip is one branch's tube.

    `remap` gives a strip's vertices their place in the bark.
    """
    verts = geo.bark_verts
    for strip in strips:
        used, corners = np.unique(remap[strip], return_inverse=True)
        points = verts[used]
        if len(points) < 6:
            continue
        offsets = points - points.mean(0)
        axis = np.linalg.svd(offsets, full_matrices=False)[2][0]
        if _median_radius(offsets - np.outer(offsets @ axis, axis)) < COLLISION_MIN_RADIUS:
            continue
        geo.collision_verts.append(points)
        geo.collision_tris.append(strips_to_triangles([corners]))
    if not geo.collision_verts:
        geo.collision_verts.append(verts)
        geo.collision_tris.append(geo.bark_tris)


def _finite_rows(values: np.ndarray, fill: tuple) -> np.ndarray:
    """`values` with `fill` in place of each row that is not finite: a degenerate branch has NaN normals."""
    values[~np.isfinite(values).all(1)] = fill
    return values


def _in_world(tree: SptTree, raw: EngineTree, seed: int | None) -> TreeGeometry:
    """`raw`, which `tree` generated with `seed`, in world units."""
    tris = np.concatenate([strips_to_triangles(raw.strips), orphan_ring_triangles(raw.coords, raw.strips, raw.normals)])
    if not len(tris):
        raise ValueError(f'{tree.path}: the tree has no bark')
    used = np.unique(tris)
    remap = np.full(len(raw.coords), -1, np.int32)
    remap[used] = np.arange(len(used), dtype=np.int32)
    geo = TreeGeometry(
        bark_verts=_finite_rows(raw.coords[used] * np.float32(WORLD_SCALE), (0.0, 0.0, 0.0)),
        bark_normals=_finite_rows(raw.normals[used], (0.0, 0.0, 1.0)),
        bark_uvs=rebase_uvs(raw.uvs[used], remap[tris]),
        bark_colors=np.ones((len(used), 4), np.float32),
        bark_tris=remap[tris],
        clear_trunk=raw.clear_trunk * WORLD_SCALE,
        leaf_groups=leaf_groups(tree, raw.leaf_centers * np.float32(WORLD_SCALE), WORLD_SCALE, seed))
    _add_collision(geo, raw.strips, remap)
    return geo


def build_tree(tree: SptTree, seed: int | None = None) -> TreeGeometry:
    """The geometry SpeedTreeRT builds for `tree`; without a `seed`, with the one the .spt stores."""
    return _in_world(tree, generate(tree, 1 if seed is None else seed), seed)
