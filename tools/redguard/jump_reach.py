#!/usr/bin/env python3
"""Where a player can get in a converted Redguard place on foot: walking, jumping, on ropes, with a leaping potion.

    python tools/redguard/jump_reach.py CATACOMB --from -5964 2298 -460 [--match "RUNE|LEVER"] [--still]

Floods the cell's collision from the start point four times, each with one more means: walk and drop, Skyrim's jump,
ropes (with a swing), the Potion of Leaping. Each scripted object is listed with the first that brings the player
beside it, `NONE` when none does. Geometry only, a list of suspects and no verdict: lava counts as floor, and
objects a script moves are left out (doors open, lifts gone) unless `--still` keeps them where they are placed.

See: docs/commentary/tes4_export_redguard.md#movement
"""
import argparse
import math
import os
import re
import sys

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from asset_convert.collision import collision_extract as ce
from tes5_import.navmesh import world
from tools.cellview.bake import resolve_cell
from tools.redguard.scene_scripts import SCRIPT, properties, records, scripted

PLUGIN = 'Redguard.esm'
#: Floor sample spacing, and the size of a voxel of solid matter.
GRID = 32.0
#: A step walked up; heights over the feet that must be clear to stand and to fly.
STEP, BODY = 40.0, (56.0, 88.0, 112.0)
#: Skyrim's gravity and running speed, its jump's height, and the potion's (5 times).
GRAVITY, RUN, JUMP, LEAP = 686.0, 340.0, 76.0, 380.0
#: How far a swing throws the player from a rope's line, and the hands' height and reach.
SWING, HANDS, REACH = 560.0, 120.0, 100.0
MOVES = re.compile(r'S_(MoveToLocation|MoveByAxis|RotateByAxis|RotateToAxis|HideMe|MoveToMarker)\(')
MEANS = ('walk', 'jump', 'rope', 'potion')


def moving(export: str, refs: list) -> set:
    """The FormIDs of the references whose own script moves, turns or hides them."""
    code = {}
    for ref in refs:
        name = ref[SCRIPT]
        if name not in code:
            with open(os.path.join(export, 'papyrus', name + '.psc'), encoding='utf-8', errors='replace') as f:
                code[name] = bool(MOVES.search(f.read()))
    return {ref['FormID'] for ref in refs if code[ref[SCRIPT]]}


def geometry(cell: str, left_out: set) -> tuple:
    """(walkable, every) collision triangles of `cell` without the references in `left_out`."""
    src, why = resolve_cell(PLUGIN, cell)
    if src is None:
        raise SystemExit(why)
    refs = [r for r in src.refrs if r.get('FormID') not in left_out]
    walk, block = world.gather_cell_geometry(refs, src.index.base_model, ce.get_collision, land_rec=src.land,
                                             origin_x=src.origin_x, origin_y=src.origin_y,
                                             skip_bases=set(src.index.door_fids))
    return walk, np.concatenate([walk, block])


def samples(tri: np.ndarray, spacing: float) -> np.ndarray:
    """Points over one triangle no more than `spacing` apart."""
    n = max(1, int(math.ceil(max(np.linalg.norm(tri[i] - tri[i - 1]) for i in range(3)) / spacing)))
    i, j = np.meshgrid(np.arange(n + 1), np.arange(n + 1))
    keep = i + j <= n
    a, b = (i[keep] / n)[:, None], (j[keep] / n)[:, None]
    return tri[0] + a * (tri[1] - tri[0]) + b * (tri[2] - tri[0])


class Solid:
    """The cell's matter as voxels."""

    def __init__(self, tris: np.ndarray):
        """Mark every voxel a triangle passes through."""
        points = np.concatenate([samples(t, GRID / 2) for t in tris])
        self.low = points.min(axis=0) - 4 * GRID
        index = ((points - self.low) / GRID).astype(int)
        self.full = np.zeros(index.max(axis=0) + 40, bool)
        self.full[tuple(index.T)] = True

    def at(self, points: np.ndarray) -> np.ndarray:
        """Whether each point is inside matter."""
        index = np.clip(((points - self.low) / GRID).astype(int), 0, np.array(self.full.shape) - 1)
        return self.full[tuple(index.T)]


def grid_points(t: np.ndarray) -> np.ndarray:
    """The grid's (x, y, z) on one triangle."""
    low, high = np.ceil(t[:, :2].min(axis=0) / GRID), np.floor(t[:, :2].max(axis=0) / GRID)
    e1, e2 = t[1] - t[0], t[2] - t[0]
    det = e1[0] * e2[1] - e1[1] * e2[0]
    if (high < low).any() or abs(det) < 1e-6:
        return np.zeros((0, 3))
    gx, gy = np.meshgrid(np.arange(low[0], high[0] + 1), np.arange(low[1], high[1] + 1))
    p = np.stack([gx.ravel(), gy.ravel()], axis=1) * GRID
    d = p - t[0, :2]
    a, b = (d[:, 0] * e2[1] - d[:, 1] * e2[0]) / det, (e1[0] * d[:, 1] - e1[1] * d[:, 0]) / det
    inside = (a >= -1e-6) & (b >= -1e-6) & (a + b <= 1 + 1e-6)
    return np.column_stack([p[inside], t[0, 2] + a[inside] * e1[2] + b[inside] * e2[2]])


