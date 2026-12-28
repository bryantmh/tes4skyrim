"""Build the temple: its clay walls in relief, with real cornices, door jambs and steps."""
from functools import partial
from pathlib import Path
import sys

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent)]

from compose import Piece, Set, column, composed
from remodel import Family, Look, run
from scans import Stuff, surface
from setpiece import Band, piece, plain

CLAY = Stuff("Plaster003", relief=2.6, contrast=1.7)
SANDSTONE = Stuff("Rock030", relief=1.7, contrast=.75)
STONES = Stuff("Bricks075A", relief=8.0, contrast=1.1, hue=.12)
EDGE = {"lift": 8.0, "corner": 2.0, "bevel": 5.0, "ragged": 3.0, "gap": 0.0, "vary": .05}


def ledges(*spans):
    """The dark string courses a page paints from one height to another."""
    return Set(tuple(Piece(-20, top, 150, bottom) for top, bottom in spans), SANDSTONE, paint=(76, 42, 34), **EDGE)


FRAMES, PANES = ((Piece(20, 22, 45, 52), Piece(82, 22, 109, 52)), (Piece(25, 28, 39, 47), Piece(88, 28, 102, 47)))
STUDS = tuple(piece for left in (43, 81) for piece in column(left, left + 8, *range(42, 193, 15)))
SKINS = {
    "190_2": partial(surface, "190_2", CLAY, blur=7.0, form=.7), "190_1": partial(surface, "190_1", SANDSTONE, blur=6.0, form=.3),
    "190_4": partial(surface, "190_4", SANDSTONE, blur=6.0, form=.4), "190_6": partial(surface, "190_6", CLAY, blur=6.0, scale=16),
    "190_5": partial(composed, "190_5", [ledges((4, 13), (50, 60))], CLAY, blur=7.0, form=.7),
    "190_0": partial(composed, "190_0", [ledges((101, 116))], SANDSTONE, blur=6.0, form=.3),
    "190_3": partial(composed, "190_3", [ledges((54, 64), (68, 76), (114, 124))], CLAY, blur=7.0, form=.7),
    "190_7": partial(composed, "190_7", [Set(FRAMES, SANDSTONE, paint=(48, 24, 22), **EDGE),
                                         Set(PANES, CLAY, paint=(196, 108, 58), **{**EDGE, "lift": -6.0})], CLAY, form=.7),
    "140_0": partial(surface, "140_0", STONES, blur=14.0),
    "191_0": partial(composed, "191_0", [Set(STUDS, SANDSTONE, **{**EDGE, "gap": 10.0, "corner": 6.0})], CLAY, blur=2.0, form=1.0)}
SKINS["trim"] = partial(plain, (92, 46, 32), seed=9)
BANDS = [Band("190_5", 1, (.115, .875), "trim", (4.5, 5.5)), Band("190_3", 1, (.47, .55, .93), "trim", (4.5, 5.5)),
         Band("190_0", 1, (.87,), "trim", (4, 5)), Band("191_0", 0, (.33, .43, .52, .62), "trim", (3, 3))]
FAMILY = Family("temple", {"temple": partial(piece, skins=SKINS, bands=BANDS, deep=0.0, wear=.2)}, SKINS,
                {page: Look(True, glossiness=9, specular=.18) for page in SKINS}, reach=110.0, shade=.75, thin=(3.0, 2.0, 1.5, 2.0))

if __name__ == "__main__":
    run(FAMILY, __doc__)
