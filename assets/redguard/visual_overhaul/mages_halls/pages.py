"""The Mages Guild's pages: green ashlar, polished brown floor, gilded friezes, and carved panels of vines."""
from dataclasses import replace
from functools import partial

import numpy as np

from building import Fitting
from compose import Piece, Set, composed, row
from joinery import material
from mold import Mold, foliage, molded
import mages_guild.build as gilding
import pages as town
from scans import Stuff, surface

ASHLAR = replace(town.ROCK, relief=2.2, contrast=1.0)
MARBLE = Stuff("Rock030", .8, relief=.25, contrast=.55, gloss=.62, hue=.3)
GILT = Stuff("Metal023", .8, relief=1.2, contrast=.7, gloss=.55, hue=.3)
OAK = Stuff("Wood067", .8, relief=1.8, contrast=1.0, gloss=.25, hue=.3)
CARPET = Stuff("Fabric030", .8, relief=1.8, contrast=1.0, gloss=.04, hue=.3)
TURF = {"corner": 10.0, "ragged": 6.0, "bevel": 9.0, "gap": 3.0, "lift": 11.0, "keep": .55, "hewn": 6.0}
#: Each page's blocks, the ones cut by its edge going on past it.
SQUARE = (*row(12, 104, 38, 72), *row(-22, 104, 72, 128), *row(14, 83, 0, 38), *row(83, 150, 0, 38), *row(106, 150, 38, 124), *row(-10, 12, 0, 38))
RUSSET = (*row(-10, 74, 61, 116), *row(-10, 74, 29, 61), *row(-10, 54, 116, 157), *row(54, 126, 116, 152), *row(76, 126, 24, 116))
UNDER = (*row(78, 190, 61, 117), *row(78, 100, 117, 189), *row(100, 190, 28, 61), *row(100, 170, 117, 156), *row(170, 240, 117, 153), *row(192, 240, 25, 117), *row(243, 262, 0, 22, 92, 128))
#: The gilded frieze's moldings, from its top: rail, sides of the pierced panel, sill and foot.
LIPS, POSTS, SILL = row(1, 6, -5, 133), (Piece(-5, 6, 11, 46), Piece(117, 6, 133, 46)), (*row(44, 48, -5, 133), *row(57, 62, -5, 133))


def lower(pieces, by):
    """`pieces` further down a page."""
    return tuple(Piece(one.left, one.top + by, one.right, one.bottom + by) for one in pieces)


def briars():
    """The panel's vine: one long stem swinging from end to end, rings of thinner shoots, buds and leaves in them."""
    mold = Mold(128, 64)
    foliage(mold, (9, 9, 119, 55), 8, 46, 64, 7, .22)
    for line in (((9, 9), (18, 8), (25, 15), (24, 30), (19, 42), (24, 54), (36, 54)), ((27, 16), (34, 8), (44, 9), (47, 17)), ((34, 27), (42, 42), (54, 54), (68, 54), (78, 40), (86, 22), (100, 9), (113, 8), (120, 20), (116, 32), (104, 34), (98, 27)),
                 ((56, 13), (57, 26), (68, 33), (80, 28), (84, 16), (76, 8)), ((96, 30), (92, 44), (84, 54)), ((120, 36), (120, 50), (108, 56), (98, 50), (100, 42)), ((60, 40), (66, 46), (74, 42))):
        mold.strand(line, 1.6, 1.4)
    for x, y in ((15, 18), (40, 17), (69, 20), (104, 20), (108, 46), (31, 45), (12, 48), (56, 46), (88, 46)):
        mold.scroll(x, y, 7.0, 1 if x % 2 else -1, 40 * x, 1.2, 1.0, leaves=5)
    return mold


def garland():
    """The green stone border: a stem waving under a narrow rail, a flower or a pair of leaves in every bend."""
    mold = Mold(128, 32)
    mold.strand([(-6 + 4 * i, 16 + 9.5 * np.sin(i * 4 * 2 * np.pi / 64)) for i in range(36)], 1.2, 1.1)
    for number, x in enumerate((8, 40, 72, 104)):
        for shift, y, way in ((0, 9.5, 1), (16, 22.5, -1)):
            mold.scroll(x + shift + 8, y, 5.0, way, 90 * number, 1.1, 1.1, leaves=5)
            for turn in (20, 90, 160):
                mold.leaf(x + shift + 16 * (way < 0) - 2, 16 + 3 * way, turn * way, 8, 2.0, 1.6)
    for y in (2.2, 29.8):
        mold.strand([(-6, y), (40, y), (90, y), (134, y)], 1.4, 1.0)
    return mold


