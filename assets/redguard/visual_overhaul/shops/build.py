"""Build the rooms behind the town's doors: the shops, the smugglers' den, the hideaway tower, the bookseller's, the
silversmith's, Rollo's, the ship's hold and the old man's house, with real doors, windows, tiles and beams."""
from dataclasses import replace
from functools import partial
from pathlib import Path
import sys

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE.parent / "town")]

from building import Fitting, house
from compose import Set, column, composed, row
from laid import layouts
from ornament import wreath
import pages as town
from remodel import Family, Look, run
from scans import Stuff, surface
from setpiece import plain

PINE = Stuff("Wood062", relief=2.0, contrast=1.0, gloss=.22, hue=.3)
OAK = Stuff("Wood067", .7, relief=1.8, contrast=1.0, gloss=.24, hue=.3)
UPRIGHT = replace(OAK, turn=90.0)
CARPET = Stuff("Fabric030", .8, relief=1.6, contrast=1.0, gloss=.04, hue=.3)
#: The frame round the bookseller's panel, and the log lying along the top of the old man's wall.
FRAME = (*column(-3, 6, -5, 261), *column(58, 67, -5, 261), *row(-3, 5, 6, 58), *row(251, 259, 6, 58))
LOG = (*row(-6, 16, -5, 133), *row(16, 33, -5, 133))
NEW = {
    "91_0": partial(composed, "91_0", [town.tiles(*town.FRIEZE["95_2"])], town.PEELING, blur=6.0, form=.8,
                    emblems=((wreath, 31.5, 33, 15), (wreath, 31.5, 97, 15))),
    "91_2": partial(surface, "91_2", CARPET, blur=.55), "148_0": partial(surface, "148_0", PINE, blur=1.4, joints=5.0, sharp=.6),
    "148_12": partial(surface, "148_12", town.IRON, scale=16, blur=2.0),
    "280_7": partial(composed, "280_7", [Set(LOG, town.DARK_WOOD, **{**town.BOARD, "arch": 16.0})], town.PEELING, blur=9.0, form=.8),
    "183_0": partial(composed, "183_0", [Set(FRAME, OAK, **town.BOARD)], OAK, blur=2.5, inset=3.0),
    "183_2": partial(surface, "183_2", OAK, blur=2.4), **{page: partial(surface, page, UPRIGHT, blur=2.0) for page in ("183_1", "183_3")},
    **{page: partial(surface, page, UPRIGHT, blur=1.6, joints=2.5) for page in ("105_6", "103_4")}, "103_3": partial(surface, "103_3", UPRIGHT, blur=1.0, form=.6), "2e333e": partial(plain, (46, 51, 62), "smooth", .2)}
SKINS = {page: town.SKINS[page] for page in ("16_7", "95_2", "97_2", "97_4", "97_5", "130_0", "130_4", "131_0", "131_2", "131_3", "132_0", "132_1", "132_2",
                                             "133_0", "133_4", "133_6", "185_0")} | NEW
FITTINGS = {page: town.FITTINGS[page] for page in ("16_7", "95_2", "97_2", "97_4", "130_0", "130_4", "131_3", "133_0", "133_6", "185_0")} | {
    "91_0": town.FITTINGS["95_2"], "280_7": Fitting(0.0, ((LOG, 7.0),)), "183_0": Fitting(0.0, ((FRAME, 2.0),), .3)}
FRAMES = [("132_2", ("133_0",), None, (4, 4)), ("132_2", ("16_7", "133_6"), None, (5, 5))]
ROOM = partial(house, skins=SKINS, fittings=FITTINGS, frames=FRAMES, crease=14, deep=0.0, wear=.12, stones=layouts(("131_0", "131_2")))
RAIL = partial(house, skins=SKINS, crease=80, deep=0.0, wear=.2)
NAMES = ("gr_shop", "cg_shop", "sd_den", "ss_shop", "ss_room", "ht_001", "ht_002", "bk_jffr", "rr_rollo", "boatint", "boatint2", "vr_house", "jfrbook")
FAMILY = Family("shops", dict.fromkeys(NAMES, ROOM) | dict.fromkeys(("bk_rail1", "bk_rail2"), RAIL), SKINS,
                {**{page: Look(True, glossiness=12, specular=.25) for page in SKINS}, "133_0": Look(True, glossiness=50, specular=.7),
                 **{page: Look(True, glossiness=35, specular=.6) for page in ("133_6", "16_7", "148_12")}}, reach=90.0, shade=.6)

if __name__ == "__main__":
    run(FAMILY, __doc__)
