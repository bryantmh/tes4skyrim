"""The palace halls' texture pages: tile meanders and friezes on plaster, marble and ashlar, leaded glass, slates and planks."""
from functools import partial
from runpy import run_path
from pathlib import Path

import numpy as np

from building import CLAY_TILES, Courses, Fitting
from compose import Piece, Set, column, composed, row
from relief import Layer, box, carved, every, less, oval, polygon, rim, star, stroke
from scans import Stuff, surface

TOWN = run_path(str(Path(__file__).resolve().parents[1] / "town/pages.py"))
PLASTER = Stuff("PaintedPlaster006", .5, relief=1.0, contrast=.55, hue=.12)
STONE = Stuff("Rock051", relief=1.6, contrast=.9, hue=.2)
TILE = Stuff("Concrete034", .6, relief=.8, contrast=.9, gloss=.5, hue=.25)
MARBLE = Stuff("Granite001A", relief=1.0, contrast=.7, gloss=.4, hue=.1)
ROCK, MORTAR, GLASS, WOOD, DARK_WOOD, BOARD = (TOWN[name] for name in ("ROCK", "MORTAR", "GLASS", "WOOD", "DARK_WOOD", "BOARD"))
SLATE = Stuff("Rock051", relief=1.4, contrast=.9, gloss=.25, hue=.15)
BLUE, GLOW, PEARL = (98, 88, 142), (206, 134, 82), (140, 122, 110)
VEINED = Stuff("Marble012", .6, relief=.7, contrast=.6, gloss=.35, hue=.2)
GRAY, OLIVE, BROWN, TAN, RUST = (104, 92, 78), (88, 80, 38), (86, 62, 36), (172, 118, 70), (88, 54, 40)


# ---------------------------------------------------------------------------
# The plaster walls' friezes and mosaics
# ---------------------------------------------------------------------------

def strip(top, bottom, start=-9, end=137):
    """A band across the page."""
    return box(start, top, end, bottom)


def patterned(top, bottom):
    """The gray frieze under a cornice: (its small crosses and lozenges, the band)."""
    middle, tall = (top + bottom) / 2, bottom - top
    marks = [mark for x in range(0, 129, 16) for mark in (stroke(2.0, (x + 1, top + .3 * tall), (x + 7, top + .3 * tall)), stroke(2.0, (x + 4, top + 2), (x + 4, middle)),
                                                         polygon((x + 12, middle - 3), (x + 15, middle + 1), (x + 12, middle + 5), (x + 9, middle + 1)))]
    return Layer(every(*marks), .1, TILE, OLIVE, lift=3.0, flat=True), Layer(strip(top, bottom), 2.0, STONE, GRAY, lift=7.0)


def teeth(top, bottom, step, wide):
    """A row of teeth hanging from `top`, one every `step`."""
    return every(*(polygon((x, top), (x + wide, top), (x + wide / 2, bottom)) for x in np.arange(-step, 128 + step, step)))


def darts(base, point, step=128 / 6):
    """A row of small triangles standing on the line `base`, a slanting leaf on each side of every one."""
    way = np.sign(point - base)
    marks = []
    for x in np.arange(-step / 2, 128 + step, step):
        marks += [polygon((x - 4.6, base), (x + 4.6, base), (x, base + 5 * way)), stroke(2.4, (x - 4.2, point), (x - 9, base + 2 * way)), stroke(2.4, (x + 4.2, point), (x + 9, base + 2 * way))]
    return every(*marks)


def lattice(step=128 / 3):
    """The interlace of the great frieze: pinched rings joined by bowed links."""
    marks = []
    for x in np.arange(-1, 4) * step + 6:
        for up in (1, -1):
            def at(*spots, up=up, x=x):
                return [(x + a, 184 + up * b) for a, b in spots]
            marks += [stroke(2.2, *at((-6, -20.5), (6, -20.5), (11, -16), (11, -9), (5, -7.5), (0, -3), (-5, -7.5), (-11, -9), (-11, -16), (-6, -20.5))),
                      stroke(2.0, *at((11, -10), (15, -10), (18, -14.6), (24.6, -14.6), (27.6, -10), (31.7, -10)))]
        marks += [stroke(2.0, (x - 11, 174), (x - 11, 194)), stroke(2.0, (x + 11, 174), (x + 11, 194))]
    return every(*marks)


