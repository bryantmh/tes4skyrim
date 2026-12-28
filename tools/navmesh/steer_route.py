"""For a player with a follower only (else place the player): plan a walk through a cell without navmesh and print it as `steer` legs for a quest case.

    python tools/navmesh/steer_route.py --plugin Nehrim.esm --cell MQ16Tempel01 "-3180,-6592,-10812" "-5123,-4544,-10828"

The route is searched on the cell's collision (floors to stand on, walls and ceilings to keep clear of), so
it needs no path points. Every further point continues from the last. --near R accepts the first place
within R of a point (a thing on a pedestal). References that a script moves stand where the plugin puts them;
--open leaves the named ones (gates) out.
See: docs/commentary/headless_testing.md#planned-steer-legs
"""

import argparse
import heapq
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.cellview.bake import resolve_cell
from tools.navmesh.floor_points import surfaces

#: Search grid, the edge of one occupied-space voxel, and the area floor triangles are looked up by, in units.
GRID, VOXEL, AREA = 32.0, 16.0, 256.0
#: Highest step up or down between two grid points; body heights that must be free above the floor.
STEP, BODY = 44.0, (80.0, 116.0)
#: Voxel radius of the body, and the wider one that only costs extra.
TIGHT, WIDE = 2, 4


def solid_voxels(tris, low, high):
    """Keys of the voxels between corners `low` and `high` that the triangles (n x 3 x 3) pass through."""
    keys = set()
    spacing = VOXEL * 0.7
    near = (tris.max(axis=1) >= low).all(axis=1) & (tris.min(axis=1) <= high).all(axis=1)
    tris = tris[near]
    edges = np.maximum(np.linalg.norm(tris[:, 1] - tris[:, 0], axis=1), np.linalg.norm(tris[:, 2] - tris[:, 0], axis=1))
    steps = np.maximum(1, np.ceil(edges / spacing)).astype(int)
    for n in np.unique(steps):
        group = tris[steps == n]
        u, v = np.meshgrid(np.arange(n + 1) / n, np.arange(n + 1) / n)
        keep = u + v <= 1.0 + 1e-9
        u, v = u[keep], v[keep]
        for part in np.array_split(group, min(len(group), len(group) * len(u) // 1_000_000 + 1)):
            a, ab, ac = part[:, :1], part[:, 1:2] - part[:, :1], part[:, 2:] - part[:, :1]
            points = (a + ab * u[None, :, None] + ac * v[None, :, None]).reshape(-1, 3)
            points = points[((points >= low) & (points <= high)).all(axis=1)]
            cells = np.floor(points / VOXEL).astype(np.int64)
            keys.update(np.unique(voxel_key(cells[:, 0], cells[:, 1], cells[:, 2])).tolist())
    return keys


def voxel_key(i, j, k):
    """One integer per voxel."""
    return ((i + 0x80000) << 40) + ((j + 0x80000) << 20) + k + 0x80000


def disc(radius):
    """Voxel offsets within `radius` voxels."""
    span = range(-radius, radius + 1)
    return [(i, j) for i in span for j in span if i * i + j * j <= radius * radius]


class Space:
    """One cell's collision, asked where a player can stand and walk."""

    def __init__(self, walk, block, low, high):
        """`walk` and `block`: the cell's floor and wall triangles (n x 3 x 3); the search stays between two corners."""
        self.low, self.high = low, high
        walk = walk[(walk.max(axis=1) >= low).all(axis=1) & (walk.min(axis=1) <= high).all(axis=1)]
        self.walk, self.areas = walk, {}
        low = np.floor(walk[:, :, :2].min(axis=1) / AREA).astype(int)
        high = np.floor(walk[:, :, :2].max(axis=1) / AREA).astype(int)
        for n, ((i0, j0), (i1, j1)) in enumerate(zip(low.tolist(), high.tolist())):
            for i in range(i0, i1 + 1):
                for j in range(j0, j1 + 1):
                    self.areas.setdefault((i, j), []).append(n)
        self.solid = solid_voxels(np.concatenate([walk, block]), self.low, self.high)
        self.floors, self.free = {}, {}

    def heights(self, x, y):
        """Every floor height at (x, y), none outside the search box."""
        if not (self.low[0] <= x <= self.high[0] and self.low[1] <= y <= self.high[1]):
            return []
        key = (x, y)
        if key not in self.floors:
            near = self.areas.get((math.floor(x / AREA), math.floor(y / AREA)), [])
            self.floors[key] = surfaces(self.walk[near], x, y) if near else []
        return self.floors[key]

    def floor(self, x, y, z):
        """The floor height at (x, y) that a step from height z reaches, or None."""
        near = [h for h in self.heights(x, y) if abs(h - z) <= STEP]
        return max(near) if near else None

    def clear(self, x, y, z, radius):
        """True when nothing solid is within `radius` voxels at body height."""
        ci, cj = math.floor(x / VOXEL), math.floor(y / VOXEL)
        low, high = math.floor((z + BODY[0]) / VOXEL), math.floor((z + BODY[1]) / VOXEL)
        key = (ci, cj, low, radius)
        if key not in self.free:
            self.free[key] = not any(voxel_key(ci + i, cj + j, k) in self.solid
                                     for i, j in disc(radius) for k in range(low, high + 1))
        return self.free[key]

    def straight(self, a, b):
        """True when the straight walk from a to b keeps a floor and stays clear."""
        n = max(1, int(math.dist(a[:2], b[:2]) // VOXEL))
        z = a[2]
        for i in range(1, n + 1):
            x, y = a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n
            z = self.floor(round(x), round(y), z)
            if z is None or not self.clear(x, y, z, TIGHT):
                return False
        return abs(z - b[2]) <= STEP


def neighbors(space, node):
    """`(cost, next node)` for each of the eight grid steps a player can take from `node`."""
    x, y, z = node
    for dx in (-GRID, 0.0, GRID):
        for dy in (-GRID, 0.0, GRID):
            h = space.floor(x + dx, y + dy, z) if dx or dy else None
            if h is None or not space.clear(x + dx, y + dy, h, TIGHT):
                continue
            cost = math.hypot(dx, dy) + abs(h - z)
            yield cost * (1.0 if space.clear(x + dx, y + dy, h, WIDE) else 3.0), (x + dx, y + dy, h)


def search(space, start, goal, near):
    """`(path, reached)`: grid points from start to within `near` of goal, or to the closest point found."""
    grid = tuple(round(v / GRID) * GRID for v in start[:2])
    floors = [h for h in space.heights(*grid) if abs(h - start[2]) < 120]
    if not floors:
        raise SystemExit('no floor at the start %s' % (start,))
    first = (*grid, min(floors, key=lambda h: abs(h - start[2])))
    cost, back, queue, done = {first: 0.0}, {}, [(math.dist(first, goal), first)], set()
    best = first
    while queue:
        _, node = heapq.heappop(queue)
        if node in done:
            continue
        done.add(node)
        if math.dist(node, goal) < math.dist(best, goal):
            best = node
        if math.dist(node[:2], goal[:2]) <= near and abs(node[2] - goal[2]) < 150:
            best = node
            break
        for step, after in neighbors(space, node):
            total = cost[node] + step
            if total < cost.get(after, math.inf):
                cost[after], back[after] = total, node
                heapq.heappush(queue, (total + math.dist(after, goal), after))
    path = [best]
    while path[-1] in back:
        path.append(back[path[-1]])
    return path[::-1], math.dist(best[:2], goal[:2]) <= near


def legs(space, path):
    """The fewest path points whose straight walks between them all stay clear."""
    out, at = [], 0
    while at < len(path) - 1:
        ahead = next((i for i in range(min(len(path) - 1, at + 60), at, -1) if space.straight(path[at], path[i])), at + 1)
        out.append(path[ahead])
        at = ahead
    return out


def main():
    """Print the legs between the given points; exit 1 at the first that cannot be reached."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--plugin', required=True)
    ap.add_argument('--cell', required=True)
    ap.add_argument('--near', type=float, default=48.0)
    ap.add_argument('--margin', type=float, default=1500.0, help='how far past the points the search may go')
    ap.add_argument('--open', nargs='*', default=[], help='FormIDs of gates that stand open by then')
    ap.add_argument('points', nargs='+', help='"x,y,z"')
    a = ap.parse_args([' ' + v if v[:1] == '-' and v[1:2].isdigit() else v for v in sys.argv[1:]])
    src, why = resolve_cell(a.plugin, a.cell)
    if src is None:
        raise SystemExit(why)
    gone = {f.upper() for f in a.open}
    src.refrs = [ref for ref in src.refrs if str(ref.get('FormID')).upper() not in gone]
    walk, block = src.collision()[:2]
    points = [tuple(float(v) for v in p.split(',')) for p in a.points]
    margin = np.array([a.margin, a.margin, 1000.0])
    space = Space(np.asarray(walk), np.asarray(block), np.min(points, axis=0) - margin, np.max(points, axis=0) + margin)
    here = points[0]
    for goal in points[1:]:
        path, reached = search(space, here, goal, a.near)
        for leg in legs(space, path):
            print('steer %d %d %d' % leg)
        if not reached:
            print('NO WAY to %s: the closest is %s' % (goal, path[-1]))
            sys.exit(1)
        print('# reached %s' % (goal,), flush=True)
        here = path[-1]


if __name__ == '__main__':
    main()
