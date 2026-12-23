"""Land that Redguard's floors, pools and pavings lie on, where grass would come up through them.

Skyrim plants grass by the ground's texture alone, whatever stands on it.
See: docs/commentary/tes4_export_redguard.md#grass-cover
"""

import numpy as np

from .redguard_formats import WLD_CELL, WLD_SIZE
from .redguard_scene import HALF

#: Units between the points a model's faces are looked at.
STEP = 32
#: Land vertices stand this far apart.
VERTEX = WLD_CELL // 2
#: A face this far or less over the land has the plants' heads through it.
PLANT_HEIGHT = 80.0


def _land_at(heights: np.ndarray, x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Land height at Skyrim points, bilinear between vertices."""
    fx, fy = (np.clip((v + HALF) / VERTEX, 0, 2 * WLD_SIZE - 1e-6) for v in (x, y))
    ix, iy = fx.astype(int), fy.astype(int)
    fx, fy = fx - ix, fy - iy
    return ((heights[iy, ix] * (1 - fx) + heights[iy, ix + 1] * fx) * (1 - fy)
            + (heights[iy + 1, ix] * (1 - fx) + heights[iy + 1, ix + 1] * fx) * fy)


def _under(tri: np.ndarray) -> tuple:
    """(x, y, z) of the STEP grid's points a triangle spans seen from above; empty for an upright one."""
    a, b, c = tri
    area = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    lo, hi = np.ceil(tri[:, :2].min(0) / STEP), np.floor(tri[:, :2].max(0) / STEP)
    if abs(area) < 1 or (hi < lo).any():
        return (np.empty(0),) * 3
    x, y = (v.ravel() * STEP for v in np.meshgrid(*(np.arange(p, q + 1) for p, q in zip(lo, hi))))
    v = ((x - a[0]) * (c[1] - a[1]) - (y - a[1]) * (c[0] - a[0])) / area
    w = ((b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0])) / area
    inside = (v >= 0) & (w >= 0) & (v + w <= 1)
    return x[inside], y[inside], (a[2] + v * (b[2] - a[2]) + w * (c[2] - a[2]))[inside]


def covered_vertices(models, heights: np.ndarray) -> np.ndarray:
    """Which land vertices (as `heights`) bound a square with a low face of `models`, (faces, Skyrim points) pairs."""
    cover = np.zeros(heights.shape, bool)
    for faces, points in models:
        points = np.array(points, float)
        for face in faces:
            for k in range(1, len(face.vertices) - 1):
                x, y, z = _under(points[[face.vertices[0], face.vertices[k], face.vertices[k + 1]]])
                over = z - _land_at(heights, x, y)
                low = (over >= 0) & (over <= PLANT_HEIGHT)
                ix, iy = (((v[low] + HALF) // VERTEX).astype(int) for v in (x, y))
                held = (ix >= 0) & (iy >= 0) & (ix < 2 * WLD_SIZE) & (iy < 2 * WLD_SIZE)
                for dx, dy in ((0, 0), (1, 0), (0, 1), (1, 1)):
                    cover[iy[held] + dy, ix[held] + dx] = True
    return cover


def split_covered(grounds: list, cover: np.ndarray, grassy, most: int) -> list:
    """(tile, bare, shares) layers of a quadrant's (tile, shares) `grounds`: covered vertices of a `grassy` one go to
    its bare twin, while the quadrant holds no more than `most`."""
    out, room = [], most - len(grounds)
    for tile, shares in grounds:
        bare, grown = np.where(cover, shares, 0), np.where(cover, 0, shares)
        if tile not in grassy or not bare.any():
            out.append((tile, False, shares))
        elif not grown.any():
            out.append((tile, True, shares))
        elif room > 0:
            out += [(tile, False, grown), (tile, True, bare)]
            room -= 1
        else:
            out.append((tile, False, shares))
    return out