def leaves(step=128 / 3):
    """The green sprays in the lattice's eyes."""
    spots = [(x + a, y) for x in np.arange(-1, 4) * step + 6 for a, y in ((-4, 171), (4, 170), (0, 174), (-4, 197), (4, 198), (0, 194), (17, 183), (21.4, 179), (25.6, 185), (21.4, 188))]
    return every(*(oval(x, y, 3.0, 2.0) for x, y in spots))


FRIEZE = (Layer(lattice(), 3.4, STONE, TAN, lift=8.0, dome=4.0, flat=True), Layer(every(darts(152, 160), darts(216, 208)), 3.0, STONE, TAN, lift=6.0, flat=True),
          Layer(leaves(), .1, TILE, OLIVE, lift=5.0, dome=5.0, flat=True), Layer(strip(161.6, 163.4), .1, STONE, TAN, lift=4.0, flat=True),
          Layer(strip(204.6, 206.4), .1, STONE, TAN, lift=4.0, flat=True), Layer(every(strip(144, 151), strip(217, 223.5)), 5.0, STONE, BROWN, lift=9.0, dome=4.0),
          Layer(strip(151, 217), 1.4, TILE, RUST, lift=4.0), *patterned(128, 144))
SKIRT = (Layer(strip(214, 222), 5.0, STONE, (138, 96, 62), lift=9.0, dome=4.0), Layer(teeth(222, 231, 128 / 15, 7.0), 2.4, STONE, (130, 90, 48), lift=6.0, flat=True),
         Layer(strip(222, 232), .6, STONE, (66, 44, 24), lift=-4.0), Layer(strip(244, 246), 2.4, STONE, (62, 44, 24), lift=-5.0, flat=True),
         Layer(strip(232, 265), 3.6, STONE, (120, 84, 50), lift=8.0, dome=3.0), Layer(strip(19.6, 22), 1.6, STONE, None, lift=6.0, dome=3.0), *patterned(-1, 16))
#: The blue meander: tall bands ending in stepped points, a crossbar and its stepped hook, and what lies between.
MEANDER = every(box(24, 12, 36, 182), box(92, 10, 100, 182), polygon((24, 180), (36, 176), (36, 172), (48, 172), (52, 176), (52, 184), (44, 195), (36, 195)), box(44, 154, 52, 180),
                polygon((72, 180), (80, 176), (84, 172), (92, 176), (100, 180), (100, 186), (91, 195), (83, 195), (72, 184)), box(72, 154, 84, 180), box(44, 152, 84, 163.6),
                box(60, 136, 71, 153), box(52, 140, 61, 147.6), box(48, 16, 60, 112), box(68, 12, 76, 112), polygon((48, 110), (76, 110), (76, 119), (66, 124), (62, 128), (58, 124), (50, 118)),
                box(35, 20, 49, 28), box(75, 20, 93, 28), polygon((24, 14), (24, 8), (28, 8), (36, 16)), polygon((92, 16), (100, 8), (100, 14)), polygon((48, 18), (56, 8), (60, 8), (60, 18)),
                polygon((68, 14), (68, 8), (72, 8), (76, 16)))
RIBS = every(box(28, 20, 32, 180), polygon((28, 178), (32, 178), (40, 185), (46, 176), (48, 177), (42, 189), (37, 189)), box(52, 20, 56, 112), polygon((53, 111), (57, 109), (70, 109), (71, 113), (69, 116), (56, 116)),
             box(64, 140, 68, 160), box(76, 160, 80, 181), polygon((77, 180), (80, 178), (87, 185), (93, 175), (96, 176), (90, 189), (84, 189)))
PANES = every(*(box(left, top, right, bottom) for left, right in ((37.5, 46.5), (80, 88)) for top, bottom in ((48, 76), (81, 111), (116, 144))), box(40.5, 32, 43.5, 44), box(80, 32, 88, 44))
STARS = every(*(less(polygon((x - 13, 234), (x - 7, 223), (x + 7, 223), (x + 13, 234), (x + 7, 243), (x - 7, 243)), polygon((x - 8, 234), (x - 4, 227), (x + 4, 227), (x + 8, 234), (x + 4, 239), (x - 4, 239)))
                for x in (0, 64, 128)), *(polygon((x - 9, 234), (x - 3, 229), (x, 222), (x + 3, 229), (x + 9, 234), (x + 3, 238), (x, 243), (x - 3, 238)) for x in (32, 96)), strip(232.4, 235.6))
