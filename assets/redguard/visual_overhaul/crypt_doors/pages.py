"""The crypt doors' texture pages: the fist in the sun, the grille with its star, slate in a checked border, and paving."""
from functools import partial

import numpy as np

from joinery import material
from relief import Layer, box, carved, every, less, moved, oval, polygon, rim, stroke
from scans import Stuff, surface

GRAY = Stuff("Concrete034", relief=2.0, contrast=1.3, gloss=.16, hue=.2)
ROCK = Stuff("Rock030", relief=2.0, contrast=1.0, gloss=.14, hue=.3)
SLATE = Stuff("Rock051", relief=2.6, contrast=1.2, gloss=.24, hue=.15)
PAVING = Stuff("Ground048", relief=2.8, contrast=1.4, gloss=.1, hue=.3)
IRON = Stuff("Metal023", size=.7, relief=1.6, contrast=.75, gloss=.6, hue=.45)
WOOD = Stuff("Wood062", relief=2.0, contrast=1.5, gloss=.2, hue=.25, turn=90.0)
GLAZE = Stuff("Concrete034", .6, relief=.6, contrast=.6, gloss=.5, hue=.2)


# ---------------------------------------------------------------------------
# The fist in the sun
# ---------------------------------------------------------------------------

def barb(turn, long):
    """One barbed ray of the sun, `turn` degrees from the right, its tip `long` from the middle."""
    way = np.array((np.cos(np.radians(turn)), -np.sin(np.radians(turn))))
    side = np.array((way[1], -way[0]))
    line = ((44, 8.6), (57, 3.6), (55, 8.2), (long, 0), (55, -8.2), (57, -3.6), (44, -8.6))
    return polygon(*(way * out + side * across for out, across in line))


def sun(size):
    """The ring, open under the fist, with thirteen rays `size` long about (0, 0)."""
    ring = less(rim(oval(0, 0, 49), 12), polygon((0, 10), (60, 62), (-60, 62)))
    return every(ring, *(barb(90 + 20.5 * step, size) for step in range(-6, 7)))


#: The fist's four curled fingers, their knuckles, the thumb across them, the wrist and the crowned foot, about (0, 0).
FINGERS = every(*(box(left, top, left + 10.2, 8, 4.4) for left, top in ((-22.4, -19), (-11.6, -23), (-.8, -22), (10, -18.5))))
KNUCKLES = every(*(oval(left + 5.1, top + 6.5, 4.6, 5.4) for left, top in ((-22.4, -19), (-11.6, -23), (-.8, -22), (10, -18.5))))
THUMB = stroke(9.5, (21, 3), (12, 9.5), (-6, 10.5))
PALM = every(box(-21, 4, 22, 21, 6), box(-16, 17, 17, 25, 2))
CUFF = box(-22, 25.5, 22, 34.5, 1.5)
FOOT = polygon((-23, 38), (23, 38), (28, 46), (18, 57), (9, 52), (0, 61), (-9, 52), (-18, 57), (-28, 46))


def emblem(x, y, size, stuff, color, high=1.0):
    """The layers of the fist in the sun with its middle at (x, y)."""
    how = {"stuff": stuff, "color": color, "wear": .5}
    return tuple(Layer(moved(shape, x, y), high * tall, **how, lift=lift, dome=dome) for shape, tall, lift, dome in (
        (THUMB, 5.4, 9, 9), (KNUCKLES, 5.0, 5, 7), (FINGERS, 4.0, 9, 6), (PALM, 3.0, 8, 5), (CUFF, 3.6, 10, 4), (FOOT, 3.0, 9, 5), (sun(size), 3.0, 9, 6)))


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------

ARCH = polygon((24, 262), (24, 125), (30, 104), (52, 62), (107, 23), (150, 23), (205, 62), (227, 104), (233, 125), (233, 262))
OPENING = ((-6, 18), (16, 18), (69, 50), (96, 94), (108, 118), (108, 262), (48, 262), (48, 110), (40, 98), (28, 90), (14, 84), (-6, 81))
#: The grille's bars, in source pixels: the places of the upright and of the level ones.
UPRIGHT, LEVEL = (16.5, 32.5, 48.5, 64.5, 80.5, 97), tuple(range(33, 257, 16))
STAR = every(rim(box(-21.5, 109.5, 21.5, 152.5), 1.7), rim(polygon((0, 100.6), (30.4, 131), (0, 161.4), (-30.4, 131)), 1.7), rim(oval(0, 131, 17.5), 1.6), rim(oval(0, 131, 13), 1.4))


