"""The observatory engines' plates: red enamel in copper frames, gilded casings, steel armor, the star map and the zodiac."""
from functools import partial

import numpy as np

from orrery.pages import COPPER, GOLD, PANELS, SHADOW, frames, lines, plate, sunk
from overhaul_build import source_image
from relief import Layer, box, carved, every, less, moved, oval, polygon, rim, stroke, traced, within
from scans import Stuff, smooth_colors
from skins import Skin, enlarge, noise, source_pixels

ENAMEL = Stuff("PaintedMetal004", relief=1.8, contrast=.7, gloss=.45, hue=.25)
STEEL = Stuff("Metal023", relief=1.6, contrast=.8, gloss=.5, hue=.3)
GILT, WARM, BAND, BLACKED = (184, 124, 40), (134, 70, 26), (44, 10, 6), (26, 18, 12)


# ---------------------------------------------------------------------------
# Red and gilded casings
# ---------------------------------------------------------------------------

#: The head of every red plate: a copper bar between two gilded ends.
HEAD = (plate(3.4, box(-9, -9, 26, 12), box(102, -9, 137, 12), color=GILT, dome=6.0), plate(2.2, box(-9, -9, 137, 12), color=WARM), sunk(1.6, box(-9, 12, 137, 15), color=SHADOW))
FOOT = (plate(2.6, box(-9, -9, 18, 25), box(110, -9, 137, 25), color=GILT, dome=6.0), sunk(1.4, box(18, -9, 110, 25), color=(62, 34, 20)))


def red_plate(bottom=128):
    """A red plate: its head, the copper frame round its field, and three dark bands across it."""
    field = box(10, 17, 117, bottom - 5)
    return (*HEAD, sunk(1.8, *(within(box(-9, top, 137, low), field) for top, low in ((42, 49), (67, 75), (95, 104))), color=BAND),
            plate(2.0, rim(box(3, 40, 125, bottom + 3), 3.0), color=(150, 74, 28)), plate(1.2, less(box(-9, 15, 137, bottom + 9), field), color=(104, 40, 18)))


def moved_layers(layers, right, down, inside=None):
    """`layers` drawn elsewhere on a page, cut to the shape `inside`."""
    out = []
    for layer in layers:
        shape = moved(layer.shape, right, down)
        out.append(Layer(within(shape, inside) if inside else shape, layer.height, layer.stuff, layer.color, layer.lift, layer.dome, layer.flat, layer.wear, layer.fade))
    return tuple(out)


def small_panel(right, down):
    """The little panel of slots, three lenses and a gauge that the great red plate repeats round its eye."""
    slots = [box(right + a, down + 5, right + b, down + 27) for a, b in ((4, 7), (10, 14), (18, 20))]
    return (sunk(3, *slots, box(right + 30, down + 18, right + 50, down + 22), color=BLACKED), plate(1.8, rim(box(right + 1, down + 1, right + 62, down + 30), 1.8), color=WARM),
            plate(2.4, *(oval(right + x, down + 9, 3.0) for x in (32, 41, 50)), color=(40, 30, 30), dome=10.0))


#: The middle column of the red enameled posts: six vents and two pairs of gauges in a copper strip.
COLUMN = (sunk(2.4, *(box(x, y, x + 4, y + 15) for x in (39, 46, 53, 60) for y in (3, 24, 45, 67, 88, 109)), *(box(76, y, 86, y + tall) for y, tall in ((8, 9), (26, 25), (72, 9), (90, 25))), color=BLACKED),
          plate(2.4, *(rim(box(72, y, 96, y + 60), 2.0) for y in (2, 66)), color=(176, 100, 40)), plate(1.4, box(36, -9, 98, 137), color=(128, 58, 24)))
EYE = (62.5, 75)
#: The furnace door's three slots, and the frame round each: (left, top, right, bottom).
SLOTS = ((26.5, 34.5, 37.5, 102), (57.5, 34.5, 69.5, 102), (89.5, 34.5, 102.5, 102))
FRAMES = ((16, 21, 48, 112), (48, 21, 80, 112), (80, 21, 112, 112))
HEXAGON = polygon((56, -1), (112, 32), (112, 98), (56, 133), (0, 98), (0, 32))


# ---------------------------------------------------------------------------
# Steel
# ---------------------------------------------------------------------------

def steel(height, *shapes, color=(112, 118, 138), dome=0.0):
    """Steel plates riveted on, or hollows when `height` is below zero."""
    return Layer(every(*shapes), height, STEEL, color, lift=7.0, dome=dome, wear=.2)


def silvered(page):
    """A gilded panel of the orrery's kind, in steel."""
    return tuple(Layer(one.shape, one.height, STEEL, (44, 48, 60) if one.height < 0 else (118, 124, 144), one.lift, one.dome, one.flat, .2, one.fade) for one in PANELS[page])