def floor_nodes(walk: np.ndarray, solid: Solid) -> np.ndarray:
    """Every grid point of floor with room to stand: (x, y, z) rows sorted by column, then height.

    A ceiling's back faces down by its winding and is no floor.
    """
    up = np.cross(walk[:, 1] - walk[:, 0], walk[:, 2] - walk[:, 0])[:, 2] > 0
    nodes = np.concatenate([grid_points(t) for t in walk[up]])
    nodes = nodes[np.lexsort((nodes[:, 2], nodes[:, 1], nodes[:, 0]))]
    same = (np.diff(nodes[:, 0]) == 0) & (np.diff(nodes[:, 1]) == 0) & (np.diff(nodes[:, 2]) < 24)
    nodes = nodes[~np.append(same, False)]
    room = np.ones(len(nodes), bool)
    for up in BODY:
        room &= ~solid.at(nodes + (0, 0, up))
    return nodes[room]


def step_from(nodes: np.ndarray, i: int, there: list) -> tuple:
    """(floor points of the next column walked onto from point `i`, the one dropped onto or None)."""
    rise = [(nodes[j, 2] - nodes[i, 2], j) for j in there]
    level = [j for r, j in rise if abs(r) <= STEP]
    below = [(r, j) for r, j in rise if r < -STEP]
    return level, max(below)[1] if below and not level else None


def steps(nodes: np.ndarray) -> tuple:
    """Walked links (both ways) and drops (one way) between neighboring columns, as (from, to) index arrays."""
    columns = {}
    for i, (x, y, _z) in enumerate(nodes):
        columns.setdefault((x, y), []).append(i)
    walked, dropped = [], []
    around = ((GRID, 0), (0, GRID), (-GRID, 0), (0, -GRID))
    for i, (x, y, _z) in enumerate(nodes):
        for dx, dy in around:
            level, below = step_from(nodes, i, columns.get((x + dx, y + dy), []))
            walked += [(i, j) for j in level]
            if below is not None:
                dropped.append((i, below))
    return np.array(walked), np.array(dropped)


def clear_arc(solid: Solid, a: np.ndarray, b: np.ndarray, height: float) -> bool:
    """Whether a jump `height` high carries a body from floor `a` to floor `b` past everything between."""
    up = math.sqrt(2 * GRAVITY * height)
    rest = up * up - 2 * GRAVITY * (b[2] - a[2])
    if rest < 0:
        return False
    lands = (up + math.sqrt(rest)) / GRAVITY
    if math.dist(a[:2], b[:2]) > RUN * lands:
        return False
    t = np.linspace(0.08, 0.94, 20)[:, None] * lands
    path = np.hstack([a[:2] + (b[:2] - a[:2]) * t / lands, a[2] + up * t - GRAVITY / 2 * t * t])
    return not any(solid.at(path + (0, 0, h)).any() for h in (24.0,) + BODY[:2])


def clear_line(solid: Solid, a: np.ndarray, b: np.ndarray) -> bool:
    """Whether nothing stands between two points (their first and last tenth left out)."""
    t = np.linspace(0.1, 0.9, max(4, int(math.dist(a, b) / GRID)))[:, None]
    return not solid.at(a + (b - a) * t).any()


