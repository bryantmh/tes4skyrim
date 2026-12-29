"""The harbor town's texture pages: where the source paints each stone, board and tile, and what each is made of."""
from functools import partial

import numpy as np

from building import Fitting
from compose import Bar, Cut, Piece, Set, column, composed, row, strap, stud
from ornament import medallion, wreath
from scans import Stuff, pattern, surface
from skins import Skin

ROCK = Stuff("Rock030", relief=1.6, contrast=.8)
SANDSTONE = Stuff("Rock051", relief=1.2, contrast=.6)
PLASTER = Stuff("Plaster003", relief=2.4, contrast=2.0)
PEELING = Stuff("PaintedPlaster006", relief=2.6, contrast=1.0, hue=.15)
GRANITE = Stuff("Granite001A", relief=1.6, contrast=.55, hue=.1)
MORTAR = Stuff("Concrete034", relief=1.5)
CLAY = Stuff("Concrete034", relief=1.6, contrast=2.2, gloss=.16)
WOOD = Stuff("Wood062", relief=1.6, contrast=1.15, gloss=.2)
DARK_WOOD = Stuff("Wood067", relief=1.5, contrast=.75, gloss=.22, hue=.15)
SHINGLE = Stuff("Wood062", relief=1.8, contrast=1.0, gloss=.2, hue=.2)
IRON = Stuff("Metal023", size=.7, relief=1.6, contrast=.75, gloss=.6, hue=.45)
GLASS = Stuff("Metal023", relief=.15, contrast=.45, gloss=.85, hue=.1)
CLOTH = Stuff("Fabric030", relief=.8, contrast=.8, gloss=.06)

BOARD = {"lift": 9.0, "corner": 3.0, "bevel": 5.0, "ragged": 1.5, "gap": 2.0, "keep": .8}
TILE = {"lift": 8.0, "corner": 5.0, "bevel": 6.0, "ragged": 2.0, "gap": 5.0, "vary": .06}
FLUSH = {"lift": 5.0, "corner": 3.0, "bevel": 4.0, "ragged": 2.0, "gap": 0.0, "joined": True}


def iron(*pieces, lift=16.0, bevel=5.0, paint=(50, 47, 45)):
    """Straps, plates and bolts."""
    return Set(pieces, IRON, lift=lift, corner=2.0, bevel=bevel, ragged=1.2, gap=0.0, vary=.08, paint=paint, forged=1.0)


def nails(radius, *spots):
    """Round iron nail heads at (x, y) `spots`."""
    return iron(*(stud(x, y, radius) for x, y in spots), lift=22.0, bevel=radius * 7)


#: Stones of 131_0 and 131_2, which paint one wall in two colors.
BLOCKS = (*row(0, 27, 2, 69), *row(27, 74, 2, 69), *row(74, 99, 2, 45), *row(74, 128, 45, 69), *row(99, 128, 2, 18, 45),
          *row(6, 78, 69, 130), *row(78, 134, 69, 130))
#: The corner stones the plaster of 130_0 leaves bare, left and right, and the course under it.
CORNERS = (*column(0, 68, 2, 38), *column(187, 256, 2, 38), *row(38, 58, 0, 15, 50), *row(38, 58, 207, 256), *row(58, 79, 0, 42),
           *row(58, 79, 214, 256), *row(79, 102, 0, 15, 64), *row(79, 102, 238, 256), *row(102, 134, 0, 14, 42),
           *row(102, 134, 240, 256), *row(134, 147, 0, 28), *row(134, 147, 234, 256), *row(147, 173, 0, 31),
           *row(147, 173, 226, 256), *row(173, 193, 0, 23), *row(173, 193, 242, 256), *row(193, 214, 0, 21),
           *row(193, 214, 238, 256), *row(214, 233, 0, 24), *row(214, 233, 233, 256), *row(233, 249, 0, 47),
           *row(233, 249, 222, 256), *row(249, 258, 0, 47, 96, 140, 205, 256))
