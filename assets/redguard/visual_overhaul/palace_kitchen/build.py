"""Build the palace's cooking pit, with its corner posts, grill and spit forks, and the two hearth grates full of burning logs."""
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


SKINS = {"gray": partial(material, ROCK, (160, 158, 152), 1), "marble": partial(material, MARBLE, (128, 136, 128), 2), "pale": partial(material, MARBLE, (158, 158, 154), 3),
         "clay": partial(material, CLAY, (166, 138, 120), 4), "mortar": partial(material, CLAY, (146, 138, 124), 5, 512), "iron": partial(material, IRON, (50, 52, 58), 6),
         "ash": partial(material, Stuff("Ground054", .6, relief=2.4, contrast=1.1, gloss=.06, hue=.2), (62, 56, 52), 7, 512),
         "coal": partial(material, Stuff("Rock030", .5, relief=3.0, contrast=1.6, gloss=.1, hue=.3), (32, 28, 27), 8, 256),
         "ember": partial(material, Stuff("Rock030", .5, relief=3.0, contrast=2.2, gloss=.1, hue=.3), (150, 46, 10), 9, 256),
         "log": partial(material, Stuff("Bark012", .5, relief=3.4, contrast=1.5, gloss=.08, hue=.4), (44, 33, 28), 10, 512)}
LOOKS = {**{page: Look(glossiness=16, specular=.25) for page in SKINS}, "ember": Look(glossiness=10, specular=.1, glow=1.5),
         "iron": Look(True, glossiness=40, specular=.8, mirror=.2, cube=STEEL), "marble": Look(glossiness=50, specular=.6), "pale": Look(glossiness=35, specular=.45)}
MODELS = {"picookgr": cooking_pit, "pifrgrt1": partial(grate, line=((-56, -19), (-40, -26), (48, -26), (96, -4)), half=88, posts=48.5, fronts=((-44, 8), (84, 72))),
          "pifrgrte": partial(grate, line=((-56, -19), (-40, -26), (8, -26), (56, -4)), half=104, posts=64, fronts=((-44, 24), (44, 72)))}
FAMILY = Family("palace_kitchen", MODELS, SKINS, LOOKS, reach=24.0, shade=.6, thin=(.5, .9, 1.5, 1.6))

if __name__ == "__main__":
    run(FAMILY, __doc__)
