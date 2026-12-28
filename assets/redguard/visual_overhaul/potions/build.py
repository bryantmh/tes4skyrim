"""Build the three potion flasks: green glass in a leather harness, painted blue porcelain, and amber glass with a silver neck."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from joinery import Joiner, material
from mold import Mold, foliage, scaled
from parts import lathe, runs, sheet, sweep
from remodel import Family, Look, run
from scans import Stuff
from skins import Skin, noise, step

#: Flask outlines as (height, half width, half depth), foot to lip.
SQUARE = ((-9.6, 0, 0), (-9.7, 5.6, 1.9), (-10.2, 6.3, 2.35), (-10.0, 6.8, 2.7), (-9.4, 7.0, 2.75), (0, 7.0, 2.75), (2.2, 7.0, 2.75), (3.2, 6.6, 2.65),
          (4.2, 5.4, 2.35), (5.2, 3.6, 1.95), (5.9, 2.3, 1.7), (6.6, 1.75, 1.6), (8.0, 1.7, 1.6), (8.4, 1.7, 1.6))
TAPERED = ((-9.6, 0, 0), (-9.7, 4.0, 1.9), (-10.2, 4.6, 2.3), (-10.0, 5.1, 2.6), (-9.2, 5.3, 2.7), (0, 6.1, 2.75), (2.0, 6.3, 2.75), (2.9, 6.1, 2.65),
           (3.9, 5.0, 2.35), (4.9, 3.4, 1.95), (5.6, 2.2, 1.7), (6.3, 1.7, 1.6), (8.0, 1.65, 1.55), (8.4, 1.65, 1.55))
CUBES = "textures" + chr(92) + "cubemaps" + chr(92)


def ring(wide, deep, sides=28, power=.72):
    """A closed loop between a box and an oval."""
    turn = np.linspace(0, 2 * np.pi, sides + 1)
    return np.column_stack([wide * np.sign(np.cos(turn)) * np.abs(np.cos(turn)) ** power, deep * np.sign(np.sin(turn)) * np.abs(np.sin(turn)) ** power])


def flask(profile, out=0.0, tile=(2.0, 20.0)):
    """The rows of a flattened flask along `profile`, standing `out` farther; its texture's height follows its own."""
    loops = np.array([np.column_stack([ring(max(wide + out, .01), max(deep + out, .01)), np.full(29, high)]) for high, wide, deep in profile])
    along = runs(ring(7.0, 2.75))
    uv = np.dstack(np.broadcast_arrays((along / along[-1] * tile[0])[None], ((10.2 - loops[:, 0, 2]) / tile[1])[:, None]))
    return sheet(loops, uv, flip=True)


def part_of(profile, low, high, steps=5):
    """`profile` between two heights."""
    z, wide, deep = np.array(profile[3:]).T
    at = np.linspace(low, high, steps)
    return [(h, np.interp(h, z, wide), np.interp(h, z, deep)) for h in at]


def stopper(model, skin, top, radius=1.35):
    """A turned stopper standing in the neck."""
    outline = ((top - 2.4, radius * .9), (top - 1.4, radius), (top - 1.3, radius * 1.35), (top - .7, radius * 1.4), (top - .3, radius * 1.15), (top, .02))
    model.add(skin, lathe((0, 0, 0), (0, 0, 1), outline, 16, (.4, 24.0)))


def belted(model, skin, profile, low, high, thick, bead):
    """A band round the flask between two heights, with a bead along both of its edges."""
    strip = part_of(profile, low, high)
    first, last = strip[0], strip[-1]
    model.add(skin, flask([(first[0], first[1] - .1, first[2] - .1), *((h, w + thick, d + thick) for h, w, d in strip), (last[0], last[1] - .1, last[2] - .1)]))
    for height, wide, deep in (first, last):
        spots = ring(wide + thick, deep + thick)
        model.add(skin, sweep(np.column_stack([spots, np.full(len(spots), height)]), bead, 6, (.2, 16.0)), 1.15)