#: Tall wall stones shared by 180_0 and 90_0 under a cap course.
TALL = (*row(13, 68, 61, 118), *row(13, 97, 118, 189), *row(68, 187, 61, 116), *row(97, 187, 28, 61), *row(97, 167, 116, 156),
        *row(167, 239, 116, 152), *row(187, 239, 24, 116))
#: The same stones lying on their side, as 90_1 and 90_2 paint them red, and the tan course above them.
LAID = (*(Piece(256 - one.bottom, one.left, 256 - one.top, one.right) for one in TALL), Piece(0, -5, 17, 133))
LAID_CAP = (Piece(245, -5, 256, 133),)
#: The stones of 90_2, one cut in two where its paint ends; where the red is left; the bare ones' color.
FLAKED = (*LAID[:3], Piece(69, 28, 118, 61), *LAID[4:], Piece(118, 28, 159, 61))
RED_LEFT = (Piece(0, 0, 17, 61), Piece(17, 0, 89, 24), Piece(89, 0, 159, 28), Piece(69, 28, 118, 61), Piece(159, 0, 244, 61),
            Piece(188, 61, 244, 118))
BARE = (90, 69, 43)
SHINGLES = (*row(-3, 18, 41, 67, 92, 112, 169), *row(21, 50, 6, 20, 33.5, 51, 77.5, 94, 110.5, 134),
            *row(54, 89, 5, 29.5, 47, 71, 101.5, 133), *row(93, 123, 7, 33, 64, 90, 111, 135))
ROOF_TILES = tuple(piece for top, bottom in ((5, 31), (31, 57), (57, 85), (85, 112), (112, 133))
                   for piece in row(top, bottom, 6.4, 25.6, 44, 64, 84, 102, 121.6, 134.4))
#: The parts of the windows and doors, which the model builds as well.
PANE_BARS = (*column(28.8, 33.4, 3, 61), *row(30.4, 34.6, 3, 61))
PANE_FRAME = (*row(-1, 4.6, -1, 65), *row(59, 65, -1, 65), *column(-1, 4.6, 4, 60), *column(59, 65, 4, 60))
LIT_BAR = column(14.6, 17.4, -1, 65)
LIT_FRAME = (*row(-7, 6.5, -5, 37), *row(30, 36.5, -5, 37), *row(57.5, 71, -5, 37))
#: The six-sided window of the mages' guild: its frame, and its mullion and crossbar.
HEX = ((1.5, 33), (54, 3), (106.5, 33), (106.5, 91), (54, 117), (1.5, 91))
HEX_FRAME = tuple(Bar(*one, *two, 6.5) for one, two in zip(HEX, HEX[1:] + HEX[:1]))
HEX_BARS = (Piece(51, 5, 57, 116), Piece(4, 59, 104, 64))
BARN_PLANKS = row(-5, 133, 0, 12, 32, 48, 64, 80, 96, 116, 128)
BARN_BRACES = (Bar(3, 104, 58, 20, 11), Bar(125, 104, 70, 20, 11))
BARN_BATTENS = (*row(8, 22, -5, 133), *row(107, 121, -5, 133))
BARN_STRAPS = (*(strap(-2, top, 33, top + 9, -5) for top in (11, 111)), *(strap(95, top, 130, top + 9, 5) for top in (11, 111)),
               Piece(53, 67.5, 75, 75.5))
BARN_PINS = (*row(12, 15.6, -2, 31), *row(12, 15.6, 97, 130), *row(112, 115.6, -2, 31), *row(112, 115.6, 97, 130))
BARN_RINGS = (stud(58, 64.5, 4.6), stud(70, 64.5, 4.6))
BARN_NAILS = ((41, 15), (51, 15), (60, 15), (68, 15), (77, 15), (87, 15), (43, 115), (56, 115), (72, 115), (85, 115),
              (55, 25), (73, 25), (40, 49), (88, 49), (22, 80), (106, 80), (7, 101), (121, 101))
