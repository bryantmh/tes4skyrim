"""Build the smugglers' hideout: the cavern, its houses on stilts, quay, plank walks, stairs, tiled roofs, gate and shutters."""
from functools import partial
from pathlib import Path
import sys

import numpy as np
from scipy.spatial import cKDTree

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import CLAY_TILES, Courses, fit, house, settled
from laid import layouts
import pages
from remodel import Family, Look, Model, run
from setpiece import add_faces, plain

SKINS = pages.SKINS | {"0606c2": partial(plain, (28, 18, 13), "wood")}
ROOFS = {"133_1": CLAY_TILES,
         "133_2": Courses((.148, .414, .703, .977), (), 6.0)}
FRAMES = [("216_4", ("133_0",), None, (4, 4)), ("216_4", ("16_7",), None, (5, 5))]
NAMES = ("hi_bld1", "hi_bld2", "hi_bld2a", "hi_bld2b", "hi_bld2c", "hi_bld2d", "hi_bld2e", "hi_bld3", "hi_bld4", "hi_bld4a", "hi_bld5",
         "hi_bld5a", "hi_bld6", "hi_bld7", "hi_bld7a", "hi_bld7b", "hi_bld7c", "hi_hst1", "hi_catw1", "hi_catw2", "hi_catw3", "hi_dock1",
         "hi_dpol1", "hi_dpol2", "hi_dpol3", "hi_plnk1", "hi_pole1", "hi_pole2", "hi_pole3", "hi_pole4", "hi_ramp1", "hi_buoy1", "window")
HOUSE = partial(house, skins=SKINS, roofs=ROOFS, fittings=pages.FITTINGS, frames=FRAMES, crease=36, deep=0.0, wear=.2, stones=layouts(("131_0",)))
#: The small gatehouse shows its tiles at a third of the others' size.
SMALL = {"133_1": Courses((.039, .242, .445, .664, .875), (.05, .2, .345, .5, .655, .8, .95), 2.6, 1.8, 3.5)}


def crags(points):
    """How far rock at `points` falls back behind the source's flat facets, 0..1: broad hollows with sharper ones in them."""
    out = np.zeros(len(points))
    for seed, (wide, share) in enumerate(((620, .5), (330, .32), (190, .18))):
        ways = np.random.default_rng(seed).normal(size=(5, 3)) * 2 * np.pi / wide
        out += share * (1 - np.abs(np.sin(points @ ways.T + 1.3 * np.arange(5)).mean(1)) * 2.2)
    return np.clip(out, 0, 1)


def cavern(shell, deep=34.0):
    """The cave: its walls hollowed up to `deep` units into the rock, not where they meet the floor or another model."""
    model, shell = Model(), settled(shell)
    built = tuple(np.intersect1d(shell.page, tuple(pages.FITTINGS)))
    walls = shell.on("215_0").split(170)
    held = np.zeros(len(walls.points), bool)
    held[np.unique(walls.open_edges())] = True
    corners, rest = walls.faces.ravel(), shell.pick(~np.isin(shell.page, ("215_0", *built)))
    hollow = np.where(held, 0, -deep * crags(walls.points))
    if len(rest.faces):
        away = cKDTree(rest.split(120).points).query(walls.points)[0]
        hollow *= np.clip((away - 90) / 300, 0, 1)
    add_faces(model, walls.displaced(hollow[corners]), 70, 0)
    if len(rest.faces):
        add_faces(model, rest.split(240), 50, 0)
    for page in built:
        fit(model, shell, page, pages.FITTINGS[page])
    return model


FAMILY = Family("hideout", dict.fromkeys(NAMES, HOUSE) | {"hi_int00": cavern, "hi_int01": cavern, "hi_buoy1": partial(HOUSE, crease=80)} | {"hi_bld2b": partial(HOUSE, roofs=SMALL)}, SKINS,
                {**{page: Look(True, glossiness=10, specular=.2) for page in SKINS}, "133_0": Look(True, glossiness=50, specular=.7),
                 **{page: Look(True, glossiness=35, specular=.6) for page in ("133_6", "16_7", "16_8")}},
                reach=90.0, shade=.7)

if __name__ == "__main__":
    run(FAMILY, __doc__)