def rosette():
    """The carved roundel: a ring round three turning scrolls that hold open rings, acanthus leaves breaking from them."""
    mold, turn = Mold(128, 128), np.linspace(0, 2 * np.pi, 49)
    for radius, wide in ((56, 1.8), (52, 1.0)):
        mold.strand(np.column_stack([64 + radius * np.cos(turn), 64 + radius * np.sin(turn)]), wide, 1.1)
    for x, y, radius in ((63, 66, 14), (66, 19, 9), (19, 54, 9), (103, 52, 8), (74, 108, 8), (36, 98, 8), (104, 84, 8)):
        mold.strand(np.column_stack([x + radius * np.cos(turn), y + radius * np.sin(turn)]), .22 * radius, 1.2)
    for line in (((77, 66), (80, 50), (74, 36), (62, 30), (58, 22)), ((50, 60), (40, 50), (30, 48), (27, 56)), ((66, 80), (56, 88), (44, 90), (40, 104)), ((78, 74), (90, 78), (98, 78)), ((74, 80), (84, 92), (80, 102)),
                 ((76, 24), (92, 30), (98, 45)), ((26, 62), (24, 78), (30, 91)), ((110, 57), (113, 68), (108, 77)), ((44, 104), (56, 113), (67, 112)), ((82, 104), (94, 100), (102, 91)), ((58, 17), (42, 22), (25, 46))):
        mold.strand(line, np.linspace(3.2, 1.9, len(line)), 1.2)
        for (x, y), (then, down) in zip(line, line[1:]):
            way = np.degrees(np.arctan2(down - y, then - x))
            for side in (-55, 55):
                mold.leaf((x + then) / 2, (y + down) / 2, way + side, 11, 3.4, 2.4)
    return mold


BRIARS, GARLAND, ROSETTE = briars(), garland(), rosette()


def gilded(page):
    """The gilded frieze: bright leafwork over a shadowed ground between plain moldings."""
    top = 16 if page == "181_0" else 0
    lips = Set(lower((*LIPS, *POSTS, *SILL), top), GILT, paint=(150, 92, 26), **town.FLUSH)
    ground = Set(lower((Piece(11, 6, 117, 46), Piece(-5, 48, 133, 57)), top), GILT, paint=(84, 46, 14), **{**town.FLUSH, "lift": 1.0})
    stones = [Set(UNDER, ASHLAR, **TURF), Set(row(-3, 13, -20, 150), ASHLAR, **TURF)] if top else []
    skin, leaves = composed(page, [*stones, ground, lips], town.MORTAR, blur=6.0), gilding.pierced_gold((320, 848))
    window = np.s_[8 * (top + 6):8 * (top + 46), 88:936]
    skin.color[window], skin.height[window], skin.gloss[window] = np.clip(1.25 * leaves.color, 0, 1), 1.6 * leaves.height, leaves.gloss
    return skin


def ashlar(page, blocks):
    """A wall of hewn blocks."""
    return composed(page, [Set(blocks, ASHLAR, **TURF)], town.MORTAR, blur=6.0)


def worked(page, mold, paint, pale):
    """A sculpted panel of one stone."""
    size = (mold.high.shape[1] // 4 * 8, mold.high.shape[0] // 4 * 8)
    ground = material(ASHLAR, paint, 3, max(size))
    skin = replace(ground, color=ground.color[:size[1], :size[0]], height=ground.height[:size[1], :size[0]], gloss=ground.gloss[:size[1], :size[0]])
    return molded(skin, mold, pale, .9, 1.2)


SKINS = {**{page: partial(ashlar, page, SQUARE) for page in ("182_1", "181_4")}, "180_4": partial(ashlar, "180_4", RUSSET), "180_0": town.SKINS["180_0"], "180_3": town.SKINS["180_3"],
         **{page: partial(gilded, page) for page in ("181_0", "182_2")}, "182_4": partial(surface, "182_4", MARBLE, blur=.8, joints=1.5, sharp=2.0),
         "182_0": partial(worked, "182_0", ROSETTE, (52, 74, 56), (176, 190, 172)), "182_7": partial(worked, "182_7", BRIARS, (54, 36, 26), (176, 140, 122)),
         "51_4": partial(worked, "51_4", GARLAND, (52, 92, 76), (142, 172, 154)), **{page: partial(surface, page, CARPET, blur=.5) for page in ("51_5", "51_6")},
         "50_0": partial(surface, "50_0", replace(OAK, turn=90.0), blur=2.5, joints=1.0), "133_0": town.SKINS["133_0"], "133_6": town.SKINS["133_6"], "16_7": town.SKINS["16_7"],
         **{page: partial(surface, page, OAK, blur=2.0) for page in ("182_5", "182_6")}, "torn": partial(material, OAK, (134, 78, 40), 5)}
FRIEZE = ((LIPS, 4.0), (POSTS, 2.5), (SILL, 3.5))
FITTINGS = {**{page: town.FITTINGS[page] for page in ("133_0", "133_6", "16_7", "180_3")}, "182_2": Fitting(0.0, FRIEZE),
            "181_0": Fitting(0.0, tuple((lower(pieces, 16), height) for pieces, height in FRIEZE))}
