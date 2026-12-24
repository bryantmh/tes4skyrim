"""Build the palace's cooking pit, with its posts, grill and spit forks, the two hearth grates full of burning logs, the pan and the pot."""
from functools import partial
from itertools import product
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from joinery import Joiner, loft, material, rivet
from parts import beam, lathe, resampled, sheet, sweep
from remodel import Family, Look, run
from scans import Stuff
from skins import noise

ROCK = Stuff("Rock030", .7, relief=2.2, contrast=1.0, gloss=.14, hue=.25)
MARBLE = Stuff("Granite001A", .8, relief=1.0, contrast=1.1, gloss=.4, hue=.3)
CLAY = Stuff("Rock030", .6, relief=1.8, contrast=.8, gloss=.12, hue=.3)
IRON = Stuff("Metal023", .7, relief=2.0, contrast=.9, gloss=.4, hue=.4)
STEEL = "textures" + chr(92) + "cubemaps" + chr(92) + "shinydull_e.dds"


def square(middle, half, height, cut=.12):
    """A square loop with cut corners, `half` a side from `middle`."""
    a, b = half, half * (1 - 2 * cut)
    return [(middle[0] + x, middle[1] + y, height) for x, y in ((a, -b), (a, b), (b, a), (-b, a), (-a, b), (-a, -b), (-b, -a), (b, -a))]


def courses(model, low, high, count, skin, deep, seed):
    """A course of `count` blocks along each side of the pit from height `low` to `high`, standing `deep` in from its face."""
    rng = np.random.default_rng(seed)
    for axis, side in product((0, 1), (-1, 1)):
        reach = 128.0 if axis else 128.0 - deep
        edges = np.linspace(-reach, reach, count + 1)
        edges[1:-1] += rng.uniform(-1, 1, count - 1) * 24 / count
        for start, end in zip(edges, edges[1:]):
            face = np.sort((side * (128 - deep), side * (128 + rng.uniform(-.5, .3))))
            box_low, box_high = np.array((0, 0, low + .3)), np.array((0, 0, high - .3))
            box_low[axis], box_high[axis] = start + .45, end - .45
            box_low[1 - axis], box_high[1 - axis] = face
            model.box(skin, box_low, box_high, axis, bevel=1.1)


def corner_post(model, x, y):
    """One speckled stone post on a plinth, with a molded capital."""
    spot = (x, y)
    base = ((-1, 9.0), (6, 9.0), (7.4, 8.4), (9, 7.6))
    shaft = ((9, 7.4), (30, 7.5), (60, 7.35), (86, 7.3))
    head = ((85, 7.3), (86, 8.8), (89.5, 8.8), (90.5, 7.8), (95, 7.9), (98, 9.4), (103, 10.6), (104.4, 12.0), (111, 12.0), (112, 11.2))
    model.lay("marble", loft, [square(spot, half, z) for z, half in base], turned=True, crease=34)
    model.lay("pale", loft, [square(spot, half, z) for z, half in shaft], turned=True, crease=34, caps=(False, False))
    model.lay("marble", loft, [square(spot, half, z) for z, half in head], turned=True, crease=34)


def embers(model, low, high, height, size, count, seed):
    """A lumpy ash bed over the area `low` to `high` and a scatter of coals on it."""
    rng = np.random.default_rng(seed)
    x, y = np.meshgrid(np.linspace(low[0], high[0], 15), np.linspace(low[1], high[1], 15), indexing="ij")
    lumps = 2.6 * noise((15, 15), (4, 4), 2, seed)
    model.add("ash", sheet(np.dstack([x, y, height + lumps]), np.dstack([x, y]) / 72))
    for number in range(count):
        big = size * rng.uniform(.6, 1.35)
        spot = (*rng.uniform(np.array(low) + size, np.array(high) - size), height + .4 * big + rng.uniform(0, 1.5))
        skin = ("ember", "coal", "coal", "ash")[number % 4]
        model.add(skin, lathe(spot, rng.normal(size=3), ((-big, .02), (-.6 * big, .8 * big), (.5 * big, .9 * big), (big, .02)), 7, (.4, 20.0)))


