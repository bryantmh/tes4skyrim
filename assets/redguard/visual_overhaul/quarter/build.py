"""Build the palace district's houses: arcades, shutters, tiled doorways, stone corners and burnt walls.

Run: python assets/redguard/visual_overhaul/quarter/build.py [--models jc_bl000 ...]. See: README.md
"""
from functools import partial
from pathlib import Path
import sys

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import house
import pages
from remodel import Family, Look, run
from setpiece import plain

SKINS = pages.SKINS | {"000000": partial(plain, (10, 9, 8), "smooth", .1)}
NAMES = tuple(f"jc_bl{i:03d}" for i in (0, 1, 2, 3, 4, 5, 6, 7, 9, 10))
HOUSE = partial(house, skins=SKINS, fittings=pages.FITTINGS, deep=0.0, wear=0.0)
FAMILY = Family("quarter", dict.fromkeys(NAMES, HOUSE), SKINS, {page: Look(True, glossiness=10, specular=.2) for page in SKINS},
                reach=90.0, shade=.7)

if __name__ == "__main__":
    run(FAMILY, __doc__)