def harnessed(shell):
    """The health flask: green glass laced into a leather cup and straps, two square stones and a bronze sigil on each face."""
    model = Joiner(seed=2, vary=.05)
    model.add("green", flask(SQUARE))
    belted(model, "leather", SQUARE, -10.0, -6.9, .22, .16)
    belted(model, "leather", SQUARE, 2.0, 2.9, .16, .10)
    model.add("leather", lathe((0, 0, 0), (0, 0, 1), ((5.6, 2.1), (6.0, 2.3), (6.4, 2.2), (6.9, 1.95), (8.1, 1.95), (8.5, 2.2), (8.8, 2.1), (8.9, 1.4)), 16, (.5, 18.0)))
    stopper(model, "leather", 10.2)
    for side in (-1, 1):
        face = side * 2.75
        for x in (-6.2, 6.2):
            line = [(x, side * 1.55, -7), (x, side * 1.62, 2.4), (.62 * x, side * 2.0, 4.6), (.30 * x, side * 1.7, 6.2)]
            model.add("leather", sweep(np.array(line), .26, 6, (.3, 18.0)))
        for x in (-3.3, 3.3):
            model.box("bronze", (x - 1.35, face - .3, -3.9), (x + 1.35, face + .3, -.9), 2, bevel=.14)
            model.box("stone", (x - 1.0, face - .5, -3.5), (x + 1.0, face + .5, -1.3), 2, bevel=.42)
        for height, size in ((-5.4, .5), (.6, .9), (-2.4, .75)):
            model.rivets("bronze", [(0, face, height)], (0, side, 0), size)
        model.add("bronze", sweep(np.array(((0, face, -6.4), (0, face + .1 * side, -2), (0, face, 1.8))), .2, 6, (.2, 16.0)))
        for bend in (-1, 1):
            curl = [(bend * .3, face, -5.0), (bend * 1.5, face + .08 * side, -4.6), (bend * 1.55, face + .08 * side, -.6), (bend * .5, face, .5)]
            model.add("bronze", sweep(np.array(curl), (.12, .2, .2, .12), 6, (.2, 16.0)))
    return model


def porcelain(shell):
    """The iron-skin flask: blue-glazed shoulders over a white body painted in cobalt, with a banded neck."""
    model = Joiner(seed=3, vary=.03)
    model.add("glaze", flask(TAPERED, tile=(1.0, 20.4)))
    model.add("white", lathe((0, 0, 0), (0, 0, 1), ((5.6, 2.1), (6.0, 2.3), (6.4, 2.05), (8.4, 2.0)), 16, (.5, 12.0)))
    for height, out in ((6.6, .22), (7.4, .16), (8.2, .3)):
        model.add("white", lathe((0, 0, height), (0, 0, 1), ((-.3, 1.9), (-.2, 2.0 + out), (.2, 2.0 + out), (.3, 1.9)), 16, (.5, 12.0)))
    model.add("white", lathe((0, 0, 0), (0, 0, 1), ((8.3, 1.6), (8.5, 1.75), (8.6, 1.3)), 16, (.5, 12.0)))
    stopper(model, "white", 10.2)
    return model


def amber(shell):
    """The strength flask: amber glass showing what it holds, a green wax seal and a silver neck."""
    model = Joiner(seed=4, vary=.03)
    model.add("amber", flask(TAPERED))
    belted(model, "silver", TAPERED, -10.0, -9.0, .16, .12)
    model.add("wax", lathe((0, 0, 0), (0, 0, 1), ((5.2, 2.6), (5.5, 2.75), (5.9, 2.5), (6.3, 2.3), (6.5, 1.7)), 16, (.4, 16.0)))
    model.add("silver", lathe((0, 0, 0), (0, 0, 1), ((6.2, 1.9), (6.5, 2.05), (6.8, 1.9), (8.0, 1.85), (8.3, 2.15), (8.6, 2.1), (8.7, 1.3)), 16, (.5, 16.0)))
    stopper(model, "silver", 10.2)
    for side in (-1, 1):
        model.add("silver", lathe((0, side * 2.6, -3.4), (0, side, 0), ((-.1, 1.7), (.3, 1.65), (.35, 1.35), (.2, 1.2), (.28, .5), (.5, .02)), 16, (.4, 10.0)))
    return model