def spit_fork(model, y):
    """A forged stake that parts into two curled prongs to carry the spit."""
    model.add("iron", sweep(resampled(((-64, y, -26), (-64, y, 6), (-64, y, 33)), 8), 1.0, beam(2.7, 2.7, .35), (.4, 60.0), up=(0, 1, 0)))
    for side in (-1, 1):
        line = resampled(np.array(((-64, y, 30), (-64 + side * 2.6, y, 34), (-64 + side * 7.4, y, 39), (-64 + side * 9, y, 45), (-64 + side * 8, y, 49.4))), 11)
        model.add("iron", sweep(line, np.linspace(1.0, .55, 11), beam(2.4, 2.4, .35), (.4, 60.0), up=(0, 1, 0)))
    for z in (4, 31):
        model.board("iron", (-64, y, z - 2.4), (-64, y, z + 2.4), 8.4, 8.4, up=(0, 1, 0), bevel=1.0, tile=48.0)


def cooking_pit(shell):
    """The pit: a tiled foot under gray slabs and a marble coping, four posts, a bed of embers, a grill and two spit forks."""
    model = Joiner(seed=3, vary=.10)
    for low, high in ((-125, -112.5), (112.5, 125)):
        model.box("mortar", (-125, low, -63.6), (125, high, -4), 0, bevel=.3)
        model.box("mortar", (low, -124, -63.6), (high, 124, -4), 1, bevel=.3)
    courses(model, -64, -38.5, 12, "clay", 6.0, 1)
    courses(model, -38.5, -6, 4, "gray", 16.0, 2)
    courses(model, -6.2, .4, 5, "marble", 16.4, 3)
    for x, y in product((-120, 120), repeat=2):
        corner_post(model, x, y)
    embers(model, (-112.5, -112.5), (112.5, 112.5), -21, 6.0, 120, 4)
    for x in np.arange(0, 97, 16):
        path = np.column_stack([np.full(9, x), np.linspace(-113, 113, 9), np.full(9, -4.6)])
        model.add("iron", sweep(path, 1.0, np.array(((2.4, -1.5), (2.4, -.6), (.6, 1.7), (-.6, 1.7), (-2.4, -.6), (-2.4, -1.5), (2.4, -1.5))), (.4, 60.0), up=(0, 0, 1)))
    for y in (-70, 70):
        model.box("iron", (-4, y - 1.6, -8.4), (102, y + 1.6, -6), 0, bevel=.5, tile=48.0)
    for y in (-107, 107):
        spit_fork(model, y)
    return model


def log(model, start, end, radius, seed):
    """A charred log from `start` to `end`, crooked and split, its ends burnt through."""
    rng, start, end = np.random.default_rng(seed), np.array(start, float), np.array(end, float)
    path = start + (end - start) * np.linspace(0, 1, 9)[:, None] + rng.normal(size=(9, 3)) * (0, .7, .5)
    turn = np.linspace(0, 2 * np.pi, 11)
    out = 1 + .13 * np.sin(3 * turn + seed) + .08 * np.sin(5 * turn + 2 * seed)
    size = radius * (1 + rng.uniform(-.1, .1, 9)) * np.array((.72, 1, 1, 1, 1, 1, 1, 1, .7))
    model.add("log", sweep(path, size, np.column_stack([np.cos(turn), np.sin(turn)]) * out[:, None], (1.0, 60.0)), rng.uniform(.8, 1.1))