ARMOR = (steel(-4, box(7, 97, 36, 122), color=BLACKED), plate(3, rim(box(4, 60, 78, 123), 3.0), color=(120, 84, 30)), sunk(2, *(box(43 + 9 * i, 66, 48 + 9 * i, 88) for i in range(4)), color=BLACKED),
         plate(3, box(5, 38, 41, 43), box(46, 38, 78, 43), color=GILT), steel(3, stroke(3.5, (2, 50), (88, 50), (88, 122))), steel(3.4, polygon((133, 43), (156, 48), (124, 128), (102, 120)), dome=8.0),
         steel(-2, polygon((116, 101), (126, 98), (118, 118), (109, 114)), color=(54, 58, 72)), steel(2, rim(polygon((92, 62), (118, 46), (124, 54), (98, 116), (90, 112)), 2.4), rim(polygon((146, 96), (160, 56), (174, 72), (176, 112), (140, 120)), 2.4)))
LEG = (plate(4, rim(oval(29, 49, 25), 5.0), color=(168, 112, 44), dome=8.0), sunk(2.5, polygon((22, 60), (40, 50), (42, 62), (32, 66)), color=BLACKED), plate(2, rim(oval(29, 49, 14), 2.4), color=(150, 96, 36)),
       steel(-2.5, polygon((25, 95), (45, 95), (47, 128), (32, 132)), polygon((34, 172), (58, 166), (64, 192), (46, 196)), color=(24, 26, 32)), steel(2.5, stroke(4, (6, 97), (18, 144), (32, 172), (42, 200)), stroke(4, (47, 97), (54, 142), (66, 196))),
       steel(2, stroke(6, (18, 146), (55, 142)), dome=5.0))
SHIN = (sunk(3, box(15, 13, 28, 82), color=BLACKED), plate(2.4, rim(box(4, 6, 40, 88), 4.0), color=(150, 98, 38)), plate(3, box(3, 34, 42, 39), box(3, 45, 42, 48), color=(120, 76, 30)),
        steel(-2.4, box(24, 91, 31, 117), box(16, 143, 43, 152), color=(24, 26, 32)), steel(2, stroke(3.4, (6, 92), (18, 160), (32, 194)), stroke(3.4, (42, 92), (42, 140))))


# ---------------------------------------------------------------------------
# Halls
# ---------------------------------------------------------------------------

LEAF = (plate(5, box(-9, 79, 105, 93), color=(118, 78, 26), dome=5.0), sunk(1.6, box(-9, 75, 108, 97), color=BLACKED), steel(1.6, box(51, 6, 75, 250), color=(56, 60, 76)), steel(1.4, rim(box(2, 4, 122, 252), 5.0), color=(84, 88, 104)))
STRAPS = {"241_0": traced("241_0", (172, 104, 40), (66, 58, 40), .52, (0, 0, 256, 256)), "241_1": traced("241_1", (172, 104, 40), (92, 76, 16), .55, (0, 0, 256, 78))}


def lead(x, y):
    """The window's leading: two rings and eight bars between them, about (x, y)."""
    turns = np.radians(np.arange(8) * 45 + 22.5)
    return every(rim(oval(x, y, 21), 2.2), rim(oval(x, y, 33.5), 2.2), *(stroke(1.8, (x + 20 * np.cos(t), y + 20 * np.sin(t)), (x + 33 * np.cos(t), y + 33 * np.sin(t))) for t in turns))