class Reach:
    """The cell's floor as regions, and which of them each means joins."""

    def __init__(self, nodes: np.ndarray, solid: Solid, ropes: list):
        """Join the floor points a walk joins; keep each region's rim, thinned, to jump from and to."""
        self.nodes, self.solid, self.ropes = nodes, solid, ropes
        walked, self.dropped = steps(nodes)
        links = coo_matrix((np.ones(len(walked)), walked.T), shape=(len(nodes),) * 2)
        _count, self.region = connected_components(links, directed=False)
        size = np.bincount(self.region)
        degree = np.bincount(walked[:, 0], minlength=len(nodes))
        edge = np.flatnonzero((degree < 4) & (size[self.region] >= 6))
        cell = np.floor(nodes[edge, :2] / (2 * GRID)).astype(int)
        _kept, first = np.unique(np.column_stack([self.region[edge], cell]), axis=0, return_index=True)
        self.edges = edge[first]
        self.below = {}
        for a, b in zip(self.region[self.dropped[:, 0]], self.region[self.dropped[:, 1]]):
            self.below.setdefault(a, set()).add(b)

    def grow(self, regions: set, means: int) -> set:
        """Every region reachable from `regions` with the first `means` + 1 means."""
        todo, seen = list(regions), set(regions)
        while todo:
            here = todo.pop()
            more = set(self.below.get(here, ()))
            if means >= 1:
                more |= self.jumps(here, seen | more, LEAP if means >= 3 else JUMP)
            if means >= 2:
                more |= self.swings(here, seen | more)
            todo += more - seen
            seen |= more
        return seen

    def jumps(self, here: int, seen: set, height: float) -> set:
        """The regions a jump from an edge of `here` lands on, not yet in `seen`."""
        out = set()
        rim = self.edges[~np.isin(self.region[self.edges], list(seen))]
        for i in self.edges[self.region[self.edges] == here]:
            a = self.nodes[i]
            far = np.hypot(*(self.nodes[rim, :2] - a[:2]).T)
            rise = self.nodes[rim, 2] - a[2]
            near = np.flatnonzero((far < 1100) & (rise < height) & (rise > -900))
            for j in rim[near[np.argsort(far[near])]]:
                if self.region[j] not in out and clear_arc(self.solid, a, self.nodes[j], height):
                    out.add(self.region[j])
        return out

    def held(self, here: int) -> set:
        """The ropes caught by a running jump from `here`, and those swung to from them."""
        starts = self.nodes[self.edges[self.region[self.edges] == here]]
        hands = starts[:, 2] + HANDS
        todo = [k for k, (x, y, top, length) in enumerate(self.ropes)
                if ((np.hypot(starts[:, 0] - x, starts[:, 1] - y) < 320 + REACH)
                    & (hands + JUMP > top - length) & (hands < top)).any()]
        held = set(todo)
        while todo:
            x, y, top, _length = self.ropes[todo.pop()]
            more = {k for k, (x2, y2, top2, length2) in enumerate(self.ropes)
                    if math.hypot(x2 - x, y2 - y) < SWING + REACH and top2 - length2 < top} - held
            held |= more
            todo += more
        return held

    def swings(self, here: int, seen: set) -> set:
        """The regions reached by leaping off the ropes caught from `here`."""
        out = set()
        rim = self.edges[~np.isin(self.region[self.edges], list(seen))]
        for k in self.held(here):
            x, y, top, _length = self.ropes[k]
            far = np.hypot(self.nodes[rim, 0] - x, self.nodes[rim, 1] - y)
            for j in rim[(far < SWING) & (self.nodes[rim, 2] < top)]:
                at = self.nodes[j] + (0, 0, BODY[1])
                if self.region[j] not in out and clear_line(self.solid, np.array((x, y, at[2])), at):
                    out.add(self.region[j])
        return out

    def beside(self, point: tuple) -> set:
        """The regions of the floor within an arm's length of `point`."""
        d = np.abs(self.nodes - point)
        near = (np.hypot(d[:, 0], d[:, 1]) < 150) & (d[:, 2] < 200)
        return set(self.region[near])


def ropes_of(export: str, cell_id: str) -> list:
    """(x, y, top, length) of each rope of the cell that can be caught."""
    bases = {r['FormID']: float(properties(r).get('RopeLength') or 0)
             for r in records(os.path.join(export, 'ACTI.txt')) if r.get(SCRIPT) == 'TMRgRope'}
    return [(float(r['PosX']), float(r['PosY']), float(r['PosZ']), bases[r['NAME']])
            for r in records(os.path.join(export, 'REFR.txt'))
            if r.get('NAME') in bases and r.get('ParentCELL') == cell_id]


def main() -> None:
    """Parse arguments, flood and print."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('scene', help='CATACOMB, DRINT, CAVERNS...')
    ap.add_argument('--from', dest='start', nargs=3, type=float, required=True, metavar=('X', 'Y', 'Z'))
    ap.add_argument('--export', default='export/' + PLUGIN)
    ap.add_argument('--match', default='', help='regex over the script name')
    ap.add_argument('--still', action='store_true', help='keep objects a script moves where they are placed')
    args = ap.parse_args()
    refs = scripted(args.export, args.scene)
    walk, every = geometry('RG' + args.scene, set() if args.still else moving(args.export, refs))
    solid = Solid(every)
    reach = Reach(floor_nodes(walk, solid), solid, ropes_of(args.export, refs[0]['ParentCELL']))
    start = reach.beside(tuple(args.start))
    print(f'{len(walk)} floor triangles, {len(reach.nodes)} floor points, {len(reach.ropes)} ropes, start {len(start)}')
    seen = [reach.grow(start, means) for means in range(len(MEANS))]
    for ref in sorted(refs, key=lambda r: r[SCRIPT]):
        if not re.search(args.match, ref[SCRIPT], re.IGNORECASE):
            continue
        at = tuple(float(ref[k]) for k in ('PosX', 'PosY', 'PosZ'))
        beside = reach.beside(at)
        means = next((MEANS[k] for k, got in enumerate(seen) if beside & got), 'NONE' if beside else 'no floor')
        print(f"{means:9} 00{ref['FormID'][2:]} {ref[SCRIPT][4:]:24} ({at[0]:.0f} {at[1]:.0f} {at[2]:.0f})")


if __name__ == '__main__':
    main()