def grate(shell, line, half, posts, fronts):
    """A hearth grate: bars along the bent bed `line` ((y, z), front to back), four posts, logs and coals on top.

    `half` is half its width, `posts` the posts' place either side of the middle and `fronts` their (y, height) pairs.
    """
    model, line = Joiner(seed=5, vary=.06), np.array(line, float)
    for y, z in resampled(line, 11):
        path = np.column_stack([np.linspace(-half, half, 9), np.full(9, y), z + .5 * np.sin(np.arange(9) * 1.7 + y)])
        model.add("iron", sweep(path, 1.0, beam(2.6, 2.2, .35), (.4, 60.0), up=(0, 0, 1)))
    for x in (-half + 1, -posts, posts, half - 1):
        path = np.column_stack([np.full(len(line), x), line[:, 0], line[:, 1] - 4])
        model.add("iron", sweep(path, 1.0, beam(2.4, 2.4, .35), (.4, 60.0), up=(1, 0, 0)))
    for side, (y, top) in product((-1, 1), fronts):
        middle = (side * posts, y)
        rings = ((-32, 4.6), (-29, 4.4), (-27, 3.4), (top - 10, 3.3), (top - 9, 4.7), (top - 6, 4.7), (top - 5, 3.2), (top - 2.5, 4.6), (top, 3.2), (top + 1, .8))
        model.lay("iron", loft, [square(middle, wide, z, .16) for z, wide in rings], crease=34, tile=48.0)
        model.add("iron", rivet((side * posts, y - 3.3, -14), (0, -1, 0), 1.4, 8), 1.3)
    front, back = line[1, 0], line[2, 0]
    bed = max(line[1, 1], line[2, 1]) + 2.5
    rng = np.random.default_rng(6)
    for number in range(int(half * .55)):
        big = rng.uniform(2.6, 5.2)
        spot = (rng.uniform(-half + 10, half - 10), rng.uniform(front, back), bed + .5 * big)
        model.add(("ember", "coal", "coal")[number % 3], lathe(spot, rng.normal(size=3), ((-big, .02), (-.6 * big, .8 * big), (.5 * big, .9 * big), (big, .02)), 7, (.4, 20.0)))
    deep, long = back - front, half - 14
    for number, (share, lift, start, end) in enumerate(((.12, 7, -1, .82), (.52, 7.5, -.8, 1), (.92, 7, -1, .9), (.34, 18, -.86, .74), (.7, 18.5, -.7, .92))):
        y = front + share * deep
        log(model, (start * long, y + 3 * (-1) ** number, bed + lift), (end * long, y - 3 * (-1) ** number, bed + lift + number % 2), 7.2 - .4 * (number % 3), number)
    return model


def pan(source):
    """The frying pan: a black iron dish with a rolled lip, an oak grip riveted to its tang, and a ring to hang it by."""
    model = Joiner(seed=21, vary=.05)
    model.add("cast", lathe((0, 0, 0), (0, 0, 1), ((.25, .02), (0, 9), (0, 12.6), (.5, 13.4), (6.8, 15.5), (7.4, 15.9), (7.9, 15.9), (8.1, 15.5), (7.9, 15.1), (7.2, 14.9), (1.6, 12.9), (1.1, 12.2), (1.0, .02)), 32, (4.0, 14.0)))
    tang = np.array([(0, -13.6, 4.4), (0, -15.4, 5.4), (0, -18.0, 6.0), (0, -22.0, 6.1)])
    model.add("cast", sweep(resampled(tang, 6), np.linspace(1.25, .9, 6), beam(1.7, .42, .5), (.3, 14.0), np.array((0, 0, 1.0)), turned=True))
    grip = np.array([(0, -18.6, 6.05), (0, -20.0, 6.1), (0, -24.0, 6.15), (0, -28.0, 6.1), (0, -30.2, 6.0), (0, -30.8, 6.0)])
    model.add("grip", sweep(resampled(grip, 10), np.interp(np.linspace(0, 1, 10), (0, .1, .5, .85, 1), (.72, 1.0, .92, 1.12, .7)), beam(1.75, 1.15, .7), (.5, 20.0), np.array((0, 0, 1.0))))
    for y in (-14.6, -20.2, -26.5):
        model.rivets("cast", [(0, y, 7.2 if y < -18 else 5.4)], (0, 0, 1), .42)
    turn = np.linspace(0, 2 * np.pi, 15)
    model.add("cast", sweep(np.column_stack([1.15 * np.cos(turn), -31.6 + 1.15 * np.sin(turn), np.full(15, 6.0)]), .28, 6, (.1, 10.0)))
    return model