DOOR_PLANKS = row(-5, 261, 0, 20, 42, 64, 86, 107, 128)
DOOR_BATTENS = (*row(13, 32, -5, 133), *row(126, 146, -5, 133), *row(214, 234, -5, 133))
DOOR_STRAPS = tuple(strap(75, top, 130, top + 13, 6) for top in (17, 128, 216))
DOOR_BOLT, DOOR_STAPLES = (Piece(-3, 132.5, 50, 137.5),), (Piece(4.5, 124, 12.5, 146), Piece(29, 124, 37, 146))
DOOR_NAILS = tuple((x, y) for y in (23.5, 134.5, 222.5) for x in (84, 98, 110, 122))
PANEL_RED, PANEL_ORANGE = (92, 40, 32), (170, 92, 56)
#: The painted panels' borders and fields.
PANELS = {
    "95_0": ((Piece(6, 32, 252, 124), Piece(32, 6, 96, 90), Piece(162, 6, 226, 90)),
             (Piece(12, 38, 243, 117), Piece(38, 12, 90, 80), Piece(168, 12, 218, 80))),
    "96_0": ((Piece(6, 8, 260, 56),), (Piece(12, 13, 260, 51),)),
    "96_1": ((Cut(((-9, 6), (137, 6), (137, 31), (89, 61), (39, 61), (-9, 31))), Piece(39, 50, 89, 70)),
             (Cut(((-9, 11), (137, 11), (137, 25), (84, 58), (44, 58), (-9, 25))), Piece(44, 48, 84, 70))),
    "96_2": ((Piece(-20, 4, 60, 28),), (Piece(-20, 10, 60, 23),)),
    "97_1": ((Piece(-20, 8, 150, 56),), (Piece(-20, 13, 150, 51),)),
    "97_2": ((Piece(20, 22, 45, 54), Piece(82, 22, 109, 54)), (Piece(25, 28, 39, 47), Piece(88, 28, 102, 47))),
    "97_3": ((Piece(9, 21, 60, 80),), (Piece(14, 27, 54, 80),)),
    "97_4": ((Piece(8, -20, 59, 90),), (Piece(13, -20, 53, 90),))}
#: The framed stone set in the middle of 95_0.
KEYSTONE = (Piece(97, 4, 161, 65), Piece(108, 12, 150, 54))
FRIEZE = {"130_1": (*row(-3, 30.5, 0, 32, 64, 96, 128), *row(226, 259, 0, 32, 64, 96, 128)), "130_2": row(193, 256, 0, 64, 128), "95_1": (*column(0, 25, 0, 32, 64, 96, 128), Piece(184, 29, 248, 95)),
          "95_2": column(0, 64, 0, 64, 128)}
SILLS = {"130_3": (Piece(-20, 225, 150, 257),), "130_4": (Piece(-20, 229, 150, 259),),
         "185_0": (Piece(-20, 236, 150, 257),)}
RED_STONES = (*row(-3, 73, 28, 61, 115), *row(73, 125, 25, 114), *row(-3, 51, 115, 156), *row(51, 125, 114, 153))
WALL_STONES = (*TALL, *row(239, 267, -5, 133))
#: {page: Fitting}: what the model builds from these pages, in world units.
FITTINGS = {
    "133_0": Fitting(5.0, ((PANE_BARS, 3.0), (PANE_FRAME, 7.0))),
    "151_0": Fitting(5.0, ((LIT_BAR, 3.0), (LIT_FRAME, 6.0))),
    "133_6": Fitting(4.0, ((BARN_PLANKS, 1.2), (BARN_BRACES, 3.2), (BARN_BATTENS, 4.0), (BARN_STRAPS, 5.0),
                           (BARN_PINS, 7.0), (BARN_RINGS, 7.0),
                           (tuple(stud(x, y, 1.6) for x, y in BARN_NAILS), 5.2)), 1.0),
    "16_7": Fitting(4.0, ((DOOR_PLANKS, 1.2), (DOOR_BATTENS, 3.4), (DOOR_STRAPS, 4.4),
                          (DOOR_BOLT, 5.4), (DOOR_STAPLES, 6.6),
                          (tuple(stud(x, y, 2.6) for x, y in DOOR_NAILS), 5.6)), 1.0),
    "131_3": Fitting(9.0), "180_3": Fitting(4.0, ((HEX_BARS, 3.0), (HEX_FRAME, 6.0))), "130_0": Fitting(0.0, ((CORNERS, 3.0),), 1.2),
    **{page: Fitting(0.0, ((pieces, 3.0),), 1.4) for page, pieces in FRIEZE.items()},
    **{page: Fitting(0.0, ((pieces, 5.0),)) for page, pieces in SILLS.items()},
    **{page: Fitting(0.0, ((red, 2.2), (orange, 3.2))) for page, (red, orange) in PANELS.items()}}
