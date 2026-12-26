"""Sculpt detail onto an original low-polygon model, using the model itself as the base form.

The source mesh (the cage) becomes a signed distance field, rounded per region, and strokes are blended into it at
the places the source paints them. See: docs/commentary/assets_redguard_visual_overhaul.md#cage-sculpting
"""
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
import json
import os
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter, map_coordinates

from core.heavy_lock import hold_heavy_lock


def edge_gap(p, a, b):
    """Squared distance from each point to segment ab."""
    ab, ap = b - a, p - a
    t = np.clip(ap @ ab / max(ab @ ab, 1e-9), 0, 1)
    return ((ap - t[:, None] * ab) ** 2).sum(1)


def triangle_gap(p, a, b, c):
    """(squared distance, signed solid angle) from each point to triangle abc."""
    normal = np.cross(b - a, c - a)
    over = np.ones(len(p), bool)
    for start, end in ((a, b), (b, c), (c, a)):
        over &= (p - start) @ np.cross(normal, end - start) >= 0
    sides = np.minimum(np.minimum(edge_gap(p, a, b), edge_gap(p, b, c)), edge_gap(p, c, a))
    height = (p - a) @ normal
    gap = np.where(over, height ** 2 / max(normal @ normal, 1e-9), sides)
    u, v, w = a - p, b - p, c - p
    lu, lv, lw = (np.sqrt((x * x).sum(1)) for x in (u, v, w))
    below = lu * lv * lw + (u * v).sum(1) * lw + (v * w).sum(1) * lu + (w * u).sum(1) * lv
    return gap, 2 * np.arctan2(-height, below)


def distance_chunk(job):
    """(signed distance, nearest triangle) for one block of points."""
    points, tris = job
    best, which = np.full(len(points), 1e18), np.zeros(len(points), np.int32)
    angle = np.zeros(len(points))
    for index, (a, b, c) in enumerate(tris):
        gap, turn = triangle_gap(points, a, b, c)
        closer = gap < best
        best[closer], which[closer] = gap[closer], index
        angle += turn
    return (np.sqrt(best) * np.where(np.abs(angle) > 2 * np.pi, -1, 1)).astype(np.float32), which