def pot(source):
    """The big iron pot: a belly drawn in under a rolled lip, three stub feet, and two rusty ears riveted under the lip."""
    model = Joiner(seed=22, vary=.05)
    model.add("cast", lathe((0, 0, 0), (0, 0, 1), ((1.3, .02), (1.1, 14), (1.6, 18.2), (3.2, 20.8), (8, 22.9), (16, 23.6), (25, 23.0), (31, 21.8), (33.4, 21.7), (34.6, 23.0), (35.4, 23.6), (36, 23.2), (35.9, 22.3), (34.2, 20.7), (31, 20.4),
                                                        (24, 21.6), (15, 22.2), (8, 21.4), (4.4, 19.2), (3.2, 16), (3.0, .02)), 36, (6.0, 14.0)))
    for turn in np.radians((30, 150, 270)):
        foot = np.array((np.cos(turn), np.sin(turn), 0)) * 16.5
        model.add("cast", lathe(foot, (0, 0, 1), ((0, 1.2), (.3, 1.6), (2.6, 2.4)), 8, (.8, 14.0)))
    for side in (-1, 1):
        for x in (-4.2, 4.2):
            model.add("rust", sweep(resampled(np.array([(x, side * 20.9, 27.5), (x, side * 21.8, 30.5), (x, side * 22.1, 33.0)]), 4), 1.0, beam(1.3, .5, .5), (.3, 14.0), np.array((0, side, 0.0)), turned=True))
            model.rivets("rust", [(x, side * 22.8, 29.4)], (0, side, .15), .6)
        ear = np.array([(-4.2, side * 21.9, 32.6), (-4.6, side * 23.4, 33.8), (-3.0, side * 24.6, 34.2), (0, side * 24.9, 34.3), (3.0, side * 24.6, 34.2), (4.6, side * 23.4, 33.8), (4.2, side * 21.9, 32.6)])
        model.add("rust", sweep(resampled(ear, 15), .75, 8, (.4, 14.0)))
    return model


def larger(source, build, size):
    """The same vessel cast `size` times as large, its iron as fine as the small one's."""
    model = build(source)
    for parts in model.rows.values():
        for rows in parts:
            rows[:, [0, 1, 2, 6, 7]] *= size
    return model


SKINS = {"gray": partial(material, ROCK, (160, 158, 152), 1), "marble": partial(material, MARBLE, (128, 136, 128), 2), "pale": partial(material, MARBLE, (158, 158, 154), 3),
         "clay": partial(material, CLAY, (166, 138, 120), 4), "mortar": partial(material, CLAY, (146, 138, 124), 5, 512), "iron": partial(material, IRON, (50, 52, 58), 6), "cast": partial(material, IRON, (47, 45, 40), 13), "rust": partial(material, IRON, (88, 52, 36), 11, 512, .4), "grip": partial(material, Stuff("Wood051", .5, relief=1.6, contrast=.9, gloss=.35), (74, 38, 24), 12, 256),
         "ash": partial(material, Stuff("Ground054", .6, relief=2.4, contrast=1.1, gloss=.06, hue=.2), (62, 56, 52), 7, 512),
         "coal": partial(material, Stuff("Rock030", .5, relief=3.0, contrast=1.6, gloss=.1, hue=.3), (32, 28, 27), 8, 256),
         "ember": partial(material, Stuff("Rock030", .5, relief=3.0, contrast=2.2, gloss=.1, hue=.3), (150, 46, 10), 9, 256),
         "log": partial(material, Stuff("Bark012", .5, relief=3.4, contrast=1.5, gloss=.08, hue=.4), (44, 33, 28), 10, 512)}
LOOKS = {**{page: Look(glossiness=16, specular=.25) for page in SKINS}, "ember": Look(glossiness=10, specular=.1, glow=1.5),
         **{page: Look(True, glossiness=40, specular=.8, mirror=.2, cube=STEEL) for page in ("iron", "cast", "rust")}, "marble": Look(glossiness=50, specular=.6), "pale": Look(glossiness=35, specular=.45)}
MODELS = {"furnpan0": pan, "furnpan1": partial(larger, build=pan, size=1.4), "furnpan2": pot, "furnpan3": partial(larger, build=pot, size=1.46), "picookgr": cooking_pit, "pifrgrt1": partial(grate, line=((-56, -19), (-40, -26), (48, -26), (96, -4)), half=88, posts=48.5, fronts=((-44, 8), (84, 72))),
          "pifrgrte": partial(grate, line=((-56, -19), (-40, -26), (8, -26), (56, -4)), half=104, posts=64, fronts=((-44, 24), (44, 72)))}
FAMILY = Family("palace_kitchen", MODELS, SKINS, LOOKS, reach=24.0, shade=.6, thin=(.5, .9, 1.5, 1.6))

if __name__ == "__main__":
    run(FAMILY, __doc__)
