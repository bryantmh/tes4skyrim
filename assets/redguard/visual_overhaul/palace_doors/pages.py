"""The palace doors' texture pages: star lattice in carved panels, inlaid medallions, and painted or chip-carved borders."""
from functools import partial
import runpy
from pathlib import Path

import numpy as np

from compose import Piece, Set, column, composed
from relief import Layer, box, carved, every, less, oval, rim, stroke, within
from scans import Stuff, surface

TOWN = runpy.run_path(str(Path(__file__).resolve().parent.parent / "town/pages.py"))
WOOD = Stuff("Wood067", relief=1.3, contrast=.8, gloss=.3, hue=.2, turn=90.0)
OLD = Stuff("Wood062", relief=2.2, contrast=1.2, gloss=.2, hue=.2, turn=90.0)
INLAY = Stuff("Concrete034", .6, relief=.5, contrast=.5, gloss=.55, hue=.2)
STRAP, RAIL, FIELD, GOLD, CARVING = (148, 104, 62), (132, 92, 52), (104, 70, 38), (150, 108, 58), (126, 88, 48)
BLUE, PALE, PAINTED = (66, 82, 108), (158, 136, 112), (118, 104, 78)
#: The lattice's stars: the steps to the next across and down, half the width of their square, and of their tips' foot.
STEP, ARM, TIP = (40.0, 44.4), 10.7, 6.6


def lattice(field, x0, y0):
    """Straps round a grid of eight-pointed stars, one of them at (x0, y0), inside the box `field`."""
    def depth(x, y):
        """Distance inside the straps."""
        across, down = (np.abs((at - first + step / 2) % step - step / 2) for at, first, step in ((x, x0, STEP[0]), (y, y0, STEP[1])))
        upright, level = (1.35 - np.maximum(np.abs(one - ARM), np.where(other < TIP, 9, 0)) for one, other in ((across, down), (down, across)))
        tips = 1.35 - np.abs(across + down - ARM - TIP) / 1.414
        return np.maximum.reduce([upright, level, np.where(np.maximum(across, down) > ARM - .9, tips, -9)])
    return within(depth, box(*field))


def star(x0, y0, size, inner=.78, points=8):
    """A star of `points` tips."""
    def depth(x, y):
        """Distance inside, near enough."""
        turn = np.arctan2(y - y0, x - x0) * points / (2 * np.pi)
        tip = 2 * np.abs(turn - np.round(turn))
        return (size * (1 - (1 - inner) * tip) - np.hypot(x - x0, y - y0)) * .8
    return depth


def spokes(x0, y0, near, far, wide, count, turned=0.0):
    """`count` leaf-shaped pieces round a middle, from `near` to `far` from it."""
    middle, long = (near + far) / 2, (far - near) / 2

    def depth(x, y):
        """Distance inside the nearest leaf."""
        away, turn = np.hypot(x - x0, y - y0), np.arctan2(y - y0, x - x0) / (2 * np.pi) * count + turned
        side = np.abs(turn - np.round(turn)) * 2 * np.pi / count * away
        return (1 - ((away - middle) / long) ** 2 - side / wide) * wide * .7
    return depth


def medallion(x, y, size=23.0):
    """The inlaid star in the lattice: a carved rim, eight pale points, gold and blue leaves and a blue boss."""
    return (Layer(oval(x, y, 3.4), 3.0, INLAY, BLUE, dome=26.0), Layer(rim(oval(x, y, 5.6), 2.0), 2.6, WOOD, GOLD, dome=6.0),
            Layer(rim(star(x, y, 14.5, .7), 1.3), 2.0, WOOD, STRAP, flat=True),
            Layer(within(star(x, y, 14.5, .7), spokes(x, y, 5, 15, 2.6, 8)), 2.0, INLAY, GOLD, flat=True, fade=.5),
            Layer(star(x, y, 14.5, .7), 2.0, INLAY, (112, 92, 78), flat=True, fade=.3),
            Layer(spokes(x, y, 11.5, 19.0, 2.6, 8, .5), 2.0, INLAY, BLUE, dome=6.0, flat=True, fade=.4),
            Layer(rim(star(x, y, size), 1.9), 2.6, WOOD, STRAP), Layer(star(x, y, size), 1.6, INLAY, PALE, lift=5.0, fade=.4))


def panels(*boxes):
    """Sunken carved fields, each with its molding round it: [(left, top, right, bottom, molding color)]."""
    rims = tuple(Layer(less(box(a - 3.4, b - 3.4, c + 3.4, d + 3.4), box(a, b, c, d)), 1.8, WOOD, color, dome=9.0) for a, b, c, d, color in boxes)
    return rims, tuple(Layer(box(a, b, c, d), -1.6, OLD, FIELD, lift=4.0, dome=0) for a, b, c, d, _ in boxes)


def leaves(field, y0):
    """A small carved flower in every star and cross of a panel."""
    left, top, right, bottom = field
    spots = [(x, y) for x in (24.0, 44.0, 64.0, 84.0, 104.0) for y in np.arange(y0 % 22.2, 260, 22.2) if top < y < bottom]
    return within(every(*(spokes(x, y, .6, 7.0, 1.9, 4, .5) for x, y in spots), *(oval(x, y, 1.6) for x, y in spots)), box(*field))


