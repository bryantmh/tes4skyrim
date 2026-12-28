"""The dwarven bridge's texture pages: pale carved tracery on dark green stone, scarab medallions, and weathered walls."""
from functools import partial

import numpy as np

from relief import Layer, box, carved, every, less, mirrored, oval, polygon, rim, stroke
from scans import Stuff, surface

STONE = Stuff("Rock030", relief=2.4, contrast=1.1, gloss=.14, hue=.25)
CARVED = Stuff("Concrete034", relief=1.8, contrast=1.3, gloss=.2, hue=.2)
ROUGH = Stuff("Rock058", relief=2.4, contrast=1.1, gloss=.14, hue=.2)
PALE, GRAY, DIM, DARK = (142, 143, 147), (104, 107, 109), (80, 87, 87), (34, 42, 42)
JADE, DEEP = (84, 106, 104), (30, 40, 40)


# ---------------------------------------------------------------------------
# Motifs
# ---------------------------------------------------------------------------

def tilted(shape, x, y, degrees):
    """A shape drawn about (0, 0), turned clockwise by `degrees` and set at (x, y)."""
    a, b = np.cos(np.radians(degrees)), np.sin(np.radians(degrees))
    return lambda u, v: shape((u - x) * a + (v - y) * b, (v - y) * a - (u - x) * b)


def scarab(x, y, size):
    """A beetle `size` tall: (its back, its legs and horns)."""
    s = size / 26
    shell = every(less(oval(x, y + 4 * s, 6.4 * s, 9 * s), box(x - .5 * s, y, x + .5 * s, y + 14 * s)), oval(x, y - 6.4 * s, 4.6 * s, 3.4 * s))
    legs = [((3, -4), (9, -8), (8, -13)), ((5, 2), (12, 0), (13, 6)), ((4, 9), (10, 12), (8, 17)), ((2, -9), (4, -12), (1.5, -14))]
    return shell, mirrored(every(*(stroke(1.9 * s, *((x + a * s, y + b * s) for a, b in leg)) for leg in legs)), x)


def chain(x, y, wide=32.0, tall=64.0):
    """One link of the chain pattern, its corner at (x, y): (ring and rails, crossing and chevrons, the stones in them)."""
    a, b, middle = wide / 32, tall / 64, x + wide / 2

    def at(*corners):
        """Places given in the pattern's own 32 by 64 grid."""
        return tuple((x + p * a, y + q * b) for p, q in corners)
    ring = rim(oval(middle, y + 11 * b, 11 * a, 9.4 * b), 3.6 * a)
    lines = every(stroke(3.0 * a, *at((6, 20), (16, 25.5), (27, 34), (16, 46), (5, 34), (16, 25.5), (26, 20))),
                  stroke(2.6 * a, *at((5, 41), (16, 52), (27, 41))), stroke(2.6 * a, *at((6, 61), (13, 53), (6, 48))), stroke(2.6 * a, *at((26, 61), (19, 53), (26, 48))))
    rails = every(box(x - 1, y - 1, x + 3.6 * a, y + tall + 1), box(x + wide - 3.6 * a, y - 1, x + wide + 1, y + tall + 1), box(x, y + tall - 1.6 * b, x + wide, y + tall + 1))
    return every(ring, rails), lines, every(oval(middle, y + 11 * b, 5 * a, 4.2 * b), polygon(*at((16, 29), (21.5, 34.5), (16, 40.5), (10.5, 34.5))))


def tablet(left, top, right, bottom, wide=2.2):
    """A framed plaque with a double eye and a brow: (its frame, the carving in it)."""
    x, y = (left + right) / 2, (top + bottom) / 2
    a, b = (right - left) / 32, (bottom - top) / 24
    frame = rim(box(left, top, right, bottom, 2), wide)
    eyes = every(*(rim(oval(x + side * 4.6 * a, y + b, 4.4 * a, 6 * b), 1.5 * b) for side in (-1, 1)))
    brows = mirrored(every(stroke(1.7 * b, (x + 9 * a, y - 7 * b), (x + 12.5 * a, y), (x + 9 * a, y + 8 * b)), stroke(1.5 * b, (x + 2 * a, y - 7.4 * b), (x + 8 * a, y - 6 * b))), x)
    return frame, every(eyes, brows)


def house(x, y, degrees, wide=20.0, tall=27.0):
    """A leaning plaque with a gable and three slats: (its frame, its slats)."""
    a, b = wide / 2, tall / 2
    frame = rim(polygon((-a, -b + 4), (0, -b - 2), (a, -b + 4), (a, b), (-a, b)), 3.4)
    slats = every(*(stroke(2.0, (-a + 6, at), (a - 6, at)) for at in (-b + 10, -b + 15.5, -b + 21)))
    return tilted(frame, x, y, degrees), tilted(slats, x, y, degrees)


def fan(x, y):
    """The middle of a spandrel: an eye on a stem with a leaf to each side."""
    leaf = polygon((x + 1, y + 6), (x + 5, y - 6), (x + 12, y - 11), (x + 9, y - 2), (x + 3, y + 9))
    return every(rim(oval(x, y, 4.6, 6.4), 2.0), box(x - 1.3, y + 6, x + 1.3, y + 16), mirrored(leaf, x))


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------