EYES = every(*(polygon((x - 8, 234), (x - 4, 227), (x + 4, 227), (x + 8, 234), (x + 4, 239), (x - 4, 239)) for x in (0, 64, 128)))
MOSAIC = (Layer(RIBS, 3.4, TILE, GLOW, lift=6.0, dome=3.0, flat=True), Layer(MEANDER, 2.4, TILE, BLUE, lift=7.0, wear=.3), Layer(PANES, 1.4, TILE, PEARL, lift=5.0, flat=True),
          Layer(EYES, .1, TILE, PEARL, lift=3.0, flat=True), Layer(STARS, 2.0, TILE, BLUE, lift=6.0, wear=.3, flat=True),
          Layer(every(strip(216.4, 220), strip(244, 247.6)), 1.6, TILE, PEARL, lift=4.0, flat=True), Layer(every(strip(211.6, 216.4), strip(247.6, 258)), 3.0, TILE, BLUE, lift=8.0, wear=.3))
#: The eight-pointed star over the side wall: its rim, its field, four petals and five pearls.
MEDALLION = (Layer(rim(star(64, 40, 22), 4.6), 4.0, STONE, TAN, lift=8.0, dome=4.0), Layer(star(64, 40, 17), 1.2, TILE, RUST, lift=4.0),
             Layer(every(oval(53, 40, 8, 4.4), oval(75, 40, 8, 4.4), oval(64, 29, 4.4, 8), oval(64, 51, 4.4, 8)), 2.6, TILE, OLIVE, lift=6.0, dome=4.0),
             Layer(every(oval(64, 40, 4), *(oval(64 + a, 40 + b, 2.6) for a, b in ((-8, -8), (8, -8), (-8, 8), (8, 8)))), 3.2, TILE, PEARL, lift=7.0, dome=4.0))
#: {page: Layers} the model is cut to.
LAYERS = {"110_6": MEDALLION, "110_10": SKIRT, "110_11": FRIEZE, "110_13": MOSAIC}


def drawn(page, **how):
    """The texture of a frieze page."""
    return carved(page, PLASTER, LAYERS[page], None, 8, 6.0, **how)


# ---------------------------------------------------------------------------
# The great hall's stone and glass
# ---------------------------------------------------------------------------

ASHLAR = {"lift": 7.0, "corner": 5.0, "bevel": 6.0, "ragged": 2.0, "gap": 2.5, "vary": .07, "keep": .5}
SLAB = {"lift": 14.0, "corner": 2.0, "bevel": 5.0, "ragged": 1.0, "gap": 1.0, "vary": .06, "keep": .6}
CAME = {"lift": 7.0, "corner": .6, "bevel": 2.5, "ragged": .4, "gap": 0.0, "joined": True, "paint": (74, 72, 72)}


def footing(right):
    """The moldings under a wall `right` texels long: (cap course, sill, plinth)."""
    return row(0, 9, -9, right), row(9, 24, -9, right), row(24, 34, -9, right), row(146, 161, -9, right), row(223, 232, -9, right), row(232, 258, -9, right)


def rubble(right):
    """The dressed blocks under the windows, in three courses."""
    wide = right - 9
    return tuple(piece for (top, bottom), first in zip(((161, 180), (180, 201), (201, 223)), (43, 22, 43)) for piece in row(top, bottom, 0, *np.arange(first, wide - 9, 42.0), wide))


def bars(left, right, top, bottom, across, down, wide=1.8):
    """The leading of a window: its upright and level bars and its frame."""
    x, y = np.linspace(left, right, across + 1), np.linspace(top, bottom, down + 1)
    return (*(Piece(at - wide / 2, top, at + wide / 2, bottom) for at in x[1:-1]), *(Piece(left, at - wide / 2, right, at + wide / 2) for at in y[1:-1]))


def framing(left, right, top, bottom, wide=2.6):
    """The four stone edges round a window."""
    return Piece(left - wide, top - wide, right + wide, top), Piece(left - wide, bottom, right + wide, bottom + wide), Piece(left - wide, top, left, bottom), Piece(right, top, right + wide, bottom)


