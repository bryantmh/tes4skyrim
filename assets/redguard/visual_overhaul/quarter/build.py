"""Build the palace district's houses: arcades, shutters, tiled doorways, stone corners and burnt walls, and the old quarter's ruins.

Run: python assets/redguard/visual_overhaul/quarter/build.py [--models jc_bl000 ...]. See: README.md
"""
from functools import partial
from pathlib import Path
import sys

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import CLAY_TILES, house, one_door
from joinery import material
import pages
from remodel import Family, Look, run
from ruins import MODELS
from scans import Stuff, surface
from setpiece import plain
from town import pages as town

CHAR = Stuff("Wood067", relief=4.0, contrast=1.6, gloss=.1, hue=.1)
SKINS = pages.SKINS | {"000000": partial(plain, (10, 9, 8), "smooth", .1), "charred": partial(material, CHAR, (30, 24, 20), 3), "277_37": partial(surface, "277_37", pages.ROCK, blur=6.0)}
NAMES = tuple(f"jc_bl{i:03d}" for i in (0, 1, 2, 3, 4, 5, 6, 7, 9, 10))
#: Pieces of roof lying where they fell.
FALLEN = tuple(f"jc_bl09{letter}" for letter in "abcdefghijklmno")
HOUSE = partial(house, skins=SKINS, fittings=pages.FITTINGS, deep=0.0, wear=0.0)
#: The jail's doors, floor and roof, drawn as the harbor town's.
JAIL = SKINS | {page: town.SKINS[page] for page in ("132_1", "133_0", "133_1", "16_7")} | {"88_0": partial(surface, "88_0", pages.ROCK, blur=4.0)}


def jail(shell):
    """The jail's front: coursed walls under a tiled roof, broad steps between low walls, and its barred windows."""
    fittings = pages.FITTINGS | {page: town.FITTINGS[page] for page in ("133_0", "16_7")}
    return house(one_door(shell), skins=JAIL, roofs={"133_1": CLAY_TILES}, fittings=fittings, crease=36, deep=0.0, wear=.2)


FAMILY = Family("quarter", dict.fromkeys(NAMES, HOUSE) | dict.fromkeys(FALLEN, HOUSE) | MODELS | {"jailfr00": jail}, JAIL, {page: Look(True, glossiness=10, specular=.2) for page in JAIL},
                reach=90.0, shade=.7)

if __name__ == "__main__":
    run(FAMILY, __doc__)