def raised(shape, high, color, stuff=CARVED, **how):
    """A layer of carved stone."""
    return Layer(shape, high, stuff, color, **{"lift": 11.0, "wear": .4, "fade": .3, **how})


def spandrel():
    """The stone between two arches: a scarab medallion with a small one to each side, plaques, and a fan down the pier."""
    middle, side = 124.0, 53.0
    back, legs = scarab(middle, 26, 27)
    small, thin = scarab(side, 21, 13)
    parts = [house(101, 88, -24), tablet(100.5, 114, 147.5, 137), tablet(105, 141, 143, 166)]
    slab = tilted(rim(box(-15, -7.5, 15, 7.5, 3), 2.6), 86, 43, 42), tilted(every(rim(oval(-6, 0, 4, 4), 1.8), box(1, -1.4, 10, 1.4)), 86, 43, 42)
    beads = every(*(oval(69 + 6.4 * i, 54 + 8.6 * i, 3.2) for i in range(5)))
    rings = every(rim(oval(middle, 26, 20.5, 21.5), 3.0), mirrored(rim(oval(side, 21, 10.5), 2.0), middle))
    return (raised(every(back, mirrored(small, middle)), 13, PALE, dome=14.0), raised(every(legs, mirrored(thin, middle)), 9, PALE),
            raised(rings, 12, GRAY, dome=5.0), raised(mirrored(every(parts[0][0], slab[0]), middle), 11, PALE),
            raised(every(parts[1][0], parts[2][0]), 11, PALE), raised(every(fan(middle, 74), parts[1][1], parts[2][1], mirrored(every(parts[0][1], slab[1], beads), middle)), 7, GRAY, flat=True),
            raised(every(oval(middle, 26, 18), mirrored(oval(side, 21, 8.6), middle)), -7, DEEP, fade=0.0))


def portal():
    """The pier's lintel: three plaques down each side, a barred top with its boss, and two leaning plaques round a fan."""
    posts = [tablet(5, top, 37, bottom, 2.8) for top, bottom in ((4, 28), (30.5, 53), (55.5, 80.5))]
    lean = house(58, 53, -30, 21, 34)
    bars = every(box(38, 3, 71, 7.4, 1), box(38, 9.5, 71, 14.5, 1))
    return (raised(mirrored(every(bars, *(frame for frame, _ in posts)), 80), 11, PALE), raised(mirrored(lean[0], 80), 10, PALE),
            raised(every(rim(oval(80, 7.5, 7, 6.4), 2), box(79, 3, 81, 12), box(39, 80, 121, 83)), 9, PALE),
            raised(every(fan(80, 44), mirrored(every(lean[1], *(cut for _, cut in posts)), 80)), 6, GRAY, flat=True))


def rib():
    """Half an arch's band: a border on both edges with leaning plaques, a ring and bars between them."""
    outer = ((114, 1), (55, 33), (20, 79), (2, 111), (17, 210))
    inner = ((114, 82), (68, 100), (38, 142), (17, 210))
    plaques = [tilted(rim(box(-6, -15, 6, 15, 2), 2.6), x, y, turn) for x, y, turn in ((82, 57, -33), (43, 96, -52), (100, 44, -20))]
    bars = every(*(stroke(2.4, (8 + 1.5 * i, 112 + 7 * i), (34 - 2 * i, 124 + 7 * i)) for i in range(4)), stroke(2.6, (12, 146), (24, 152), (17, 176)))
    return (raised(every(stroke(5.5, *outer), stroke(5.5, *inner)), 8, DIM, ROUGH), raised(every(rim(oval(62, 72, 9), 2.6), *plaques), 8, GRAY),
            raised(every(bars, oval(62, 72, 4), stroke(2.0, (30, 88), (54, 112)), stroke(2.0, (52, 58), (76, 86))), 6, GRAY, flat=True))


def pillar_face():
    """The narrow pier's face: a plaque, two links of chain narrowing downward, an arch round an oval, and a foot."""
    frame, eyes = tablet(1.5, 2, 30.5, 26, 2.4)
    links, *cross = chain(2.4, 27, 27.2, 72)
    arch = every(rim(box(5.5, 101, 26.5, 143, 8), 2.8), rim(oval(16, 117, 6, 9.5), 2.4), stroke(2, (9, 131), (16, 136), (23, 131)))
    return raised(every(frame, links, arch, box(7, 145, 25, 149.5, 1)), 9, PALE), raised(every(eyes, *cross), 6, PALE, flat=True)