#: {page: its windows as (left, right, top, bottom, panes across, panes down)}.
WINDOWS = {"111_2": ((4.5, 123.5, 35.5, 145, 5, 6),), "111_3": ((5, 109, 35.5, 145, 5, 6), (148, 252, 35.5, 145, 5, 6)), "111_5": ((4.5, 123.5, 4.5, 123.5, 5, 6),)}
PIER = column(114, 143, 36, 52, 84, 115, 146)
QUOINS = column(-3, 35, 0, 32.6, 64.6, 96.6, 128)
COURSES = column(-9, 137, 0, 64, 128, 192, 256)
WALL = (*(piece for number, (top, bottom) in enumerate(zip((17, 43, 65, 87, 108, 130, 152, 173, 195), (43, 65, 87, 108, 130, 152, 173, 195, 223))) for piece in row(top, bottom, *np.arange(-32 + 21.3 * (number % 2), 180, 42.67))),)
DOOR, LIGHTS = Piece(25, 89, 103, 262), (Piece(37, 118, 58, 180), Piece(68, 118, 91, 180))
LEAVES = (Piece(26, 90, 63.4, 262), Piece(64.6, 90, 102, 262))
DOOR_FRAME = (Piece(20, 84, 25.6, 262), Piece(102.4, 84, 108, 262), Piece(20, 84, 108, 90))
PLANKS = row(9, 246, -3, 11, 31, 51, 69, 84, 98, 108, 131)
RAILS = (*row(-2, 10, -9, 137), *row(244, 258, -9, 137))


def glazed(stem, stone=()):
    """A page with leaded windows, set in what `stone` lists."""
    panes = WINDOWS[stem]
    return composed(stem, [*stone, Set(tuple(one for pane in panes for one in bars(*pane)), GLASS, **CAME), Set(tuple(one for pane in panes for one in framing(*pane[:4])), MARBLE, paint=(82, 80, 80), **SLAB)],
                    GLASS, blur=2.5, inset=3.0, shadow=.3)


def hall(stem, right):
    """The great hall's side: marble moldings, a glazed screen, a dark sill and blocks below."""
    top, middle, under, sill, cap, foot = footing(right)
    return glazed(stem, [Set((*top, *middle, *under, *cap, *foot), MARBLE, **SLAB), Set(sill, MARBLE, paint=(70, 52, 46), **SLAB), Set(rubble(right), ROCK, **ASHLAR), *([Set(PIER, STONE, **ASHLAR)] if right > 200 else [])])


def screen():
    """The doorway: two oak leaves with lights in them, in a wall of small leaded panes."""
    grid = (*bars(0, 128, 0, 84, 13, 9, 1.4), *bars(0, 22, 89, 256, 2, 16, 1.4), *bars(106, 128, 89, 256, 2, 16, 1.4))
    lights = tuple(one for spot in LIGHTS for one in bars(spot.left, spot.right, spot.top, spot.bottom, 2, 5, 1.6))
    casings = tuple(one for spot in LIGHTS for one in framing(spot.left, spot.right, spot.top, spot.bottom, 2.4))
    return composed("111_8", [Set(grid, GLASS, **CAME), Set((Piece(-9, 83, 137, 87),), MARBLE, **SLAB), Set(LEAVES, WOOD, **{**BOARD, "lift": 7.0}), Set(LIGHTS, GLASS, paint=(112, 122, 150), lift=-3.0, corner=.5, bevel=2.0, ragged=.2),
                              Set(lights, GLASS, **CAME), Set(casings, WOOD, paint=(74, 52, 30), **{**BOARD, "lift": 10.0}), Set(DOOR_FRAME, WOOD, paint=(96, 68, 40), **{**BOARD, "lift": 13.0})],
                    GLASS, blur=2.0, inset=3.0, shadow=.3)


def from_doors(page):
    """A page the palace doors draw as well."""
    return run_path(str(Path(__file__).resolve().parents[1] / "palace_doors/pages.py"))["SKINS"][page]()


SLATES = tuple(piece for number, (top, bottom) in enumerate(((-3, 21), (21, 46), (46, 71), (71, 96), (96, 121), (121, 146)))
               for piece in row(top, bottom, *(np.array(((0, 9, 21, 38, 50, 67, 79, 94, 108, 119), (4, 14, 26, 40, 58, 69, 86, 97, 111, 123), (0, 11, 28, 42, 53, 65, 82, 93, 107, 120))[number % 3 if number < 5 else 0])),
                                *((128,) if number % 3 != 1 or number == 5 else (132,))))
