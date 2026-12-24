"""Build the dwarven lamps: the riveted half hood on the walls, lit and dark, and the great hooded lamp on its bent arm."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from joinery import Joiner, band, loft, material, rivet
from parts import runs, sheet, sweep
from remodel import Family, Look, run
from scans import Stuff
from skins import Skin, noise, step

#: The wall lamp's hood and bowl round its upright axis, as (height, radius).
WALL_AXIS, HOOD = (-24.0, 0.0), ((49.5, .02), (48.6, 7), (44.5, 19), (38, 29.5), (34, 34.5), (26, 38), (14, 43), (2.5, 47.5))
BOWL = ((1, 37.0), (-7, 36.5), (-16, 33), (-26, 26), (-32.5, 15), (-35.5, 6), (-36, .02))
#: The great lamp's.
GREAT_AXIS, DOME = (-5.0, -21.0), ((90, .02), (88.5, 9), (82, 27), (74, 41), (69, 46.5), (58, 50.5), (42, 56), (27, 61))
BASIN = ((24, 46), (12, 45.5), (0, 41), (-12, 33.5))
#: The arm's cross-sections from the hood down to its foot: height, the box's middle and half sizes.
ARM = ((66, (-5, 26), (18, 6)), (46, (-5, 37), (21, 7)), (24, (-5, 48), (24, 8)), (-6, (-5, 57), (26, 10)), (-37, (-5, 63.5), (29, 12)), (-60, (-5, 63.5), (32, 15)),
       (-90, (-5, 63), (35.5, 19)))


def turned(axis, outline, first, last, sides, tile=60.0):
    """The rows of `outline` ((height, radius) ...) turned round an upright axis from the angle `first` to `last` degrees."""
    turn, outline = np.radians(np.linspace(first, last, sides + 1)), np.asarray(outline, float)
    points = np.stack([axis[0] + outline[:, 1:] * np.cos(turn), axis[1] + outline[:, 1:] * np.sin(turn), np.broadcast_to(outline[:, :1], (len(outline), sides + 1))], -1)
    around = outline[:, 1].max() * (turn - turn[0]) / tile
    return sheet(points, np.dstack(np.broadcast_arrays(around[None], (runs(outline) / tile)[:, None])), flip=outline[0, 0] < outline[-1, 0])


def spot(axis, outline, angle, height, out=0.0):
    """The place on a turned surface at an angle and height, `out` off it, and the way it faces."""
    z, r = np.array(sorted(outline)).T
    radius, slope = np.interp(height, z, r), np.interp(height + 1, z, r) - np.interp(height - 1, z, r)
    turn = np.radians(angle)
    way = np.array((np.cos(turn), np.sin(turn), -slope / 2))
    way /= np.linalg.norm(way)
    return np.array((axis[0] + radius * np.cos(turn), axis[1] + radius * np.sin(turn), height)) + out * way, way


def ribs(model, axis, outline, angles, heights, wide, thick):
    """Riveted straps running down a hood at the given angles."""
    for angle in angles:
        path = np.array([spot(axis, outline, angle, height, .35 * thick)[0] for height in heights])
        model.add("bronze", band(path, wide, thick, spot(axis, outline, angle, heights[len(heights) // 2])[1], 60.0), 1.08)
        for height in heights[1:-1:2]:
            model.add("bronze", rivet(*spot(axis, outline, angle, height, .85 * thick), .24 * wide, 8), 1.2)


def girdle(model, axis, outline, height, first, last, size, tint=1.05):
    """A round molding lying along a hood at one height."""
    path = np.array([spot(axis, outline, angle, height, .2 * size)[0] for angle in np.linspace(first, last, 33)])
    model.add("bronze", sweep(path, size, 8, (.2, 60.0)), tint)


def wall_lamp(shell, bowl):
    """The half hood on the wall: plated, ribbed and studded over a glass bowl held in thin bars, with a flat ring at its back."""
    model = Joiner(seed=3)
    model.add("bronze", turned(WALL_AXIS, HOOD, -90, 90, 24))
    model.add("dark", turned(WALL_AXIS, tuple((z - 1.6, max(r - 1.6, .02)) for z, r in HOOD[::-1]), -90, 90, 20))
    for height, size in ((2.5, 2.0), (6.6, .9), (33.6, 1.5), (30.6, .7)):
        girdle(model, WALL_AXIS, HOOD, height, -90, 90, size)
    ribs(model, WALL_AXIS, HOOD, (-88, -45, 0, 45, 88), np.linspace(47.5, 4, 9), 4.4, 1.3)
    for middle in (-67.5, -22.5, 22.5, 67.5):
        arch = [spot(WALL_AXIS, HOOD, middle + turn, 8 + 17 * np.cos(np.radians(turn * 6.4)) ** .7, .3)[0] for turn in np.linspace(-14, 14, 11)]
        model.add("bronze", sweep(np.array(arch), .8, 6, (.2, 60.0)), 1.1)
        model.add("bronze", rivet(*spot(WALL_AXIS, HOOD, middle, 13), 2.5, 12), 1.2)
        model.add("bronze", rivet(*spot(WALL_AXIS, HOOD, middle, 39), 1.7, 10), 1.2)
    model.add(bowl, turned(WALL_AXIS, BOWL, -90, 90, 20, 74.0))
    glazing(model, WALL_AXIS, BOWL, (-88, -45, 0, 45, 88), -25, (-90, 90), .8)
    turn = np.radians(np.linspace(178, 362, 33))
    back = np.column_stack([np.full(33, -22.6), 43 * np.cos(turn), 43 * np.sin(turn)])
    model.add("bronze", band(back, 12.0, 2.8, (1, 0, 0), 60.0))
    for size in (38.2, 47.6):
        model.add("bronze", sweep(np.column_stack([np.full(33, -21.4), size * np.cos(turn), size * np.sin(turn)]), .95, 6, (.2, 60.0)), 1.1)
    for angle in np.radians(np.arange(195, 350, 30)):
        model.add("bronze", rivet((-21.4, 43 * np.cos(angle), 43 * np.sin(angle)), (1, 0, 0), 1.7, 8), 1.2)
    return model


def glazing(model, axis, outline, angles, height, span, size):
    """The thin bars that hold a glass bowl: one down each angle and one round it at `height`, meeting in a drop."""
    levels = np.linspace(outline[0][0], outline[-1][0] + .5, 13)
    for angle in angles:
        model.add("bronze", sweep(np.array([spot(axis, outline, angle, level, .3 * size)[0] for level in levels]), size, 6, (.2, 60.0)))
    girdle(model, axis, outline, height, *span, 1.1 * size)


def boxed(height, middle, half, out=0.0, cut=.28):
    """One eight-cornered loop of the arm, its corners cut."""
    wide, deep = half[0] + out, half[1] + out
    c = cut * deep
    corners = ((wide, -deep + c), (wide, deep - c), (wide - c, deep), (-wide + c, deep), (-wide, deep - c), (-wide, -deep + c), (-wide + c, -deep), (wide - c, -deep))
    return [(middle[0] + x, middle[1] + y, height) for x, y in corners]


def great_lamp(shell):
    """The great lamp: a ribbed eight-sided hood over a green glass basin, on a tapering arm bound with dark bands."""
    model, around = Joiner(seed=4), np.arange(0, 360, 45) + 22.5
    model.add("bronze", turned(GREAT_AXIS, DOME, 0, 360, 40))
    model.add("dark", turned(GREAT_AXIS, ((25, 60), (24.5, 46), (40, 44), (60, 38), (70, .02)), 0, 360, 32))
    for height, size, tint in ((27, 2.6, .8), (31.5, 1.0, 1.05), (68.5, 2.0, .8), (72.5, 1.0, 1.05), (64.8, 1.0, 1.05)):
        girdle(model, GREAT_AXIS, DOME, height, 0, 360, size, tint)
    ribs(model, GREAT_AXIS, DOME, around, np.linspace(88, 71, 6), 3.6, 1.6)
    ribs(model, GREAT_AXIS, DOME, around, np.linspace(65, 33, 7), 4.6, 1.5)
    for angle in around + 22.5:
        model.add("bronze", rivet(*spot(GREAT_AXIS, DOME, angle, 48), 3.0, 12), 1.15)
    model.add("bronze", rivet((*GREAT_AXIS, 89), (0, 0, 1), 5.0, 14), 1.1)
    model.add("lit", turned(GREAT_AXIS, BASIN, 0, 360, 32, 84.0))
    glazing(model, GREAT_AXIS, BASIN, around, 8, (0, 360), 1.0)
    model.add("bronze", turned(GREAT_AXIS, ((-10, 34.5), (-13, 35.5), (-15, 33), (-20, 22), (-25, 9), (-27.5, .02)), 0, 360, 32))
    ribs(model, GREAT_AXIS, ((-13, 35.5), (-15, 33), (-20, 22), (-25, 9), (-27.5, .1)), around, np.linspace(-15, -26, 4), 3.0, 1.2)
    model.add("bronze", loft([boxed(*level) for level in ARM], 5, crease=30.0, tile=60.0))
    heights = np.array([level[0] for level in ARM], float)[::-1]
    shape = np.array([(*level[1], *level[2]) for level in ARM], float)[::-1]
    for low, high, out in ((-90, -83, 1.8), (-41, -33, 1.8), (18, 25, 1.6)):
        rows = [[np.interp(z, heights, column) for column in shape.T] for z in (low, high)]
        model.add("dark", loft([boxed(z, row[:2], row[2:], out) for z, row in zip((low, high), rows)], 7, crease=30.0, tile=60.0), 1.2)
    for z in (-86.5, -37, 21.5):
        x, y, wide, deep = (np.interp(z, heights, column) for column in shape.T)
        for step_out in (-.7, 0, .7):
            model.add("bronze", rivet((x + step_out * wide, y + deep + 1.7, z), (0, 1, 0), 1.9, 8), 1.2)
            model.add("bronze", rivet((x + step_out * wide, y - deep - 1.7, z), (0, -1, 0), 1.9, 8), 1.2)
    return model


def bowl_glass(light, deep, size=512, seed=0):
    """Thick dwarven glass, folded in slanting sheets and flawed within."""
    down, across = np.mgrid[:size, :size] / size
    fold = noise((size, size), (4, 4), 4, seed + 1)
    slant = .5 + .5 * np.sin(2 * np.pi * (3 * across + 2 * down) + 3.2 * fold)
    vein = step(.12, .02, np.abs(noise((size, size), (5, 7), 4, seed + 2)))
    tone = np.clip(.75 * slant + .3 * fold, 0, 1)[..., None]
    color = np.array(deep) * (1 - tone) + np.array(light) * tone + .22 * np.array(light) * vein[..., None]
    return Skin(np.clip(color, 0, 1), 1.2 * fold - .8 * vein, np.full((size, size), .9))


BRONZE = Stuff("Metal017", .5, relief=1.6, contrast=1.1, gloss=.55, hue=.3)
SKINS = {"bronze": partial(material, BRONZE, (142, 88, 36), 1, 1024), "dark": partial(material, BRONZE, (62, 42, 20), 2, 512),
         "unlit": partial(bowl_glass, (.06, .25, .16), (.012, .05, .036)), "lit": partial(bowl_glass, (.34, .80, .62), (.06, .42, .30), seed=5),
         "bright": partial(bowl_glass, (.80, .95, .88), (.30, .66, .56), seed=9)}
METAL = Look(True, glossiness=50, specular=1.0, mirror=.6)
LOOKS = {"bronze": METAL, "dark": METAL, "lit": Look(True, glossiness=120, specular=1.2, glow=.9), "bright": Look(True, glossiness=120, specular=1.2, glow=1.3),
         "unlit": Look(True, glossiness=120, specular=1.4, mirror=.8, cube="textures" + chr(92) + "cubemaps" + chr(92) + "shinyglass_e.dds")}
MODELS = {"dr_lt_of": partial(wall_lamp, bowl="unlit"), "dr_lt_on": partial(wall_lamp, bowl="bright"), "dr_lite2": great_lamp}
FAMILY = Family("dwarven_lamps", MODELS, SKINS, LOOKS, reach=22.0, shade=.65, thin=(.6, 1.0, 2.0, 2.0))

if __name__ == "__main__":
    run(FAMILY, __doc__)
