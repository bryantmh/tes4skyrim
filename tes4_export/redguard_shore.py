"""Redguard's ground between its grid points, and the shore where it meets the sea.

See: docs/commentary/tes4_export_redguard.md#square-split
"""

import numpy as np
from scipy import ndimage

from .redguard_formats import WLD_CELL, WLD_SIZE
from .redguard_scene import HALF
from .redguard_streams import vertex_share

#: The land under Redguard's sea, which it drew as a water plane at height 0.
SEA_FLOOR = -420.0
#: How many land vertices the stepped edge of the sea's squares is smoothed over.
SHORE_SPREAD = 1.5
#: Land this low by the sea follows the smoothed shoreline; what stands higher keeps its height.
BEACH = 24.0
#: The most a beach at the sea's own level is lifted, and how steeply the ground runs through that level.
DRY, STRAND = 16.0, 96.0
#: The shoal under what stands in the sea: Redguard's posts and rocks end at the water's surface.
SHOAL = -24.0
#: What comes down this near the sea's level stands in it; a bridge's planks hang higher.
FEET = 32.0
#: Units between the points a model's edges are looked at.
STEP = 32
#: A vertex with this much sea or land about it is off the shore.
OFFSHORE = 0.01


def vertex_heights(grid: np.ndarray) -> np.ndarray:
    """Land height at every Skyrim vertex (iy north, ix east), 513 x 513, between the grid points as Redguard draws it:
    a square is two triangles, split from its northwest corner to its southeast one."""
    out = np.empty((2 * WLD_SIZE + 1,) * 2)
    out[::2, ::2] = grid
    out[1::2, ::2] = (grid[:-1] + grid[1:]) / 2
    out[::2, 1::2] = (grid[:, :-1] + grid[:, 1:]) / 2
    out[1::2, 1::2] = (grid[:-1, :-1] + grid[1:, 1:]) / 2
    return out[::-1]


def sea_share(sea: np.ndarray) -> np.ndarray:
    """The share of `sea` squares about each land vertex (rows from the south), its steps rounded off."""
    return vertex_share(sea, SHORE_SPREAD)[::-1]


def on_shore(share: np.ndarray) -> np.ndarray:
    """Which land vertices lie about the shoreline."""
    return (share > OFFSHORE) & (share < 1 - OFFSHORE)


def shoals(models) -> np.ndarray:
    """The land vertices round the squares that the feet of `models`, (faces, Skyrim points) pairs, stand in.

    See: docs/commentary/tes4_export_redguard.md#shoals
    """
    side = 2 * WLD_SIZE
    under = np.zeros((side + 1,) * 2, bool)
    for faces, points in models:
        points = np.array(points, float)
        if not SHOAL <= points[:, 2].min() <= FEET:
            continue
        foot = np.zeros((side, side), bool)
        for face in faces:
            ring = points[face.vertices]
            for a, b in zip(ring, np.roll(ring, -1, 0)):
                along = np.linspace(0, 1, int(np.hypot(*(b - a)[:2]) // STEP) + 2)[:, None]
                spots = a + along * (b - a)
                ix, iy = ((spots[spots[:, 2] <= FEET, :2] + HALF) // (WLD_CELL // 2)).astype(int).T
                held = (ix >= 0) & (iy >= 0) & (ix < side) & (iy < side)
                foot[iy[held], ix[held]] = True
        iy, ix = np.nonzero(ndimage.binary_fill_holes(foot))
        for dx, dy in ((0, 0), (1, 0), (0, 1), (1, 1)):
            under[iy + dy, ix + dx] = True
    return under


def shape_shore(land: np.ndarray, share: np.ndarray, shoal: np.ndarray) -> np.ndarray:
    """`land` with its beaches sloping through the sea's level along the smoothed shoreline (`sea_share`).

    `shoal`: the vertices under what stands in the sea (`shoals`), whose floor comes up to it.
    """
    out = 2 * (0.5 - share)
    slope = np.where(out > 0, np.minimum(out * STRAND, DRY), out * STRAND + out ** 3 * (-SEA_FLOOR - STRAND))
    shaped = np.where(out > 0, np.maximum(land, slope), slope)
    shaped = np.where(on_shore(share) & (land <= BEACH), shaped, land)
    return np.where(shoal, np.maximum(shaped, SHOAL), shaped)
