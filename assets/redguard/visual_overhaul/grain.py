"""Uneven natural surfaces for sculpts: soft and cellular noise in space, creases along drawn lines, and hung cloth.

See: docs/commentary/assets_redguard_visual_overhaul.md#painted-sculpts
"""
from functools import lru_cache

import numpy as np
from scipy.ndimage import map_coordinates
from scipy.spatial import cKDTree

from cage_sculpt import polyline_distance, smoothstep, spline

#: Cells along each side of the repeating noise block.
CELLS = 64
#: The cell a point is in and its neighbors.
AROUND = np.stack(np.meshgrid(*[(-1, 0, 1)] * 3, indexing="ij"), -1).reshape(-1, 3)


@lru_cache(8)
def lattice(seed):
    """A block of random values, and one of random places inside its cells."""
    rng = np.random.default_rng(seed)
    return rng.uniform(-1, 1, (CELLS,) * 3).astype(np.float32), rng.uniform(.1, .9, (*(CELLS,) * 3, 3)).astype(np.float32)


def soft(points, wide, seed=0, octaves=4, rough=.5):
    """Smooth noise of about -1 to 1 whose largest lumps are `wide` across; `wide` may differ by axis."""
    values, total, size, sum_of = lattice(seed)[0], 0.0, np.asarray(wide, float), 0.0
    for octave in range(octaves):
        place = points / size + 17.3 * octave + 500
        cell = np.floor(place)
        t = place - cell
        part = map_coordinates(values, (cell % CELLS + t * t * (3 - 2 * t)).T, order=1, mode="grid-wrap")
        total, sum_of, size = total + part * rough ** octave, sum_of + rough ** octave, size / 2.03
    return total / sum_of * 1.7


def distinct(cell):
    """The rows of `cell`, each once."""
    keys = np.unique((cell[:, 0] << 40) | (cell[:, 1] << 20) | cell[:, 2])
    return np.column_stack([keys >> 40, (keys >> 20) & 0xFFFFF, keys & 0xFFFFF])


def cells(points, wide, seed=0):
    """(distance to the nearest cell's middle, how much farther the next one is), in cells `wide` across."""
    at = points / np.asarray(wide, float) + 500
    home = distinct(np.floor(at).astype(np.int64))
    cell = distinct((home[:, None] + AROUND).reshape(-1, 3))
    gaps, _ = cKDTree(cell + lattice(seed)[1][tuple((cell % CELLS).T)]).query(at, k=2)
    return gaps[:, 0], gaps[:, 1] - gaps[:, 0]


def hide(points, wide, seed=0):
    """The height, about -1 to .3, of leathery skin: flat plates `wide` across between fine cracks."""
    warped = points + .35 * np.asarray(wide, float) * np.column_stack([soft(points, 2.2 * np.max(wide), seed + k, 2) for k in range(3)])
    return -np.exp(-(cells(warped, wide, seed)[1] / .16) ** 1.2) + .3


def crease(points, line, deep, wide, taper=.25):
    """The height of a skin fold along `line`: a sharp valley with full lips, dying out over `taper` of each end."""
    path = spline(np.asarray(line, float), steps=5)
    low, high = path.min(0) - 7 * wide, path.max(0) + 7 * wide
    near = np.flatnonzero(((points > low) & (points < high)).all(1))
    out = np.zeros(len(points))
    if len(near):
        spots = points[near].astype(float)
        gap = np.maximum(polyline_distance(spots, path, np.zeros(len(path))), 0)
        way = path[-1] - path[0]
        t = np.clip((spots - path[0]) @ way / (way @ way), 0, 1)
        fade = smoothstep(0, taper, t) * smoothstep(1, 1 - taper, t)
        out[near] = deep * fade * (-np.exp(-(gap / wide) ** 1.15) + .55 * np.exp(-((gap - 2.3 * wide) / (1.5 * wide)) ** 2))
    return out


def srgb(*color):
    """An 8-bit screen color as linear light."""
    value = np.array(color, float) / 255
    return np.where(value <= .04045, value / 12.92, ((value + .055) / 1.055) ** 2.4)


def mixed(first, second, amount):
    """Two colors, or arrays of them, blended by `amount` per point."""
    amount = np.clip(np.asarray(amount, float), 0, 1)[..., None]
    return first * (1 - amount) + second * amount