def glass(color, deep, size=512, seed=0):
    """Colored glass with drawn streaks and seeds, a shade deeper below the level of what it holds."""
    streak, cloud = noise((size, size), (3, 24), 3, seed + 2), noise((size, size), (4, 4), 4, seed + 3)
    seeds = step(1.35, 1.75, noise((size, size), (60, 60), 1, seed + 4))
    fill = step(-.02, .02, np.linspace(0, 1, size) - .40)[:, None, None]
    tone = np.array(color) * (1 - fill) + np.array(deep) * fill
    page = tone * (1 + .14 * streak + .16 * cloud)[..., None] + .08 * seeds[..., None]
    return Skin(np.clip(page, 0, 1), .5 * streak + .8 * seeds, np.clip(.92 - .15 * np.clip(cloud, 0, 1), .3, 1))


def painted(size=1024):
    """White glaze with cobalt scrolls on each face, solid cobalt over the shoulders, and fine crackle."""
    mold = Mold(128, 128)
    for middle in (32, 96):
        half = mold.fold(middle)
        foliage(mold, (middle, 60, middle + 31, 117), 7, 26, middle, 4, .25)
        for x, y, wide, hand in ((9, 71, 7.5, 1), (22, 84, 7, -1), (8, 97, 7.5, -1), (22, 108, 7, 1)):
            half.scroll(middle + x, y, wide, hand, 200, 1.3, leaves=5)
        for turn in (-90, -50, 90, 50, 0):
            half.leaf(middle, 84, turn, 9, 3, 1.6)
        half.ball(middle, 84, 2.6, 2.6, 2)
    ink = step(.25, .7, scaled(mold, (size, size)) + .12 * noise((size, size), (40, 40), 3, 5))
    down = np.linspace(0, 128, size)[:, None]
    wander = 1.2 * noise((size, size), (6, 14), 3, 7)
    ink = np.maximum(np.maximum(ink, step(50, 48.5, down + wander)), np.maximum(step(.9, .5, np.abs(down - 54)), step(1.2, .8, np.abs(down - 121))))
    crackle = step(.05, .02, np.abs(noise((size, size), (16, 16), 3, 9)))
    white, blue = np.array((.74, .75, .73)), np.array((.035, .075, .30)) * (1 + .35 * noise((size, size), (12, 12), 3, 11))[..., None]
    color = white * (1 - .10 * crackle - .05 * np.clip(noise((size, size), (4, 4), 4, 12), 0, 1))[..., None]
    color += (blue - color) * (.94 * ink)[..., None]
    return Skin(np.clip(color, 0, 1), .8 * ink - .3 * crackle, .88 - .2 * crackle)


SKINS = {"green": partial(glass, (.13, .30, .05), (.045, .15, .025)), "amber": partial(glass, (.80, .58, .10), (.86, .60, .05), seed=5), "glaze": painted,
         "white": partial(material, Stuff("Concrete034", .4, relief=.3, contrast=.25, gloss=.8, hue=.1), (190, 190, 186), 1, 256, .05),
         "leather": partial(material, Stuff("Leather026", .35, relief=1.2, contrast=.8, gloss=.3), (104, 56, 38), 2, 512),
         "bronze": partial(material, Stuff("Metal007", .4, relief=1.0, contrast=1.0, gloss=.6), (126, 88, 40), 3, 512),
         "silver": partial(material, Stuff("Metal009", .4, relief=.8, contrast=.8, gloss=.75, hue=.2), (152, 152, 148), 4, 512),
         "wax": partial(material, Stuff("Concrete034", .4, relief=.8, contrast=.5, gloss=.4), (46, 92, 58), 5, 256),
         "stone": partial(glass, (.08, .40, .06), (.05, .34, .05), 256, 7)}
GLASS = Look(glossiness=140, specular=1.6, mirror=.8, cube=CUBES + "shinyglass_e.dds")
LOOKS = {"green": GLASS, "amber": GLASS, "glaze": Look(glossiness=110, specular=1.2, mirror=.35, cube=CUBES + "shinyglass_e.dds"), "stone": GLASS,
         "white": Look(glossiness=100, specular=1.0), "leather": Look(glossiness=25, specular=.4), "bronze": Look(glossiness=60, specular=1.0, mirror=.7),
         "silver": Look(glossiness=80, specular=1.2, mirror=1.1, cube=CUBES + "ore_silver_e.dds"), "wax": Look(glossiness=40, specular=.6)}
FAMILY = Family("potions", {"xhealth": harnessed, "xironsk": porcelain, "xstrenth": amber}, SKINS, LOOKS, reach=6.0, shade=.55, thin=(.2, 1.0, 2.0, 2.0))

if __name__ == "__main__":
    run(FAMILY, __doc__)