FITTINGS["95_0"] = Fitting(0.0, (
    ((Piece(6, 32, 252, 124), Piece(32, 6, 96, 32), Piece(162, 6, 226, 32)), 2.2),
    ((Piece(12, 38, 243, 117), Piece(38, 12, 90, 38), Piece(168, 12, 218, 38)), 3.2), (KEYSTONE[:1], 5.0)))
FITTINGS["96_1"] = Fitting(0.0, (((PANELS["96_1"][0][0], Piece(39, 61, 89, 70)), 2.2),
                                 ((PANELS["96_1"][1][0], Piece(44, 58, 84, 70)), 3.2)))


def panel(stem, red, orange, emblems=(), extra=(), wraps=False, scale=8, **how):
    """A painted plaster panel: orange fields inside dark red borders on sandstone."""
    borders = [Set(red, GRANITE, paint=PANEL_RED, **FLUSH)] if red else []
    return composed(stem, [*borders, Set(orange, PLASTER, paint=PANEL_ORANGE, **{**FLUSH, "lift": 8.0}), *extra], SANDSTONE,
                    scale=scale, emblems=emblems, wraps=wraps, shadow=.3, **how)


def tiles(*pieces):
    """Clay frieze tiles."""
    return Set(pieces, GRANITE, **TILE)


def red_wall(stem, stones=LAID, stuff=ROCK, keep=.6, paint=None, **how):
    """A wall of red `stones` under its tan course; `paint` colors the stones instead of the source."""
    return composed(stem, [Set(stones, stuff, keep=keep, paint=paint, **how), Set(LAID_CAP, stuff, keep=keep, **how)], MORTAR)


def flaked(wall):
    """90_2: the red wall that `wall` paints, its paint gone from the stones the source shows bare.

    See: docs/commentary/assets_redguard_visual_overhaul.md#flaked-paint
    """
    red, bare = wall("90_1", FLAKED), wall("90_2", FLAKED, paint=BARE)
    left, scale = np.zeros(red.height.shape, bool), red.height.shape[1] // 256
    for piece in RED_LEFT:
        x0, y0, x1, y1 = (scale * side for side in piece.box())
        left[y0:y1, x0:x1] = True
    return Skin(np.where(left[..., None], red.color, bare.color), red.height, red.gloss)


def flagstones(stem):
    """A rubble wall over a timber sill."""
    return composed(stem, [Set(SILLS["185_0"], DARK_WOOD, **BOARD)],
                    Stuff("Bricks089", relief=8.0, contrast=1.2, hue=.1), inset=0.0)


