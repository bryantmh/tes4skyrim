"""The catacombs' urn pillars: shafts turned like urns between square tiled blocks, two of them broken."""
from dataclasses import replace

import numpy as np
from scipy.interpolate import PchipInterpolator

from relief import broken
from parts import lathe
from refine import crosses
from setpiece import piece

#: The pages drawn round a shaft.
SHAFT = ("208_0", "208_2", "208_3", "208_10")
#: A turned molding where a shaft meets the next page: (height, how far out).
MOLDING = ((-4.5, -1), (-3.8, 3.0), (-1.4, 4.6), (1.4, 4.6), (3.8, 3.0), (4.5, -1))


def turned(shell, sides, smooth=True):
    """The many-sided shaft `shell` made round about its own middle, its outline eased from ring to ring if `smooth`."""
    middle = (shell.points[:, :2].min(0) + shell.points[:, :2].max(0)) / 2
    half = np.pi / sides

    def ringed(points):
        """How far out each place's ring of corners lies, and its place from the middle."""
        away = points[:, :2] - middle
        turn = np.mod(np.arctan2(away[:, 1], away[:, 0]) - first, 2 * half) - half
        return np.linalg.norm(away, axis=1) * np.cos(turn) / np.cos(half), away
    widest = shell.points[np.linalg.norm(shell.points[:, :2] - middle, axis=1).argmax(), :2] - middle
    first = np.arctan2(widest[1], widest[0])
    size, _ = ringed(shell.points)
    levels = np.unique(shell.points[:, 2].round())
    outline = np.array([size[np.abs(shell.points[:, 2] - z) < 1].min() for z in levels])
    fine = shell.split(20)
    out, away = ringed(fine.points)
    grown = out
    if smooth:
        straight = np.interp(fine.points[:, 2], levels, outline)
        eased = PchipInterpolator(levels, outline)(fine.points[:, 2])
        grown = np.where(np.abs(out - straight) < 1.5, .6 * eased + .4 * out, out)
    way = away / np.maximum(np.linalg.norm(away, axis=1), 1e-6)[:, None]
    return replace(fine, points=np.column_stack([middle + way * grown[:, None], fine.points[:, 2]])), middle, levels, outline


def urn(skins, sides, moldings, shell):
    """An urn pillar: its shaft turned, its blocks as they are, and a molding round it at each of the heights `moldings`."""
    shaft, middle, levels, outline = turned(shell.on(*SHAFT), sides)
    model = piece(shaft, skins, crease=50, deep=.8, wear=0.0)
    blocks = shell.pick(~np.isin(shell.page, SHAFT))
    for skin, rows in piece(blocks, skins, crease=30, deep=.8, wear=.06).rows.items():
        model.rows.setdefault(skin, []).extend(rows)
    for z in moldings:
        wide = np.interp(z, levels, outline)
        model.add("208_10", lathe((*middle, z), (0, 0, 1), [(up, wide + out) for up, out in MOLDING], 24, (3.0, 60.0)))
    return model


def breaks(shell, axis):
    """Points over the faces where a shaft of `shell` along `axis` broke off."""
    part = shell.on("208_3", "208_10")
    way = crosses(part.points, part.faces)
    torn = np.abs(way[:, axis]) > .5 * np.linalg.norm(way, axis=1)
    corners = part.points[part.faces[torn]]
    share = np.random.default_rng(3).dirichlet((1, 1, 1), 40)
    return np.einsum("sk,fkd->fsd", share, corners).reshape(-1, 3)


def stumps(skins, shell):
    """The pillar broken in two: its capital still hanging, its foot still standing."""
    moldings = (372, -338)
    model = piece(shell, skins, crease=40, deep=.8, wear=0.0)
    for z, wide in zip(moldings, (36, 41)):
        model.add("208_10", lathe((0, 0, z), (0, 0, 1), [(up, wide + out) for up, out in MOLDING], 24, (3.0, 60.0)))
    return broken(model, breaks(shell, 2), 7.0, 30.0)


def fallen(skins, shell):
    """The piece of shaft that fell from it, lying on its side."""
    upright = replace(shell, points=shell.points[:, [1, 2, 0]])
    ring = upright.points[np.abs(upright.points[:, 2] - 181) < 1]
    lying = turned(replace(upright, points=upright.points - (*ring[:, :2].mean(0), 0)), 8, smooth=False)[0]
    model = piece(replace(lying, points=lying.points[:, [2, 0, 1]]), skins, crease=50, deep=.8, wear=0.0)
    return broken(model, breaks(shell, 0), 8.0, 34.0)
