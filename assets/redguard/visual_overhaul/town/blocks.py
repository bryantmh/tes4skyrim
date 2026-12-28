"""The pages of the harbor's two big blocks: sand plaster with stone corners and battlements, and their scroll frieze."""
from functools import partial

from building import Fitting
from compose import Piece, Set, composed, row
from joinery import material
from mold import Mold, molded
from pages import BOARD, DARK_WOOD, MORTAR, PLASTER, ROCK
from scans import Stuff, surface
from skins import Skin

CARVED = Stuff("Rock051", relief=1.0, contrast=.7, gloss=.14, hue=.15)
#: The battlements' stones, the corner stones, and those over and beside the great door.
TEETH = (*row(0, 32, 0, 34, 77, 128), *row(32, 64, -8, 56, 100, 136), *row(64, 96, -8, 34.5), *row(64, 96, 76.5, 136))
TOOTHED = tuple(Piece(left, top, 128, top + 32) for left, top in zip((77.5, 101, 77, 99, 77, 98.5, 77.5, 99), range(0, 256, 32)))
OVER = row(-2, 54.5, 5, 33, 63, 95.5, 125, 154, 190)
BESIDE = (*row(54.5, 67, 24, 68), *row(67, 100, 3, 44, 68), *row(100, 131, 23, 68), *row(131, 162, 3, 44, 68), *row(162, 192, 24, 68),
          *row(192, 224, 2, 44, 68), *row(224, 258, 24, 68))
STONES = {"139_0": TEETH, "139_2": TOOTHED, "139_3": OVER + BESIDE}
MOLDINGS = (Piece(0, 2.2, 256, 6.2), Piece(0, 56, 256, 60))
BEAM = (Piece(0, 0, 256, 32),)


def corners(page):
    """Sand plaster round whole stones."""
    return composed(page, [Set(STONES[page], ROCK, corner=9.0, ragged=5.0, gap=3.0, keep=.6)], PLASTER, blur=12, inset=5, form=.4,
                    wraps=page == "139_0")


def scrollwork(page):
    """The carved scroll frieze under the roof: hearts and curling stems either side of its middle, on dark stone."""
    mold = Mold(256, 64)
    half = mold.fold(128)
    half.strand([(x, 30) for x in range(136, 223, 5)], 1.5, 1.2)
    for x, size in ((128, 3.4), (157, 2.6), (192, 2.4), (222, 4.2)):
        half.ball(x, 30, size, size, .8 * size)
    for turn in (-68, -34, 0, 34, 68):
        half.leaf(224, 30, turn, 21, 3.2, 2.8)
    for hand in (-1, 1):
        half.scroll(143, 30 + 12.5 * hand, 9.5, hand, 200 * hand, 1.25, 1.1, leaves=3)
        half.strand([(163, 30), (166, 30 + 13 * hand), (178, 30 + 20 * hand), (191, 30 + 18 * hand), (195, 30 + 9 * hand), (187, 30 + 3 * hand)], (1.2, 2.2, 3.2, 2.6, 1.8, .8), .9)
        half.leaf(178, 30 + 18 * hand, -80 * hand, 11, 2.6, 2.2)
        half.scroll(208, 30 + 15 * hand, 8.0, -hand, 90 - 160 * hand, 1.2, 1.1, leaves=3)
        half.leaf(128, 30 + 5 * hand, 90 * hand, 18, 3.0, 2.6)
    for y in (4.2, 58):
        mold.strand([(x, y) for x in range(-6, 265, 6)], 1.9, 1.0)
    clay = material(CARVED, (66, 49, 36), 4, 2048)
    clay = Skin(*(field[:512] for field in (clay.color, clay.height, clay.gloss)))
    return molded(clay, mold, (206, 156, 108), 2.3, 1.6)


SKINS = {"136_4": partial(surface, "136_4", PLASTER, blur=8.0, form=.5), "136_3": partial(scrollwork, "136_3"),
         "136_1": partial(composed, "136_1", [Set(BEAM, DARK_WOOD, **BOARD)], MORTAR, fill=(16, 13, 8), scale=16),
         **{page: partial(corners, page) for page in STONES}}
FITTINGS = {"139_0": Fitting(0.0, ((TEETH, 4.0),), 1.4), "139_2": Fitting(0.0, ((TOOTHED, 4.0),), 1.4),
            "139_3": Fitting(0.0, ((OVER + BESIDE, 5.0),), 1.4), "136_3": Fitting(0.0, ((MOLDINGS, 2.5),))}