def cage_distance(points, tris):
    """(signed distance, nearest triangle) per point; the winding number gives the sign, so small holes are fine."""
    hold_heavy_lock("Redguard sculpt")
    jobs = [(block, tris) for block in np.array_split(points, len(points) // 40000 + 1)]
    with ProcessPoolExecutor(max(1, os.cpu_count() - 1)) as pool:
        dist, near = zip(*pool.map(distance_chunk, jobs))
    return np.concatenate(dist), np.concatenate(near)


class Cage:
    """The source mesh as sampled fields: its distance at several roundings, and soft masks of triangle groups."""

    def __init__(self, tris, groups, sigmas=(3, 8, 14, 22), step=4.0, pad=100.0):
        """Sample `tris` (n,3,3) on a grid; `groups` is {name: bool per triangle}."""
        self.step, self.sigmas = step, np.asarray(sigmas, float)
        self.low = np.floor((tris.min((0, 1)) - pad) / step) * step
        shape = np.ceil((tris.max((0, 1)) + pad - self.low) / step).astype(int) + 1
        axes = [self.low[i] + step * np.arange(shape[i]) for i in range(3)]
        points = np.stack(np.meshgrid(*axes, indexing="ij"), -1).reshape(-1, 3)
        dist, near = cage_distance(points, tris.astype(float))
        dist = dist.reshape(shape)
        self.levels = [gaussian_filter(dist, s / step) for s in sigmas]
        self.masks = {name: gaussian_filter(member[near].reshape(shape).astype(np.float32), 1.5)
                      for name, member in groups.items()}

    def sample(self, grid, points, order=1):
        """Interpolate `grid` at world `points`; order 3 is smoother than the grid's own steps."""
        return map_coordinates(grid, ((points - self.low) / self.step).T, order=order, mode="nearest", prefilter=False)

    def distance(self, points, sigma):
        """The cage distance at `points`, rounded by the per-point radius `sigma`."""
        place = np.interp(sigma, self.sigmas, np.arange(len(self.sigmas)))
        out = np.zeros(len(points), np.float32)
        for i, grid in enumerate(self.levels):
            weight = np.clip(1 - np.abs(place - i), 0, 1)
            use = weight > 0
            if use.any():
                out[use] += (weight[use] * self.sample(grid, points[use], 3)).astype(np.float32)
        return out

    def mask(self, name, points):
        """The soft 0..1 membership of triangle group `name` at `points`."""
        return self.sample(self.masks[name], points)


def boundary_loops(tris):
    """Ordered corner loops around the holes of a triangle soup."""
    points, index = np.unique(tris.reshape(-1, 3), axis=0, return_inverse=True)
    faces = index.reshape(-1, 3)
    edges = {(a, b) for f in faces for a, b in zip(f, np.roll(f, -1))}
    after = defaultdict(list)
    for a, b in edges:
        if (b, a) not in edges:
            after[b].append(a)
    while after:
        start = next(iter(after))
        loop, at = [], start
        while at in after:
            loop.append(at)
            step = after[at].pop()
            if not after[at]:
                del after[at]
            at = step
            if at == start:
                break
        yield points[loop]


def capped(tris):
    """`tris` with every hole closed by a fan, so inside and outside are well defined."""
    fans = [np.array([loop.mean(0), a, b]) for loop in boundary_loops(tris) if len(loop) > 2
            for a, b in zip(loop, np.roll(loop, -1, axis=0))]
    return np.concatenate([tris, np.array(fans)]) if fans else tris


def save_fields(tris, groups, folder, step, sigmas=(3, 8, 14, 22), pad=100.0):
    """Sample a closed cage and store its fields in `folder` for `load_cage`."""
    cage = Cage(tris, groups, sigmas=sigmas, step=step, pad=pad)
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    np.save(folder / "levels.npy", np.stack(cage.levels))
    np.save(folder / "masks.npy", np.stack(list(cage.masks.values())))
    (folder / "cage.json").write_text(json.dumps(
        {"low": cage.low.tolist(), "step": step, "sigmas": cage.sigmas.tolist(), "masks": list(cage.masks)}))


@lru_cache(2)
def load_cage(folder):
    """The cage saved in `folder`, memory mapped so every worker shares one copy."""
    folder, cage = Path(folder), Cage.__new__(Cage)
    info = json.loads((folder / "cage.json").read_text())
    cage.low, cage.step, cage.sigmas = np.array(info["low"]), info["step"], np.array(info["sigmas"])
    cage.levels = list(np.load(folder / "levels.npy", mmap_mode="r"))
    cage.masks = dict(zip(info["masks"], np.load(folder / "masks.npy", mmap_mode="r")))
    return cage


def polyline_distance(points, line, radii):
    """Distance from each point to a chain of round cones."""
    out = np.full(len(points), 1e9, np.float32)
    for a, b, ra, rb in zip(line, line[1:], radii, radii[1:]):
        ab, ap = b - a, points - a
        t = np.clip(ap @ ab / max(ab @ ab, 1e-9), 0, 1)
        gap = np.sqrt(((ap - t[:, None] * ab) ** 2).sum(1)) - ra - t * (rb - ra)
        out = np.minimum(out, gap)
    return out


def spline(points, closed=False, steps=6):
    """A Catmull-Rom curve through `points` (any width of columns)."""
    pts = np.asarray(points, float)
    if len(pts) < 3 and not closed:
        return pts
    ends = (pts[-1:], pts[:2]) if closed else (2 * pts[:1] - pts[1:2], 2 * pts[-1:] - pts[-2:-1])
    ring = np.vstack([ends[0], pts, ends[1]])
    t = np.arange(steps)[:, None] / steps
    out = [.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t ** 2 + (3 * b - a - 3 * c + d) * t ** 3)
           for a, b, c, d in zip(ring, ring[1:], ring[2:], ring[3:])]
    return np.vstack([*out, ring[-2:-1]])


def frame(axis, up=(0, 0, 1)):
    """Rows (side, up', axis) of a rotation whose last row follows `axis`."""
    w = np.asarray(axis, float) / np.linalg.norm(axis)
    side = np.cross(up, w)
    side = side / np.linalg.norm(side)
    return np.array([side, np.cross(w, side), w])


def smoothstep(low, high, value):
    """0 below `low`, 1 above `high`, smooth between; reversed when low > high."""
    t = np.clip((value - low) / (high - low), 0, 1)
    return t * t * (3 - 2 * t)


class Clay:
    """Points with a distance and a material value that strokes edit in place; each stroke reaches `spread` beyond itself.

    One stroke's material passes into the next over `melt` on either side of where they meet.
    """

    def __init__(self, points, dist, material=None, spread=0.0):
        """Wrap world `points` and their current distance."""
        self.points, self.dist, self.spread, self.melt = points, dist, spread, 1.5
        self.low, self.high = (points.min(0), points.max(0)) if len(points) else (np.zeros(3), np.zeros(3))
        self.material = np.zeros(len(points), np.float32) if material is None else material

    def fold(self, center):
        """The same clay mirrored about x=`center`: a stroke at +x lands on both sides."""
        moved = self.points.copy()
        moved[:, 0] = np.abs(moved[:, 0] - center)
        return Clay(moved, self.dist, self.material, self.spread)

    def local(self, origin, rows):
        """The same clay in the frame `rows` around `origin`."""
        return Clay((self.points - np.asarray(origin, float)) @ np.asarray(rows).T, self.dist, self.material, self.spread)

    def near(self, low, high, margin):
        """Indices of the points inside a box grown by `margin` and the clay's `spread`."""
        margin = margin + self.spread
        if (self.low > high + margin).any() or (self.high < low - margin).any():
            return np.empty(0, int)
        return np.flatnonzero(((self.points > low - margin) & (self.points < high + margin)).all(1))

    def blend(self, idx, shape, k, carve=False, material=None):
        """Join (or carve) `shape` into the clay with blend radius `k`, tinting where the stroke wins."""
        old, side = self.dist[idx], -1 if carve else 1
        a = side * old
        h = np.maximum(k - np.abs(a - shape), 0) / k
        self.dist[idx] = side * (np.minimum(a, shape) - h * h * k * .25)
        if material is not None:
            self.material[idx] += (material - self.material[idx]) * smoothstep(self.melt, -self.melt, shape - a)

    def ball(self, center, radii, k=6.0, rows=None, **how):
        """Blend an ellipsoid, optionally turned by the rotation `rows`; `how` goes to `blend`."""
        center, radii = np.asarray(center, float), np.broadcast_to(np.asarray(radii, float), 3)
        reach = radii if rows is None else radii.max()
        idx = self.near(center - reach, center + reach, k + 4)
        if len(idx):
            q = self.points[idx] - center
            q = q if rows is None else q @ np.asarray(rows).T
            k0, k1 = np.linalg.norm(q / radii, axis=1), np.linalg.norm(q / radii ** 2, axis=1)
            self.blend(idx, k0 * (k0 - 1) / np.maximum(k1, 1e-6), k, **how)

    def tube(self, points, radii, k=4.0, closed=False, smooth=True, **how):
        """Blend a round stroke along `points`; `radii` is one radius or one per point."""
        line = np.column_stack([np.asarray(points, float), np.broadcast_to(np.asarray(radii, float), len(points))])
        if smooth:
            line = spline(line, closed)
        elif closed:
            line = np.vstack([line, line[:1]])
        path, reach = line[:, :3].copy(), np.maximum(line[:, 3], .3)
        idx = self.near((path - reach[:, None]).min(0), (path + reach[:, None]).max(0), k + 4)
        if len(idx):
            self.blend(idx, polyline_distance(self.points[idx].astype(float), path, reach), k, **how)

    def slab(self, center, half, rounding=2.0, k=3.0, **how):
        """Blend an axis-aligned rounded box."""
        center, half = np.asarray(center, float), np.asarray(half, float)
        idx = self.near(center - half, center + half, k + 4)
        if len(idx):
            q = np.abs(self.points[idx] - center) - (half - rounding)
            self.blend(idx, np.linalg.norm(np.maximum(q, 0), axis=1) + np.minimum(q.max(1), 0) - rounding, k, **how)

    def raise_by(self, height):
        """Push the surface outward by `height` per point."""
        self.dist -= height


def along(points, path):
    """(arc length, distance) of each point's nearest place on the polyline `path`; both ends extend straight."""
    place, dist, start = np.zeros(len(points)), np.full(len(points), 1e9), 0.0
    for i, (a, b) in enumerate(zip(path, path[1:])):
        ab, ap = b - a, points - a
        size = np.linalg.norm(ab)
        t = np.clip(ap @ ab / size ** 2, -9 if i == 0 else 0, 9 if i == len(path) - 2 else 1)
        gap = np.linalg.norm(ap - t[:, None] * ab, axis=1)
        closer = gap < dist
        dist[closer], place[closer] = gap[closer], (start + t * size)[closer]
        start += size
    return place, dist


def bands(place, spots):
    """Raised straps around a limb: the sum of soft ridges at `spots` (position, half width, height)."""
    return sum(high * np.exp(-((place - at) / wide) ** 4) for at, wide, high in spots)


def lames(place, start, length, count, height):
    """Overlapping plates: `count` steps of `length`, each thickest at its far edge and tucked under the next."""
    t = (place - start) / length
    step = np.mod(t, 1)
    lip = (.3 + .7 * step) * smoothstep(1, .84, step) + .25 * np.exp(-((step - .76) / .07) ** 2)
    return height * lip * ((t >= 0) & (t < count))
