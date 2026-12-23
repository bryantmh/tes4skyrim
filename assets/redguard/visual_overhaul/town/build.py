"""Build the harbor town's houses: the tavern, the mages guild, the shops and homes, with real doors, beams and tiles."""
from functools import partial
from pathlib import Path
import sys

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import Courses, house
import pages
from remodel import Family, Look, run
from setpiece import plain

SKINS = pages.SKINS | {
    "000000": partial(plain, (12, 11, 10), "smooth", .1), "1b0a02": partial(plain, (27, 10, 2), "wood"),
    "5fc639": partial(plain, (70, 110, 45), "smooth", .2), "6e5537": partial(plain, (110, 85, 55)),
    "e4e403": partial(plain, (228, 200, 40), "smooth", .6)}
ROOFS = {"133_1": Courses((.039, .242, .445, .664, .875), (.05, .2, .345, .5, .655, .8, .95), 7.0, 5.0),
         "133_2": Courses((.148, .414, .703, .977), (), 6.0)}
TIMBERS = ("132_0", "132_1", "132_2")
FRAMES = [("132_2", ("133_0", "151_0"), None, (4, 4)), ("132_2", ("16_7", "133_6"), None, (5, 5))]
NAMES = ("tavern", "mguild", *(f"tsblg{i:02d}" for i in (1, 2, 3, 4, 5, 6, 7, 9, 11)), *(f"tssblg{i:02d}" for i in (1, 2, 3, 4)),
         "mkblg1", "mkblg2", "mkblg3a", "mkblg4", "mkblg5", "mkblg6", "mkblg7")
HOUSE = partial(house, skins=SKINS, timbers=TIMBERS, roofs=ROOFS, fittings=pages.FITTINGS, frames=FRAMES, crease=36,
                deep=0.0, wear=.2)
FAMILY = Family("town", dict.fromkeys(NAMES, HOUSE), SKINS,
                {**{page: Look(True, glossiness=10, specular=.2) for page in SKINS},
                 **{page: Look(True, glossiness=50, specular=.7) for page in ("133_0", "151_0", "180_3")},
                 **{page: Look(True, glossiness=35, specular=.6) for page in ("133_6", "16_7")}},
                reach=90.0, shade=.7)

if __name__ == "__main__":
    run(FAMILY, __doc__)
