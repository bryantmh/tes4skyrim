"""Redguard's ground between its grid points, and the shore where it meets the sea.

See: docs/commentary/tes4_export_redguard.md#square-split
"""

import numpy as np
from scipy import ndimage

from .redguard_formats import WLD_SIZE
from .redguard_streams import vertex_share

#: The land under Redguard's sea, which it drew as a water plane at height 0.
SEA_FLOOR = -420.0
#: How many land vertices the stepped edge of the sea's squares is smoothed over.
SHORE_SPREAD = 1.5
#: Land this low by the sea follows the smoothed shoreline; what stands higher keeps its height.
BEACH = 24.0
#: The most a beach at the sea's own level is lifted, and how steeply the ground runs through that level.
DRY, STRAND = 16.0, 96.0
#: The highest a shoal under a model standing in the sea reaches.
SHOAL = -24.0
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


def shape_shore(land: np.ndarray, share: np.ndarray, stood: set) -> np.ndarray:
    """`land` with its beaches sloping through the sea's level along the smoothed shoreline (`sea_share`).

    `stood`: the grid points under models that stand on the water, whose land stays a shoal.
    """
    out = 2 * (0.5 - share)
    slope = np.where(out > 0, np.minimum(out * STRAND, DRY), out * STRAND + out ** 3 * (-SEA_FLOOR - STRAND))
    shoal = np.zeros(land.shape, bool)
    for gx, gz in stood:
        if 0 <= gx <= WLD_SIZE and 0 <= gz <= WLD_SIZE:
            shoal[2 * (WLD_SIZE - gz), 2 * gx] = True
    shoal = ndimage.binary_dilation(shoal, np.ones((3, 3), bool))
    wet = np.where(shoal, np.maximum(slope, np.minimum(land, SHOAL)), slope)
    shaped = np.where(out > 0, np.maximum(land, slope), wet)
    return np.where(on_shore(share) & (land <= BEACH), shaped, land)
