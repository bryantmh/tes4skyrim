"""Skin across an opening Skyrim's body file leaves under its own underwear.

See: docs/commentary/asset_convert_armor.md#skin-patch
"""

import numpy as np
from scipy.interpolate import RBFInterpolator
from scipy.spatial import Delaunay

#: Cells across an opening, and how far round it, in its own widths, the skin guides the patch.
_CELLS, _GUIDE_REACH = 8, 0.8


def _inside(points: np.ndarray, loop: np.ndarray) -> np.ndarray:
    """Which 2D `points` lie in the closed polygon `loop`."""
    a, b = loop, np.roll(loop, -1, axis=0)
    x, y = points[:, :1], points[:, 1:]
    spans = (a[:, 1] > y) != (b[:, 1] > y)
    rise = np.where(a[:, 1] == b[:, 1], 1.0, b[:, 1] - a[:, 1])
    return (spans & (x < a[:, 0] + (y - a[:, 1]) * (b[:, 0] - a[:, 0]) / rise)).sum(axis=1) % 2 == 1


def _mesh(loop: np.ndarray) -> tuple:
    """(2D points, triangles, counterclockwise) filling the polygon `loop`, whose corners come first."""
    low, size = loop.min(axis=0), np.ptp(loop, axis=0)
    grid = np.stack(np.meshgrid(*(np.arange(1, _CELLS) / _CELLS,) * 2), axis=-1).reshape(-1, 2) * size + low
    grid = grid[_inside(grid, loop)]
    apart = np.linalg.norm((grid[:, None] - loop) / size, axis=2).min(axis=1) > 0.5 / _CELLS
    points = np.concatenate((loop, grid[apart]))
    tris = Delaunay(points / size).simplices
    tris = tris[_inside(points[tris].mean(axis=1), loop)]
    a, b, c = (points[tris[:, i]] for i in range(3))
    turned = np.cross(np.c_[b - a, np.zeros(len(a))], np.c_[c - a, np.zeros(len(a))])[:, 2] < 0
    tris[turned] = tris[turned][:, ::-1]
    return points, tris


def _mirrored(uvs: np.ndarray, tris: np.ndarray, near: np.ndarray) -> bool:
    """Whether the skin's triangles near an opening run clockwise in its texture."""
    a, b, c = (uvs[tris[near[tris].all(axis=1)][:, i]] for i in range(3))
    return ((b - a)[:, 0] * (c - a)[:, 1] - (b - a)[:, 1] * (c - a)[:, 0]).sum() < 0


def patch_over(skin, rim: np.ndarray):
    """A SlotShape continuing `skin` smoothly over the opening its vertices `rim` ring, or None without a texture map.

    It is laid out in the skin's own texture map, so it meets the rim and shows the texture painted there.
    See: docs/commentary/asset_convert_armor.md#skin-patch
    """
    if 'uvs' not in skin.arrays:
        return None
    uvs = np.asarray(skin.arrays['uvs'], dtype=np.float64)
    loop = np.unique(uvs[rim].round(5), axis=0)
    spoke = loop - loop.mean(axis=0)
    loop = loop[np.argsort(np.arctan2(spoke[:, 1], spoke[:, 0]))]
    margin = np.ptp(loop, axis=0) * _GUIDE_REACH
    near = ((uvs > loop.min(axis=0) - margin) & (uvs < loop.max(axis=0) + margin)).all(axis=1)
    points, tris = _mesh(loop)
    guides, first = np.unique(uvs[near].round(5), axis=0, return_index=True)
    arrays = {'uvs': points}
    for name in ('verts', 'weights', 'colors'):
        if name in skin.arrays:
            values = np.asarray(skin.arrays[name], dtype=np.float64)[near][first]
            arrays[name] = RBFInterpolator(guides, values)(points)
            if name != 'verts':
                arrays[name] = np.clip(arrays[name], 0.0, values.max())
    arrays['weights'] /= arrays['weights'].sum(axis=1, keepdims=True)
    tris = tris[:, ::-1] if _mirrored(uvs, skin.tris, near) else tris
    part = np.bincount(skin.parts[near[skin.tris].all(axis=1)]).argmax()
    return skin._replace(arrays=arrays, tris=tris, parts=np.full(len(tris), part))