ZODIAC = tuple(f"248_{number}" for number in range(12))
RUNES = tuple(f"36_{number}" for number in range(12))
LAYERS = {
    "15_0": (*red_plate(), plate(2.2, box(-9, 137, 55, 265), box(75, 137, 137, 265), color=(132, 84, 22), dome=5.0), sunk(1.0, box(-9, 126, 137, 265), color=(54, 26, 14))),
    "15_1": (*moved_layers(PANELS["245_1"], 0, 0, box(-9, -9, 137, 62)), *moved_layers(FOOT, 0, 241, box(-9, 241, 137, 270)), plate(2.4, box(10, 70, 118, 234), dome=6.0)),
    "15_2": (sunk(3, *(box(17 + 9.6 * i, 19, 22 + 9.6 * i, 36) for i in range(10)), color=BLACKED), plate(2.6, box(12, 16, 117, 38), color=(196, 156, 76)), *HEAD, plate(3.4, rim(oval(*EYE, 23), 4.6), color=(176, 92, 32), dome=5.0),
             plate(2, box(33, 45, 97, 107), color=(146, 72, 28)), sunk(2.4, box(16, 46, 30, 118), box(104, 46, 112, 118), color=(48, 14, 8)), plate(1.6, rim(box(5, 41, 123, 126), 3.0), color=(140, 66, 24))),
    "15_3": (plate(2.4, box(10, 12, 118, 118), dome=6.0),), "15_4": red_plate(),
    "15_5": (*(sunk(5, box(*slot), color=color) for slot, color in zip(SLOTS, ((255, 158, 44), (255, 196, 104), (255, 158, 44)))), plate(-1.5, *(rim(box(x0 - 3, y0 - 3, x1 + 3, y1 + 3), 3.0) for x0, y0, x1, y1 in SLOTS), color=(120, 56, 18)),
             plate(2.4, *(rim(box(*frame), 3.4) for frame in FRAMES), color=(176, 88, 28)), sunk(3.0, box(*FRAMES[0][:2], *FRAMES[2][2:]), color=(104, 24, 8)), sunk(3.0, box(10, 13, 117, 119), color=(128, 28, 10)), plate(2.0, rim(box(3, 5, 124, 125), 7.0), color=(140, 58, 18), dome=3.0)),
    "15_6": (plate(2.4, rim(HEXAGON, 6.0), color=(150, 92, 34)), sunk(1.8, *(within(box(-9, y, 121, y + 11), HEXAGON) for y in (33, 64, 100)), color=BAND)),
    "15_7": (plate(1.6, lead(37.5, 52), color=(150, 120, 44), dome=4.0),),
    "17_0": (sunk(1.6, box(-9, -9, 6, 137), box(122, -9, 137, 137), color=BAND),), "17_1": COLUMN,
    "18_0": ARMOR, "18_1": (), "18_2": (steel(-3, box(5, 5, 18, 33), box(5, 40, 16, 61), box(41, 34, 55, 52), color=(36, 40, 52)), steel(1.8, *frames(2.2, (3, 3, 20, 35), (26, 3, 36, 28), (41, 4, 56, 28), (39, 32, 57, 54), (26, 34, 36, 61)))),
    "18_3": silvered("243_5"), "18_4": silvered("243_6"), "18_5": LEG, "18_6": SHIN,
    "241_0": (plate(4, STRAPS["241_0"], color=(156, 98, 38), dome=5.0),), "241_1": (plate(4, STRAPS["241_1"], color=(156, 98, 38), dome=5.0), sunk(4, box(-9, 84, 265, 93), color=(44, 32, 14)), plate(2.4, box(-9, 78, 265, 84), color=(92, 72, 24))),
    "241_2": (sunk(1.2, box(5, 4, 29, 11), box(35, 4, 59, 11), color=(46, 32, 12)),),
    "245_0": (*HEAD, sunk(7, box(33, 71, 93, 89), color=(14, 11, 9)), plate(-3, box(24, 62, 102, 98), color=(66, 48, 30)), sunk(5, box(15, 48, 109, 114), color=(34, 26, 18)), plate(2.4, rim(box(4, 41, 124, 126), 5.0))),
    "245_5": (plate(2.4, rim(oval(93, 16, 10.5), 2.6), color=(176, 116, 40)), sunk(2.4, box(4, 11, 42, 21), box(66, 11, 78, 21), color=BLACKED), sunk(1.2, box(79, 1, 108, 31), color=(70, 44, 24))),
    "245_7": FOOT,
    "246_1": (*moved_layers(PANELS["243_5"], 31, 9, box(31, 9, 95, 75)), sunk(3, box(-9, 80, 137, 84), box(-9, 88, 137, 92), color=SHADOW), plate(3, box(-9, 76, 137, 95), dome=4.0)), "246_2": LEAF,
    "247_0": (*small_panel(97, 60), *small_panel(97, 151), *small_panel(1, 121), *small_panel(33, 121), *small_panel(161, 121), *small_panel(194, 121), plate(4, rim(oval(125, 121, 23), 4.6), color=(176, 92, 32), dome=6.0),
              plate(2.4, box(97, 92, 158, 150), color=(140, 66, 26)), sunk(1.8, box(-9, 150, 96, 152.5), box(159, 150, 265, 152.5), color=BAND)),
    "247_1": (plate(1.4, box(-9, 5, 265, 59), dome=4.0),), "247_2": (plate(1.4, box(-9, 3, 265, 28.5), dome=4.0),), "247_6": (plate(1.4, box(-9, 5, 137, 58), dome=4.0),),
    "247_3": (plate(2, rim(box(-1, -1, 65, 65), 11.0)), plate(1.8, box(17, 17, 47, 48), dome=6.0), sunk(1, box(10, 10, 54, 54), color=SHADOW)),
    "247_4": (sunk(3, box(21, 22, 25, 45), box(28, 22, 32, 45), box(36, 20, 44, 45), color=SHADOW), plate(2, rim(box(-1, -1, 65, 65), 11.0)), plate(1.4, rim(box(15, 15, 49, 50), 3.0)), sunk(1, box(10, 10, 54, 54), color=SHADOW)),
    "247_7": (lines(stroke(1.4, (11, -2), (11, 14)), stroke(1.4, (116, -2), (116, 14)), stroke(1.4, (11, 112), (11, 130)), stroke(1.4, (116, 112), (116, 130))), plate(3, less(box(-9, -9, 137, 137), box(12, 14, 116, 112)), color=(150, 108, 26), dome=5.0)),
    "247_8": (steel(3, *(stroke(7, (31, 31), (31 + 17 * np.cos(t), 31 + 17 * np.sin(t))) for t in np.radians((-90, -20, 35, 145, 200))), color=(186, 186, 184), dome=8.0), steel(-4, box(9, 9, 53, 55), color=(12, 12, 14)), steel(2, rim(box(4, 4, 58, 60), 4.0))),
    "249_0": (),
    **{page: (Layer(traced(page, (12, 12, 24), (112, 116, 138), .52, (2, 2, 142, 190)), -1.2, STEEL, (20, 20, 26), lift=7.0, flat=True),) for page in ZODIAC},
    **{page: (Layer(traced(page, (70, 200, 235), (52, 32, 12), .45, (5, 5, 27, 27)), 1.4, COPPER, (110, 224, 250), lift=5.0, dome=4.0, wear=0), Layer(less(box(-9, -9, 41, 41), box(4.6, 4.6, 27.4, 27.4)), 1.6, GOLD, (124, 84, 34), lift=8.0, dome=4.0)) for page in RUNES}}