def balusters():
    """The long panel: four links of chain beside a turned column of ovals and collars."""
    links = [chain(0, top, 33, 64) for top in range(0, 256, 64)]
    drops = every(*(rim(box(38.5, top, 62.5, top + tall, 7), 2.4) for top, tall in ((9, 32), (133, 28), (179, 32))),
                  *(rim(oval(50.5, y, 9, tall), 2.4) for y, tall in ((61, 16), (105, 22), (232, 20))))
    pips = every(*(box(41, y - 1.6, 60, y + 1.6, 1) for y in (43.5, 80, 130, 164, 170, 176, 213)), *(oval(50.5, y, 3.2, 6) for y in (25, 61, 105, 147, 195, 232)))
    return raised(every(*(link[0] for link in links)), 9, PALE), raised(drops, 8, GRAY), raised(every(*(link[1] for link in links)), 8, PALE, flat=True), raised(every(pips, *(link[2] for link in links)), 5, GRAY, flat=True)


def sunburst():
    """Half a sun, whole with its neighbor: a studded ring and wavy rays, beside the edge of a chain panel."""
    rays = []
    for turn, long in ((-97, 62), (-122, 70), (-148, 46), (-172, 38), (168, 38), (146, 46), (118, 74), (95, 54)):
        way = np.array((np.cos(np.radians(turn)), np.sin(np.radians(turn))))
        side = np.array((-way[1], way[0]))
        line = [(share, 19 + share * (long - 19)) for share in np.linspace(0, 1, 9)]
        spots = [np.array((65, 124)) + way * out + side * 3.6 * np.sin(share * 5.6) * (.4 + share) for share, out in line]
        rays += [stroke(7.4 * (1 - .82 * share), a, b) for (share, _), a, b in zip(line, spots, spots[1:])]
    studs = every(*(oval(65 + 17.5 * np.cos(a), 124 + 17.5 * np.sin(a), 2.6) for a in np.arange(np.pi / 2, 1.55 * np.pi, .45)))
    return (raised(studs, 10, GRAY), raised(rim(oval(65, 124, 22.5), 10), 8, GRAY), raised(every(*rays), 6, GRAY, dome=5.0),
            raised(every(rim(oval(65, 124, 10), 3)), 8, GRAY), raised(every(box(-1, -2, 7.4, 258)), 7, PALE))


def border(wide, step):
    """The jade edging: curling eyes and a leaf between them, down one side of a beaded rail; it repeats every `step`."""
    curls = [rim(oval(24, y, 15, 12), 5) for y in (.4 * step, .75 * step)] + [box(12, .02 * step, 38, .15 * step, 4), box(12, .22 * step, 42, .255 * step, 1), box(12, .87 * step, 42, .905 * step, 1)]
    leaves = every(polygon((26, .57 * step), (45, .49 * step), (53, .575 * step), (45, .66 * step)), *(oval(48, at * step, 5, 6) for at in (.42, .75, .1, .9)), *(oval(23, y, 5) for y in (.4 * step, .75 * step)))
    how = {"color": JADE, "stuff": STONE, "fade": .35}
    return (raised(every(*curls), 7, **how, dome=8.0, flat=True), raised(leaves, 5, **how, dome=8.0, flat=True),
            raised(every(box(wide - 6.5, -2, wide + 1, step + 2), box(-1, -2, 5, step + 2)), 9, DIM, STONE), raised(box(5, -2, 10.5, step + 2), -4, DEEP, STONE))


LAYERS = {"28_0": spandrel(), "28_2": rib(), "28_3": pillar_face(), "28_4": portal(), "28_6": balusters(), "28_7": sunburst(), "23_2": border(64, 128),
          "28_5": tuple(raised(shape, high, color, flat=high < 9) for shape, high, color in zip(chain(0, 0), (9, 8, 5), (PALE, PALE, GRAY))),
          "23_4": (raised(rim(box(3, 2, 29, 62), 4), 7, JADE, STONE), raised(every(rim(oval(16, 46, 9, 11), 4), oval(15, 15, 7, 8), box(6, 27, 26, 32, 1)), 5, JADE, STONE)),
          "25_0": (raised(stroke(5.5, (-20, 35.5), (150, 35.5)), 7, (50, 51, 58), ROUGH, dome=6.0), raised(stroke(5.0, (-20, 49.5), (150, 49.5)), 5, (44, 45, 52), ROUGH, dome=6.0),
                   raised(box(-20, 2, 150, 32, 2), 5, (56, 57, 66), ROUGH), raised(box(-20, 52, 150, 60, 2), 2.5, (48, 49, 56), ROUGH)),
          "231_0": (raised(box(5, 6, 123, 121, 7), 8, None, ROUGH, dome=6.0),)}
CARVING = {"blur": 1.3, "form": 1.7, "bright": 1.15}
HOW = {"231_0": {"color": (40, 40, 42)}, "25_0": {"blur": 3.0, "form": .7}}


def drawn(stem):
    """A carved page, looked up here so a worker can paint it."""
    return carved(stem, ROUGH if stem in ("25_0", "231_0") else STONE, LAYERS[stem], **HOW.get(stem, CARVING))


SKINS = {page: partial(drawn, page) for page in LAYERS} | {"28_1": partial(surface, "28_1", STONE, blur=1.6, form=1.0), "230_0": partial(surface, "230_0", ROUGH, blur=1.2, form=1.1)}
