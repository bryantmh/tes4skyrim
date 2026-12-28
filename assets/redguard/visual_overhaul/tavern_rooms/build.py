"""Build the Draggin' Tale's rooms: flagged floor, rubble walls under beams and plaster, slate chimney, paneled ceiling,
the hearth with its iron hood and logs, and the inn's partition and door."""
from dataclasses import replace
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE.parent / "town"), str(SOURCE)]

from building import Fitting, fit, house, settled
from compose import Set, composed, row
from joinery import Joiner, material
import pages as town
from parts import lathe
from refine import crosses
from remodel import Family, Look, Model, run
from scans import Stuff, carving, surface
from setpiece import add_faces, plain
from stones import FLOOR, WALL
import tavern_fittings.build as fittings

RED = Stuff("Wood067", .8, relief=1.8, contrast=1.0, gloss=.24, hue=.25)
SLATE = replace(town.ROCK, relief=2.0, contrast=.9)
SOOTY = Stuff("Metal023", .7, relief=2.0, contrast=.9, gloss=.35, hue=.3)
BARK = Stuff("Rock051", .5, relief=5.0, contrast=1.3, gloss=.08, hue=.2)
HEWN = {"corner": 9.0, "ragged": 6.0, "bevel": 9.0, "gap": -2.0, "lift": 12.0, "keep": .55, "hewn": 5.0}
BEAM, PLANKS = row(233, 262, -20, 150), row(-5, 133, 0, 32, 64, 96, 128)
NAILS = tuple((x + d, y) for x in (0, 32, 64, 96) for d in (8, 24) for y in (30, 93))


def rubble(page):
    """A wall of split stones set in mortar on a red sill beam."""
    return composed(page, [Set(WALL, town.ROCK, **HEWN), Set(BEAM, RED, **town.BOARD)], town.MORTAR, blur=6.0)


SKINS = {"188_0": partial(composed, "188_0", [Set(FLOOR, town.ROCK, **HEWN)], town.MORTAR, blur=6.0, bright=1.1, fill=(52, 46, 40)),
         **{page: partial(rubble, page) for page in ("188_8", "189_0")}, "188_10": partial(carving, "188_10", SLATE, deep=9, blur=2.0, sharp=.8),
         "188_3": partial(surface, "188_3", RED, blur=2.0, joints=2.0), "188_4": partial(surface, "188_4", RED, blur=6.0), "188_15": partial(surface, "188_15", replace(RED, turn=90.0), blur=2.0, joints=2.0),
         "188_9": partial(surface, "188_9", town.PLASTER, blur=9.0, form=.3), "188_12": partial(surface, "188_12", SOOTY, blur=4.0), "188_16": fittings.panel,
         "188_11": partial(composed, "188_11", [Set(PLANKS, town.WOOD, **town.BOARD), town.nails(1.5, *NAILS)], town.MORTAR, fill=(14, 11, 7)),
         "189_1": partial(carving, "189_1", SLATE, deep=9, blur=2.0, sharp=.8), "133_6": town.SKINS["133_6"], "0606c2": partial(plain, (6, 6, 12), "smooth", .1),
         "bark": partial(material, BARK, (58, 42, 30), 2), "cut end": partial(material, RED, (112, 82, 54), 4), "char": partial(material, BARK, (18, 15, 13), 6)}
FITTINGS = {"133_6": town.FITTINGS["133_6"], **{page: Fitting(0.0, ((BEAM, 5.0),)) for page in ("188_8", "189_0")}, "188_11": Fitting(0.0, ((PLANKS, 1.2),), .8)}
ROOM = partial(house, skins=SKINS, fittings=FITTINGS, crease=14, deep=0.0, wear=.12)


def logs(shell):
    """Three split logs stacked in the hearth, their bark cracked and their undersides burned."""
    model, low, high = Joiner(seed=6, vary=.12), shell.points.min(0), shell.points.max(0)
    middle = (low + high) / 2
    for x, z, radius, skin in ((-13.0, -14.5, 13.0, "char"), (12.0, -12.0, 14.5, "char"), (-9.0, 13.0, 14.8, "bark")):
        ends = [low[1] + model.rng.uniform(0, 4), high[1] - model.rng.uniform(0, 4)]
        spots = np.linspace(*ends, 9)
        outline = [(y - spots[0], radius * model.rng.uniform(.93, 1.0)) for y in spots]
        start = np.array((middle[0] + x, spots[0], middle[2] + z))
        model.add(skin, lathe(start, (0, 1, 0), outline, 14, (2.0, 40.0)))
        for y, way in ((spots[0], -1), (spots[-1], 1)):
            model.add("cut end", lathe((start[0], y, start[2]), (0, way, 0), ((0, radius * .94), (.8, radius * .9), (1.0, .05)), 14, (1.0, 30.0)))
    return model


def door(shell):
    """The inn's door leaf: planks, battens, straps and rings on both faces, its edges plain wood."""
    model, shell = Model(), settled(shell)
    wide = np.abs(crosses(shell.points, shell.faces)).argmax(1) == 1
    fit(model, shell.pick(wide), "133_6", replace(town.FITTINGS["133_6"], depth=0.0))
    add_faces(model, shell.split(40), 30, 0)
    return model


STONE, WOOD = Look(True, glossiness=16, specular=.3), Look(True, glossiness=26, specular=.4)
FAMILY = Family("tavern_rooms", {"tavint": ROOM, "innwalls": partial(ROOM, crease=0, wear=.0), "inndoor": door, "tv_hood": partial(house, skins=SKINS, deep=0.0, wear=.03), "tv_flogs": logs}, SKINS,
                {page: STONE for page in SKINS} | dict.fromkeys(("188_3", "188_4", "188_15", "188_16", "188_11"), WOOD) |
                {"188_12": Look(True, glossiness=40, specular=.7), "188_0": Look(True, glossiness=40, specular=.5)}, reach=90.0, shade=.6)

if __name__ == "__main__":
    run(FAMILY, __doc__)
