"""The walk-in chamber inside Hunding's chest: the source room's own cage, its plate seams ribbed and riveted.

The clay is everything outside the room, so the meshed surface faces inward. The floor stays at the source height.
"""
from functools import lru_cache
import json
from pathlib import Path

import numpy as np

from arms import emblem_axe, emblem_strokes
from cage_sculpt import Clay, polyline_distance, smoothstep, spline, triangle_gap
from source_cage import between, load_cage, regions, save_fields, source_triangles

GILT, FLOOR, DOOR_LINE = 1.0, -268.0, 54.0
BOUNDS = ((-250, -190, -290), (90, 100, 80))
MOUTH = [(-54, 84, -268), (-54, 84, -86), (54, 84, -86), (54, 84, -268)]
SILL = [(-58, 54, -268), (-54, 84, -268), (54, 84, -268), (36, 54, -268)]
MIDDLE = np.array([(-80.0, -30.0, -150.0)])


def lid(tris, corners):
    """A quad over an opening, as two triangles facing the way that closes `tris` around MIDDLE."""
    a, b, c, d = np.array(corners, float)
    quad = np.array([(a, b, c), (a, c, d)])

    def turned(part):
        return sum(triangle_gap(MIDDLE, *tri)[1][0] for tri in part)
    return quad if turned(quad) * turned(tris) > 0 else quad[:, ::-1]


def fit(points, uv, axes):
    """Least-squares (2,3) matrix taking (1, a, b) of the two world `axes` to uv."""
    spots = points.reshape(-1, 3)[:, axes]
    return np.linalg.lstsq(np.column_stack([np.ones(len(spots)), spots]), uv.reshape(-1, 2), rcond=None)[0].T


def seams(tris, sharpest=.975):
    """Edges where two source plates meet at an angle, without the floor's and the doorway's own."""
    normals = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    normals /= np.linalg.norm(normals, axis=1)[:, None]
    met = {}
    for tri, normal in zip(tris, normals):
        for a, b in zip(tri, np.roll(tri, -1, axis=0)):
            met.setdefault(tuple(sorted((tuple(a), tuple(b)))), []).append(normal)
    for (a, b), sides in met.items():
        on_floor, at_door = a[2] == b[2] == FLOOR, min(a[1], b[1]) >= DOOR_LINE
        if len(sides) == 2 and sides[0] @ sides[1] < sharpest and not on_floor and not at_door:
            yield a, b


def save_room(raw, folder):
    """Sample the room's cage and record its seams and texture projections in `folder`."""
    tris, uv, textures = source_triangles(raw)
    inside = regions(tris, textures)["room"]
    inside &= np.linalg.norm(np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]), axis=1) > 0
    tris, uv, textures = tris[inside], uv[inside], textures[inside]
    panel, floor = textures == 1, between(tris, (-1e4, -1e4, FLOOR), (1e4, 1e4, FLOOR))
    closed = np.concatenate([tris, lid(tris, MOUTH), lid(tris, SILL)])
    save_fields(closed, {"panel": np.append(panel, np.zeros(4, bool))}, folder, step=3.0, sigmas=(2, 5))
    edge = {tuple(sorted((tuple(a), tuple(b)))) for t in tris[panel] for a, b in zip(t, np.roll(t, -1, axis=0))}
    rest = {tuple(sorted((tuple(a), tuple(b)))) for t in tris[~panel] for a, b in zip(t, np.roll(t, -1, axis=0))}
    (Path(folder) / "room.json").write_text(json.dumps({
        "seams": [line for line in seams(tris) if tuple(sorted(line)) not in edge], "border": sorted(edge & rest),
        "emblem": fit(tris[panel], uv[panel], [0, 2]).tolist(), "floor": fit(tris[floor], uv[floor], [0, 1]).tolist()}))


@lru_cache(1)
def load_plan(folder):
    """The seams and projections saved by `save_room`."""
    return json.loads((Path(folder) / "room.json").read_text())


def rivet_seams(clay, lines):
    """A strap over every plate seam with rivets along it and a boss where straps meet."""
    for a, b in lines:
        a, b = np.array(a), np.array(b)
        size = np.linalg.norm(b - a)
        clay.tube([a, b], 3.4, k=3, smooth=False)
        count = int(size // 28)
        for i in range(count):
            clay.ball(a + (b - a) * (i + .5) / count, 4.6, k=1.2, material=.45)
    for spot in {tuple(p) for line in lines for p in line}:
        clay.ball(spot, 7.5, k=3, material=.6)


def raise_panel(clay, cage, plan):
    """The golden front panel carrying the shield's emblem in low relief."""
    cover = cage.mask("panel", clay.points)
    near = np.flatnonzero(cover > .02)
    if not len(near):
        return
    x, z = clay.points[near][:, [0, 2]].T
    pixels = 1100 * (np.array(plan["emblem"]) @ np.stack([np.ones(len(x)), x, z])).T
    flat = np.column_stack([pixels, np.zeros(len(x))])
    height = np.zeros(len(x))
    strokes = [(line, radii) for line, radii, _ in emblem_strokes()]
    strokes += [(line, radii) for line, radii in emblem_axe()]
    strokes += [([(1096 - px, py) for px, py in line], radii) for line, radii in emblem_axe()]
    for line, radii in strokes:
        path = spline(np.column_stack([line, np.broadcast_to(radii, len(line))]))
        gap = polyline_distance(flat, path[:, :3] * (1, 1, 0), path[:, 2] * 1.25)
        height = np.maximum(height, smoothstep(13, -9, gap))
    clay.dist[near] -= cover[near] * 4.2 * height
    clay.material[near] = np.maximum(clay.material[near], cover[near] * (.45 + .55 * height))


def lay_floor(clay, plan):
    """Square floor plates at the source's tiling; only their joints are cut, so the walking height is unchanged."""
    ground = clay.points[:, 2] - FLOOR
    near = np.flatnonzero(np.abs(ground) < 9)
    x, y = clay.points[near, :2].T
    uv = np.array(plan["floor"]) @ np.stack([np.ones(len(x)), x, y])
    joint = np.abs(uv - np.round(uv)) * 48
    clay.dist[:] = np.minimum(clay.dist, ground)
    under = smoothstep(2.5, .5, ground[near] - clay.dist[near])
    clay.dist[near] += 2.6 * under * np.exp(-(joint.min(0) / 1.7) ** 2)
    corner = np.hypot(*(np.abs(uv - np.round(uv)) * 48 - 7))
    clay.material[near] = np.maximum(clay.material[near], .5 * under * smoothstep(3.4, 2.4, corner))


class Room:
    """Points in, chamber clay out; `folder` holds what `save_room` wrote."""

    reach = 14.0

    def __init__(self, folder):
        """Work from the room saved in `folder`."""
        self.folder = str(folder)

    def guide(self, points):
        """Distance to the source room."""
        return load_cage(self.folder).distance(points, np.full(len(points), 2.0))

    def __call__(self, points):
        """Sculpt the chamber walls at `points`."""
        cage, plan = load_cage(self.folder), load_plan(self.folder)
        clay = Clay(points, -self.guide(points))
        rivet_seams(clay, plan["seams"])
        for a, b in plan["border"]:
            clay.tube([a, b], 5, k=2, material=GILT, smooth=False)
        raise_panel(clay, cage, plan)
        lay_floor(clay, plan)
        return clay