SKINS = {
    "130_0": partial(composed, "130_0", [Set(CORNERS, ROCK, corner=16.0, ragged=8.0)], PLASTER, blur=16, inset=6, form=.45),
    "130_1": partial(composed, "130_1", [tiles(*FRIEZE["130_1"])], PEELING, form=.8,
                     emblems=tuple((wreath, x, y, 9) for x in (15.5, 48, 79.5, 111.5) for y in (15, 241))),
    "130_2": partial(composed, "130_2", [tiles(*FRIEZE["130_2"])], PEELING, form=.8,
                     emblems=((wreath, 32.5, 225, 15), (wreath, 96.5, 225, 15))),
    "130_3": partial(composed, "130_3", [Set(SILLS["130_3"], DARK_WOOD, **BOARD)], PEELING, blur=14, form=.6),
    "130_4": partial(composed, "130_4", [Set(SILLS["130_4"], WOOD, **BOARD)], PLASTER, blur=14, form=.45),
    "131_0": partial(composed, "131_0", [Set(BLOCKS, ROCK, keep=.45)], MORTAR),
    "131_2": partial(composed, "131_2", [Set(BLOCKS, ROCK, keep=.6)], MORTAR),
    "131_1": partial(surface, "131_1", SANDSTONE, form=.6),
    "131_3": partial(composed, "131_3", [Set((*row(-3, 3, -5, 37), *row(29, 35, -5, 37), *column(-3, 3, 3, 29),
                                              *column(29, 35, 3, 29)), ROCK, gap=3.0, corner=6.0, bevel=6.0, ragged=2.0)],
                     GLASS, scale=16, fill=(7, 6, 5), wraps=False),
    "132_0": partial(surface, "132_0", DARK_WOOD, blur=3.0),
    "132_1": partial(surface, "132_1", DARK_WOOD, blur=3.0),
    "132_2": partial(surface, "132_2", WOOD, blur=3.0),
    "133_0": partial(composed, "133_0", [Set(PANE_BARS, WOOD, **BOARD), Set(PANE_FRAME, WOOD, **{**BOARD, "lift": 14.0})],
                     GLASS, scale=16, shadow=.6, wraps=False, fill=(80, 80, 76)),
    "151_0": partial(composed, "151_0", [Set(LIT_BAR, DARK_WOOD, paint=(46, 20, 8), **BOARD),
                                         Set(LIT_FRAME, DARK_WOOD, paint=(78, 42, 12), **BOARD)],
                     GLASS, scale=16, blur=2.5, shadow=.35),
    "133_1": partial(composed, "133_1", [Set(ROOF_TILES, CLAY, lift=6.0, corner=9.0, bevel=5.0, ragged=4.0, gap=2.0, vary=.26, arch=16.0)],
                     MORTAR, bright=1.45, fill=(30, 14, 10)),
    "133_2": partial(composed, "133_2", [Set(SHINGLES, SHINGLE, grain=90, lift=8.0, corner=3.0, bevel=4.0, ragged=3.0, gap=3.0, vary=.16,
                                             keep=.7)], MORTAR, shadow=.6),
    "133_4": partial(surface, "133_4", CLOTH, blur=.4, form=.4),
    "133_6": partial(composed, "133_6", [
        Set(BARN_PLANKS, WOOD, **BOARD),
        Set(BARN_BRACES, WOOD, **{**BOARD, "lift": 16.0}),
        Set(BARN_BATTENS, WOOD, **{**BOARD, "lift": 20.0}),
        iron(*BARN_STRAPS, paint=(40, 38, 37)),
        iron(*BARN_PINS, lift=24.0, bevel=13.0, paint=(82, 80, 77)),
        nails(4.6, (58, 64.5), (70, 64.5)),
        nails(1.6, *BARN_NAILS)],
        MORTAR, fill=(24, 16, 10), wraps=False),
    "16_7": partial(composed, "16_7", [
        Set(DOOR_PLANKS, DARK_WOOD, **BOARD),
        Set(DOOR_BATTENS, DARK_WOOD, **{**BOARD, "lift": 16.0}),
        iron(*DOOR_STRAPS),
        iron(*DOOR_BOLT, lift=20.0, bevel=16.0, paint=(76, 74, 71)), iron(*DOOR_STAPLES, lift=24.0),
        nails(2.6, *DOOR_NAILS)], MORTAR, fill=(20, 9, 6), wraps=False),
    "138_3": partial(surface, "138_3", CLOTH, blur=.3, form=.3),
    "180_0": partial(composed, "180_0", [Set(WALL_STONES, ROCK, keep=.5)], MORTAR),
    "180_2": partial(composed, "180_2", [Set(RED_STONES, ROCK, keep=.5)], MORTAR),
    "180_3": partial(composed, "180_3", [Set(HEX_BARS, DARK_WOOD, paint=(70, 26, 20), **BOARD),
                                         Set(HEX_FRAME, DARK_WOOD, paint=(78, 32, 24), **{**BOARD, "lift": 14.0})],
                     Stuff("Metal023", relief=.15, contrast=.3, gloss=.85, hue=.1), blur=2.0, shadow=.5, wraps=False),
    "185_0": partial(flagstones, "185_0"),
    "302_59": partial(pattern, "302_59", Stuff("PavingStones138", size=2.0, relief=7.0, hue=.15), scale=16, dark=.65),
    "90_0": partial(composed, "90_0", [Set(WALL_STONES, ROCK, keep=.5)], MORTAR),
    "90_1": partial(red_wall, "90_1"),
    "90_2": partial(flaked, red_wall),
    "90_5": partial(surface, "90_5", ROCK, form=.4),
    "90_6": partial(composed, "90_6", [Set((*row(-6, 8, -5, 133), *row(117, 134, -5, 133), *column(-10, 9, 8, 104),
                                              *column(118, 137, 8, 104), Piece(22, 21, 105, 105)), ROCK)], MORTAR, fill=(16, 11, 11)),
    "90_8": partial(surface, "90_8", CLAY, form=1.2, blur=.4),
    "94_0": partial(surface, "94_0", SANDSTONE, form=1.4, blur=.4),
    "95_0": partial(panel, "95_0", *PANELS["95_0"], ((medallion, 49.7, 53.5, 22), (medallion, 208, 53.5, 22)),
                    [Set((Piece(90, 6, 170, 72),), PLASTER, paint=PANEL_RED, **FLUSH), Set(KEYSTONE[:1], SANDSTONE, **TILE),
                     Set((Piece(105, 10, 153, 57),), SANDSTONE, paint=(40, 34, 24), **{**FLUSH, "lift": 2.0}),
                     Set(KEYSTONE[1:], SANDSTONE, **TILE)]),
    "95_1": partial(composed, "95_1", [tiles(*FRIEZE["95_1"]),
                                       Set((Piece(246, -9, 264, 137),), PLASTER, paint=(122, 60, 42), **FLUSH)], PEELING, form=.8,
                    emblems=((wreath, 216, 62, 15),)),
    "95_2": partial(composed, "95_2", [tiles(*FRIEZE["95_2"]), Set((Piece(245, -9, 260, 137),), PLASTER,
                                                                             paint=PANEL_RED, **FLUSH)], PEELING, form=.8,
                    emblems=((wreath, 31.5, 33, 15), (wreath, 31.5, 97, 15))),
    "96_0": partial(panel, "96_0", *PANELS["96_0"], ((medallion, 24, 32, 11), (medallion, 102, 32, 12), (medallion, 194, 32, 12))),
    "96_1": partial(panel, "96_1", *PANELS["96_1"], ((medallion, 64, 32, 22),)),
    "96_2": partial(panel, "96_2", *PANELS["96_2"], wraps=True, scale=16),
    "97_0": partial(surface, "97_0", SANDSTONE, form=.5),
    "97_1": partial(panel, "97_1", *PANELS["97_1"], ((medallion, 101, 32, 13),), wraps=True),
    "97_2": partial(panel, "97_2", *PANELS["97_2"], wraps=True),
    "97_3": partial(panel, "97_3", *PANELS["97_3"]),
    "97_4": partial(panel, "97_4", *PANELS["97_4"], wraps=True),
    "97_5": partial(surface, "97_5", PEELING, form=1.6, blur=2.0),
    "325_0": partial(surface, "325_0", CLAY, form=1.4, blur=.5),
}
