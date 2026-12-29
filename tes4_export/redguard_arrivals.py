"""Where a player who comes through a door is put: at the destination's marker, or on the floor below it where the
ceiling is too low to be dropped from there.

See: docs/commentary/tes4_export_redguard.md#arrival-height
"""

from functools import cache

import numpy as np

from .redguard_footing import ground_at
from .redguard_scene import to_skyrim_point
from .redguard_world import Site, site_point

#: An arrival is lifted this far over its marker, or over the floor.
ARRIVAL_LIFT = 8
#: The room a standing player needs: Skyrim's tallest race, a High Elf, is 1.08 times 128.
STANDING_ROOM = 140.0


def arrival_point(library, scene: str, marker: int, site: Site) -> tuple:
    """Where a player arriving at `marker` of `scene` stands, in Skyrim."""
    x, y, z = to_skyrim_point(library.scene(scene).markers[marker])
    faces = _crossed(library, scene, x, y)
    ceiling = min((h for h in faces if h > z), default=np.inf)
    if ceiling - z - ARRIVAL_LIFT < STANDING_ROOM:
        floors = [h for h in faces if h <= z]
        if site.land is not None:
            floors.append(float(ground_at(site.land, np.array(x), np.array(y))))
        z = max((h for h in floors if h <= z), default=z)
    return site_point((x, y, z + ARRIVAL_LIFT), site)


@cache
def _posed_bounds(library, scene: str) -> list:
    """(item, model, its low and high (x, y)) of every static `scene` places, in Skyrim's axes."""
    out = []
    for item in library.scene(scene).statics:
        model = library.model(scene, item.model.split('.')[0].strip().upper())
        if model is not None and model.vertices:
            points = _posed(item, model)
            out.append((item, model, points[:, :2].min(0), points[:, :2].max(0)))
    return out


def _posed(item, model) -> np.ndarray:
    """The points of `model` where `item` places it, in Skyrim's axes."""
    turned = np.array(model.vertices, float) @ np.array(item.rotation, float)
    return turned[:, [0, 2, 1]] * (1, 1, -1) + to_skyrim_point(item.position)


def _crossed(library, scene: str, x: float, y: float) -> list:
    """The heights at which a plumb line at (x, y) meets the faces of the scene's statics."""
    out = []
    for item, model, low, high in _posed_bounds(library, scene):
        if low[0] <= x <= high[0] and low[1] <= y <= high[1]:
            fans = [(f.vertices[0], b, c) for f in model.faces for b, c in zip(f.vertices[1:], f.vertices[2:])]
            out += _heights(_posed(item, model)[np.array(fans)], x, y)
    return out


def _heights(triangles: np.ndarray, x: float, y: float) -> list:
    """The heights of `triangles` (n x 3 x 3) at (x, y), of those that lie over or under it."""
    a, ab, ac = triangles[:, 0], triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0]
    area = ab[:, 0] * ac[:, 1] - ab[:, 1] * ac[:, 0]
    level = np.abs(area) > 1e-6
    a, ab, ac, area = a[level], ab[level], ac[level], area[level]
    dx, dy = x - a[:, 0], y - a[:, 1]
    v, w = (dx * ac[:, 1] - dy * ac[:, 0]) / area, (ab[:, 0] * dy - ab[:, 1] * dx) / area
    inside = (v >= 0) & (w >= 0) & (v + w <= 1)
    return (a[:, 2] + v * ab[:, 2] + w * ac[:, 2])[inside].tolist()