LAYERS |= {page: PANELS[page] for page in ("243_1", "243_2", "243_3", "243_4", "243_5", "243_8", "244_0", "245_3", "245_4", "245_6", "246_0")}
RED = ("15_0", "15_4", "15_6", "17_0", "17_1", "247_0", "247_7", "249_0")
STEELS = ("18_0", "18_1", "18_2", "18_3", "18_4", "18_5", "18_6", "246_2", "247_8", *ZODIAC)
#: Lenses standing on a page: (x, y, half width, half height, rise).
DOMES = {"15_1": ("lens", tuple((x, 18, 4.4, 4.4, 5) for x in (66.5, 84.5, 102.5))), "15_2": ("lens", ((*EYE, 18.5, 18.5, 16),)), "245_4": ("lens", ((30, 31, 17, 17, 10),)),
         "245_5": ("lens", ((93, 16, 8, 8, 4),)), "247_0": ("lens", ((125, 121, 18.5, 18.5, 26),))}


def painted(page):
    """The skin of `page` over its own ground."""
    small, ground = min(source_image(page).size), ENAMEL if page in RED else STEEL if page in STEELS else GOLD
    how = {"blur": 4.0, "form": .35}
    if page == "249_0":
        how = {"blur": 1.2, "form": .5}
    elif page in ("18_0", "18_5", "18_6", *ZODIAC):
        how = {"blur": 3.0, "form": .8 if page.startswith("18") else .3, "tiling": False}
    elif page == "15_7":
        how = {"color": (60, 150, 205), "tiling": False}
    elif page in RUNES:
        how = {"color": (40, 22, 12)}
    skin = carved(page, ground, LAYERS[page], scale=24 if small <= 32 and page in RUNES else 16 if small <= 32 else 8, **how)
    if page == "15_5":
        down, across = np.mgrid[:len(skin.color), :len(skin.color)] * 128 / len(skin.color)
        skin.light = skin.color * sum((across > x0) & (across < x1) & (down > y0) & (down < y1) for x0, y0, x1, y1 in SLOTS)[..., None]
    return skin


def heavens(page):
    """A quarter of the star map: the source's nebulae and lines smooth and deep, with fine new stars among its own."""
    pixels = source_pixels(source_image(page))
    shape = tuple(6 * size for size in pixels.shape[:2])
    color = np.dstack([enlarge(layer, shape) for layer in np.moveaxis(smooth_colors(pixels, .7), -1, 0)])
    cloud, sparks = noise(shape, (7, 7), 6, 3), np.random.default_rng(int(page[-1])).random(shape)
    color = color * (1 + .35 * cloud)[..., None] + ((sparks > .9995) * np.random.default_rng(1).uniform(.3, .9, shape))[..., None] * (color.sum(-1, keepdims=True) > .12)
    return Skin(np.clip(color, 0, 1), np.zeros(shape), np.full(shape, .8, np.float32))


STARS = ("242_0", "242_1", "242_2", "242_3")
SKINS = {page: partial(painted, page) for page in LAYERS} | {page: partial(heavens, page) for page in STARS}