def hexagon(x, y):
    """One paving stone with its middle at (x, y), its corners a little worn."""
    return polygon((x - 61, y - 39.5), (x - 3, y - 82.5), (x + 3, y - 82.5), (x + 61, y - 39.5), (x + 61, y + 42), (x + 3, y + 84.5), (x - 3, y + 84.5), (x - 61, y + 42))


def checks():
    """The small glazed tiles round the slate: (their squares, the crosses on them)."""
    arms = lambda x, y: every(stroke(1.3, (x - 2, y), (x + 2, y)), stroke(1.3, (x, y - 2), (x, y + 2)))
    along = np.arange(3.05, 128, 6.1)
    spots = [(at, edge) for at in along for edge in (5.3, 122.7)] + [(edge, at) for at in along[2:-2] for edge in (5.3, 122.7)]
    return (every(*(box(x - 2.6, y - 4.1, x + 2.6, y + 4.1, .5) if y in (5.3, 122.7) else box(x - 4.1, y - 2.6, x + 4.1, y + 2.6, .5) for x, y in spots)),
            every(*(arms(x, y) for x, y in spots)))


TILES, CROSSES = checks()
LAYERS = {
    "211_0": emblem(128.5, 137, 78, ROCK, (142, 112, 76)),
    "210_4": (*emblem(128, 143, 86, GRAY, (104, 104, 108), .9), Layer(rim(less(lambda x, y: ARCH(x, y) + 7, ARCH), 7), 2.4, ROCK, (112, 92, 80), 8.0, 4.0),
              Layer(ARCH, -4.0, ROCK, (64, 57, 52), 9.0)),
    "209_9": (Layer(polygon(*OPENING), -6.0, GRAY, (46, 46, 44), 12.0),
              Layer(STAR, -1.3, GRAY, (70, 70, 70), 7.0)),
    "208_5": (Layer(CROSSES, -1.0, GLAZE, (30, 42, 44), 4.0, flat=True), Layer(TILES, 1.8, GLAZE, (80, 89, 87), 6.0, flat=True),
              Layer(rim(box(10.6, 10.6, 117.4, 117.4), 2.2), 1.2, SLATE, (52, 56, 58), 6.0), Layer(box(12, 12, 116, 116), -2.4, SLATE, None, 7.0)),
    "206_1": tuple(Layer(hexagon(x, y), high, PAVING, None, 10.0, 4.0, wear=.4) for x, y, high in (
        (128, 122, 3.4), (0, 122, 2.6), (256, 122, 2.6), (64, -6, 3.0), (192, -6, 2.2), (64, 250, 3.0), (192, 250, 2.2)))}
GROUND = {"211_0": ROCK, "210_4": ROCK, "209_9": GRAY, "208_5": GRAY, "206_1": PAVING}
HOW = {"211_0": {"blur": 2.0, "form": .4}, "210_4": {"color": (98, 84, 74)}, "209_9": {"color": (122, 122, 121), "form": .5},
       "208_5": {"color": (28, 34, 34), "form": 1.6, "blur": 2.0}, "206_1": {"color": (24, 19, 13), "blur": 1.6, "form": .8}}


def cut_page(stem):
    """The texture of a carved page."""
    return carved(stem, GROUND[stem], LAYERS[stem], **HOW[stem])


SKINS = {page: partial(cut_page, page) for page in LAYERS} | {
    "205_0": partial(surface, "205_0", GRAY, blur=1.2, form=.8), "207_2": partial(surface, "207_2", GRAY, blur=2.0, scale=16),
    "209_6": partial(surface, "209_6", Stuff("Rock051", relief=2.4, contrast=1.0, hue=.2), blur=2.0, form=1.2),
    "209_2": partial(surface, "209_2", ROCK, blur=2.0, form=1.0),
    "planks": partial(material, WOOD, (92, 70, 40), 3), "frame": partial(material, WOOD, (70, 52, 30), 4),
    "iron": partial(material, IRON, (70, 66, 62), 5, 512)}
