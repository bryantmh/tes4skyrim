"""Build the lighthouse, its hut and the furniture inside: rounded plaster, real slates, boards and stone."""
from functools import partial
from pathlib import Path
import sys

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE.parent / "town")]

from building import Courses, Fitting, house
from compose import Piece, Set, composed, row
import pages as town
from remodel import Family, Look, run
from scans import Stuff, surface
from setpiece import Band, page_skins, plain

BLOCKS = (*row(-3, 28, -5, 70, 133), *row(28, 76, -5, 70, 133), *row(76, 102, -5, 70, 133), *row(102, 131, -5, 48, 133))
PLANKS = (*row(0, 45, 70, 326), *row(45, 86, 150, 406), *row(86, 128, 113, 369))
BEAM = (Piece(-5, 0, 261, 31),)
DECK = {**town.BOARD, "gap": 24.0, "bevel": 8.0}
RUST = Stuff("Rust004", relief=1.6, contrast=.9, gloss=.25)


def relaid(stem, like):
    """`stem`, painted as the town's page `like` is."""
    painter = town.SKINS[like]
    return painter.func(stem, *painter.args[1:], **painter.keywords)


SKINS = {page: town.SKINS[page] for page in ("132_2", "133_0", "133_1", "133_2", "133_6", "16_7", "97_5")}
SKINS |= {page: partial(surface, page, town.WOOD, blur=3.0, joints=3.0, sharp=1.2) for page in ("257_2", "257_5", "16_8")}
SKINS |= {page: partial(surface, page, town.PLASTER, blur=7.0, form=.4) for page in ("256_1", "257_0", "257_3", "258_6")}
SKINS |= {page: partial(surface, page, town.PEELING, blur=20.0, form=.3) for page in ("255_2", "255_3")}
SKINS |= {page: partial(composed, page, [Set(BLOCKS, town.ROCK, keep=.6)], town.MORTAR) for page in ("256_2", "258_0")}
SKINS |= {page: partial(surface, page, RUST, blur=6.0) for page in ("259_0", "259_1")}
SKINS |= {page: partial(surface, page, town.SANDSTONE, blur=.7, form=1.5) for page in ("259_3", "325_5")}
SKINS |= {page: partial(surface, page, town.PLASTER, blur=1.0, form=.8, scale=16) for page in ("258_1", "258_5", "259_2")}
SKINS |= {page: partial(surface, page, town.IRON, blur=3.0) for page in ("133_5", "134_0")}
SKINS |= {page: partial(relaid, page, like) for page, like in (("255_4", "95_0"), ("255_6", "130_2"), ("258_2", "97_1"), ("258_3", "97_2"))}
SKINS |= {
    "255_1": partial(composed, "255_1", [Set((Piece(-20, 223, 150, 257),), town.DARK_WOOD, **town.BOARD)], town.PLASTER, blur=8.0, form=1.0),
    "256_3": partial(composed, "256_3", [Set(row(228, 259, -5, 38, 64, 110, 133), town.ROCK, keep=.6)], town.PEELING, blur=22.0, form=.3),
    "256_0": partial(surface, "256_0", town.DARK_WOOD, blur=3.0, joints=2.0, sharp=1.2),
    "136_0": partial(composed, "136_0", [Set(PLANKS, town.WOOD, **DECK)], town.MORTAR, fill=(16, 13, 8)),
    "136_1": partial(composed, "136_1", [Set(BEAM, town.WOOD, **{**DECK, "gap": 8.0})], town.MORTAR, fill=(16, 13, 8), scale=16)}
SKINS |= page_skins({"257_4": {"carve": 30, "grain": "smooth", "gloss": .7}, "256_4": {"carve": 4, "grain": "smooth", "gloss": .85},
                     "256_5": {"carve": 4, "grain": "cloth", "gloss": .1}})
SKINS |= {"000000": partial(plain, (14, 13, 13), "metal", .3), "0606c2": partial(plain, (20, 28, 60), "smooth", .9),
          "185_1": partial(plain, (140, 175, 215), "smooth", .9), "beam": partial(plain, (92, 72, 44), "wood", seed=6)}
BANDS = [Band("257_2", 0, (.09, .91), "beam", (7, 6))]
FITTINGS = {page: town.FITTINGS[page] for page in ("133_0", "133_6", "16_7")} | {"136_0": Fitting(0.0, ((PLANKS, 2.5),), 4.0)}
ROOFS = {"133_2": Courses((.148, .414, .703, .977), (), 6.0)}
NAMES = ("ext1", "bld1", "bld2", "bld3", "bld4", "dock", "dockp", "door", "leki", "levr", "mirr", "mstan", "pole", "pyre",
         "shrin", "shut", "wall1", "wall2", "wall3", "wall4")
FAMILY = Family("lighthouse", {f"lh_{name}": partial(house, skins=SKINS, bands=BANDS, fittings=FITTINGS, roofs=ROOFS, crease=36, deep=0.0, wear=.12)
                               for name in NAMES}, SKINS,
                {**{page: Look(True, glossiness=10, specular=.2) for page in SKINS},
                 **{page: Look(True, glossiness=50, specular=.7) for page in ("256_4", "257_4", "133_0", "0606c2")}},
                reach=90.0, shade=.7)

if __name__ == "__main__":
    run(FAMILY, __doc__)