def rosettes():
    """The painted border's four-petaled flowers."""
    spots = [(x, y) for x in (11.0, 117.0) for y in (11.5, 73.0, 134.5, 188.5, 241.5)] + [(64.0, y) for y in (11.5, 134.5, 241.5)]
    return every(*(spokes(x, y, .4, 7.4, 3.1, 4, .5) for x, y in spots)), every(*(oval(x, y, 1.8) for x, y in spots))


def vines():
    """Small painted buds and stems between the flowers."""
    buds = [(x, y) for x in (11.0, 117.0) for y in np.arange(23.5, 236, 10.2) if min(abs(y - at) for at in (73, 134.5, 188.5)) > 9]
    buds += [(x, y) for y in (11.5, 134.5, 241.5) for x in (23, 33, 43, 53, 75, 85, 95, 105)]
    return every(*(spokes(x, y, .3, 4.6, 1.7, 4) for x, y in buds)), every(*(stroke(1.0, (x, 12), (x, 242)) for x in (11, 117)),
                                                                         *(stroke(1.0, (12, y), (116, y)) for y in (11.5, 134.5, 241.5)))


def painted():
    """The door with a border of blue flowers, a lattice above and a star cross below."""
    upper, lower = (24, 23.5, 104, 121.5), (24, 148.5, 104, 228)
    rims, fields = panels((*upper, RAIL), (*lower, GOLD))
    (petals, hearts), (buds, stems) = rosettes(), vines()
    level, tile = box(24, 174.4, 104, 202), box(56, 180, 72, 196)
    cross = every(within(lattice(lower, 44, 188.2), level), less(within(lattice(lower, 64, 166), box(50, 148, 78, 229)), level))
    return (*medallion(64, 61.6), *rims, Layer(oval(64, 188, 3.2), 2.4, INLAY, BLUE, dome=20.0), Layer(rim(tile, 1.8), 1.8, WOOD, GOLD),
            Layer(tile, 1.2, INLAY, (92, 100, 118), fade=.4), Layer(every(lattice(upper, 44, 105.6), cross), .4, WOOD, STRAP, dome=5.0),
            Layer(every(leaves(upper, 105.6), leaves(lower, 188.2)), 0, OLD, CARVING, lift=5.0, dome=6.0, flat=True), *fields,
            Layer(hearts, 2.0, INLAY, GOLD, flat=True, fade=.5), Layer(petals, 1.5, INLAY, BLUE, lift=7.0, dome=6.0, fade=.6),
            Layer(buds, 0, INLAY, (84, 92, 108), lift=4.0, flat=True, fade=.75), Layer(stems, 0, INLAY, (124, 98, 68), lift=3.0, flat=True, fade=.7),
            Layer(less(box(-2, -2, 130, 258), box(2.6, 2.6, 125.4, 250.6)), 1.2, WOOD, (128, 104, 88), fade=.4))


def chip_carved():
    """The door in plain wood: two lattice panels mirrored, in a border of cut triangles."""
    upper, lower = (24, 24.5, 104, 124.5), (24, 130.5, 104, 229.5)
    rims, fields = panels((*upper, (100, 82, 52)), (*lower, (100, 82, 52)))

    def zigzag(x, y):
        """Slanting bars along each side of the border, meeting at its corners."""
        side = np.minimum(np.minimum(x, 128 - x), np.minimum(y, 256 - y))
        along = np.where(np.minimum(x, 128 - x) < np.minimum(y, 256 - y), y - 128, x - 64)
        bars = 2.1 - np.abs((np.abs(along) + side) % 8.6 - 4.3)
        return np.minimum(np.minimum(bars, side - .8), 7.8 - side)
    edge = less(box(-2, -2, 130, 258), box(8.6, 8.6, 119.4, 247.4))
    return (*medallion(64, 62), *medallion(64, 191.5), *rims,
            Layer(every(lattice(upper, 44, 106.4), lattice(lower, 44, 147.1)), .4, WOOD, STRAP, dome=5.0),
            Layer(every(leaves(upper, 106.4), leaves(lower, 147.1)), 0, OLD, CARVING, lift=5.0, dome=6.0, flat=True), *fields,
            Layer(zigzag, 1.6, WOOD, (158, 114, 66), lift=9.0, flat=True), Layer(edge, .8, WOOD, (104, 66, 40)))


LAYERS = {"110_9": painted(), "112_8": painted(), "112_7": chip_carved()}
PLANKS = column(-3, 131, -3, 16)


def drawn(stem, color, **how):
    """The page `stem` with its own layers, looked up here so a worker can paint it."""
    return carved(stem, WOOD, LAYERS[stem], color, tiling=False, bright=1.0, **how)


def planked():
    """The doors' edges: a rail over upright boards."""
    boards = tuple(Piece(left, 16, right, 260) for left, right in zip((-3, 11, 29, 47, 65, 83, 96, 112), (11, 29, 47, 65, 83, 96, 112, 131)))
    how = {"lift": 10.0, "corner": 2.0, "bevel": 5.0, "gap": 2.5, "ragged": 1.5, "keep": .8}
    return composed("112_0", [Set(PLANKS, TOWN["WOOD"], **how), Set(boards, TOWN["WOOD"], **how)], TOWN["MORTAR"], fill=(40, 26, 14))


SKINS = {"110_9": partial(drawn, "110_9", PAINTED), "112_8": partial(drawn, "112_8", PAINTED), "112_7": partial(drawn, "112_7", (150, 110, 68)),
         "112_0": planked, "16_7": TOWN["SKINS"]["16_7"],
         "iron": partial(surface, "10_0", Stuff("Metal023", relief=1.4, contrast=.9, gloss=.4), scale=16)}