SKINS = {"110_7": partial(surface, "110_7", PLASTER, scale=16, blur=6.0, form=.3), "110_12": partial(surface, "110_12", PLASTER, blur=8.0, form=.15), **{page: partial(drawn, page) for page in ("110_10", "110_11")},
         "110_13": partial(drawn, "110_13", form=.8), "slab": partial(surface, "111_0", VEINED, blur=1.2), "110_6": partial(drawn, "110_6"), "110_8": partial(surface, "110_8", PLASTER, scale=32, blur=2.0),
         "131_0": TOWN["SKINS"]["131_0"], "131_2": TOWN["SKINS"]["131_2"],
         "111_0": partial(composed, "111_0", [Set(COURSES, STONE, **{**ASHLAR, "paint": (152, 128, 108)})], MORTAR), "111_4": partial(composed, "111_4", [Set(QUOINS, STONE, **ASHLAR)], MORTAR, scale=16),
         "111_2": partial(hall, "111_2", 137), "111_3": partial(hall, "111_3", 265), "111_5": partial(glazed, "111_5"), "111_8": screen,
         "111_6": partial(composed, "111_6", [Set(SLATES, SLATE, lift=7.0, corner=2.0, bevel=3.0, ragged=2.4, gap=2.0, vary=.14, keep=.7)], MORTAR, shadow=.7, fill=(24, 25, 34)),
         "111_7": partial(composed, "111_7", [Set((*row(0, 16, -9, 137),), STONE, paint=(120, 92, 44), **SLAB), Set(WALL, ROCK, **ASHLAR), Set((*row(223, 232, -9, 137), *row(232, 258, -9, 137)), MARBLE, **SLAB)], MORTAR),
         "127_0": partial(composed, "127_0", [Set(PLANKS, WOOD, **BOARD), Set(RAILS, WOOD, **{**BOARD, "lift": 14.0}), TOWN["nails"](2.4, (3, 4), (125, 4), (3, 250), (125, 250))], MORTAR, fill=(20, 15, 8)),
         "127_3": partial(surface, "127_3", DARK_WOOD, scale=32, blur=2.0), "133_1": TOWN["SKINS"]["133_1"], "133_6": TOWN["SKINS"]["133_6"], "16_7": TOWN["SKINS"]["16_7"],
         "112_0": partial(from_doors, "112_0"), "110_9": partial(from_doors, "110_9")}
MOLDED = tuple((pieces, high) for pieces, high in zip(((0, 9), (9, 24), (24, 34), (146, 161), (223, 232), (232, 258)), (6.0, 4.4, 2.6, 7.0, 4.0, 6.0)))
#: {page: Fitting}: what the model builds from these pages, in world units.
FITTINGS = {page: TOWN["FITTINGS"][page] for page in ("131_0", "131_2", "133_6", "16_7") if page in TOWN["FITTINGS"]} | {
    **{page: Fitting(parts=(*((row(*span, -20, 300), high) for span, high in MOLDED), (rubble(right), 2.4), *(((PIER, 2.6),) if right > 200 else ()),
                            *((bars(*pane), .7) for pane in WINDOWS[page]), *((framing(*pane[:4]), 2.6) for pane in WINDOWS[page])), gap=1.0,
                     holes=((tuple(Piece(pane[0], pane[2], pane[1], pane[3]) for pane in WINDOWS[page]), 5.0),)) for page, right in (("111_2", 137), ("111_3", 265))},
    "111_5": Fitting(parts=((bars(*WINDOWS["111_5"][0]), .7), (framing(*WINDOWS["111_5"][0][:4]), 3.0)), holes=(((Piece(4.5, 4.5, 123.5, 123.5),), 5.0),)),
    "111_0": Fitting(parts=((COURSES, 2.4),), gap=1.6), "111_4": Fitting(parts=((QUOINS, 2.4),), gap=1.4),
    "111_7": Fitting(parts=((row(0, 16, -20, 150), 4.0), (WALL, 2.4), (row(223, 232, -20, 150), 4.0), (row(232, 258, -20, 150), 6.0)), gap=1.4),
    "111_8": Fitting(parts=((DOOR_FRAME, 4.0), ((Piece(-20, 83, 150, 87),), 2.0)), holes=(((DOOR,), 6.0), (LIGHTS, 2.0))),
    "127_0": Fitting(2.0, ((PLANKS, 1.6), (RAILS, 4.6)), 1.0),
    "112_0": Fitting(2.0, ((row(16, 260, -3, 11, 29, 47, 65, 83, 96, 112, 131), 1.6), (row(-4, 15, -9, 137), 4.6)), 1.0)}
ROOFS = {"133_1": CLAY_TILES, "111_6": Courses((.164, .359, .555, .75, .945), (), 6.0)}
