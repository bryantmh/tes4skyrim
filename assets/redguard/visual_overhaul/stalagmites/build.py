"""Build the caverns' stalagmites, stalactites and stone stubs: flowstone, fluted where water ran down it, over the source's own shape."""
from functools import partial
from pathlib import Path
import sys

import numpy as np
from scipy.ndimage import map_coordinates

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from joinery import patchy
from relief import crags
from remodel import Family, Look, Model, run
from scans import Stuff
from skins import noise

DRIPSTONE = Stuff("Rock030", .5, relief=2.6, contrast=1.15, gloss=.3, hue=.3)
#: Each model's longest edge once split, how deep its flutes are, and how rounded its facets.
STONES = {"cv_stl01": (3.6, 1.1, .8), "cv_stl02": (6.0, 1.8, .8), "cv_stl03": (8.0, 2.2, .8), "cv_stl04": (22, 6, .8), "cv_stl05": (26, 7, .8), "cv_stl06": (30, 9, .8),
          "cv_stl07": (44, 12, .8), "cv_stl08": (13, 3.4, .8), "cv_stl09": (22, 6, .8), "cv_stl11": (52, 14, .8), "cv_stl12": (26, 6.5, .8), "cv_stla1": (17, 5, .8),
          "cv_stla2": (18, 4.5, .8), "cv_stlb1": (19, 5, .8), "cv_stlb2": (15, 3.8, .8), "cv_stag": (17, 5, .45), "cv_stad1": (17, 5, .45), "cv_stad2": (11, 4.5, .45),
          "cv_stau1": (17, 5, .45), "cv_stau2": (13, 5, .45)}
#: Units one repeat of the stone covers, at most.
TILE = 260.0


def spine(points):
    """(heights, middles, radii) of a standing stone, a station for each part of its height."""
    low, high = points[:, 2].min(), points[:, 2].max()
    edges = np.linspace(low, high, 13)
    spots, middles, radii = [], [], []
    for bottom, top in zip(edges, edges[1:]):
        part = points[(points[:, 2] >= bottom) & (points[:, 2] <= top)]
        if len(part) > 5:
            middle = (part[:, :2].min(0) + part[:, :2].max(0)) / 2
            spots.append((bottom + top) / 2)
            middles.append(middle)
            radii.append(np.linalg.norm(part[:, :2] - middle, axis=1).mean())
    return np.array(spots), np.array(middles), np.maximum(radii, .16 * max(radii))


def flowed(points, size):
    """How far flowstone stands out at `points`, about -1..1: upright flutes that wander, crossed by soft drip shelves."""
    field = noise((256, 256), (6, 6), 3, 11)

    def drawn(x, y):
        """The field at (x, y) in units of one flute."""
        return map_coordinates(field, np.stack([x, y]) * 256 / 6 % 256, order=1, mode="grid-wrap")

    x, y, z = points.T / size
    flutes = drawn(x + .12 * z, y + 40 - .09 * z) + drawn(y * .8 + 17, x * .8 - .1 * z)
    shelves = drawn(z * .8 + .25 * x, .3 * y + 90)
    return .85 * flutes + .4 * shelves


def wrapped(shell):
    """`shell` with the stone's texture laid round its spine, as large as it is thick there, so it is nowhere stretched."""
    spots, middles, radii = spine(shell.points)
    turns = max(1, round(2 * np.pi * radii.max() / TILE))
    corners = shell.points[shell.faces]
    middle = np.stack([np.interp(corners[..., 2], spots, middles[:, k]) for k in (0, 1)], -1)
    turn = np.arctan2(corners[..., 1] - middle[..., 1], corners[..., 0] - middle[..., 0]) / (2 * np.pi)
    turn += np.round(turn[:, :1] - turn)
    fine = np.linspace(corners[..., 2].min(), corners[..., 2].max(), 200)
    down = np.r_[0, np.cumsum(np.diff(fine) / np.interp(fine[1:], spots, radii))] * turns / (2 * np.pi)
    uv = np.stack([turn * turns, -np.interp(corners[..., 2], fine, down)], -1)
    flat = np.abs(np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])[:, 2]) > .8 * np.linalg.norm(np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]), axis=1)
    uv[flat] = corners[flat][..., :2] / TILE
    shell.uv = uv
    return shell


def stone(shell, longest, deep, pull):
    """One model: each of its stones rounded, fluted and craggy; its open edges stay in the rock they meet."""
    model = Model()
    shell.page[:] = "stone"
    for part in shell.pieces():
        part = part if hasattr(part, "points") else shell.pick(part)
        part = part.rounded(180.0, pull, longest, .3).softened(3, .5, 12.0)
        held = np.unique(part.open_edges())
        amount = deep * (flowed(part.points, 5.5 * deep) + .55 * crags(part.points * (1, 1, .6), 9 * deep, 3))
        amount[held] = np.minimum(amount[held], 0) * .3
        part = wrapped(part.displaced(amount[part.faces]))
        hollow = np.clip(.86 + .3 * amount[part.faces].ravel() / deep, .45, 1)
        model.add("stone", part.rows(60.0), hollow)
    return model


SKINS = {"stone": partial(patchy, DRIPSTONE, (78, 59, 40), (((122, 96, 60), .30, .7), ((36, 27, 22), .30, .75)), 3, 2048, .3, (12, 7), .6)}
LOOKS = {"stone": Look(glossiness=30, specular=.35)}
FAMILY = Family("stalagmites", {name: partial(stone, longest=size[0], deep=size[1], pull=size[2]) for name, size in STONES.items()}, SKINS, LOOKS, reach=70.0, shade=.6, thin=.25)

if __name__ == "__main__":
    run(FAMILY, __doc__)
