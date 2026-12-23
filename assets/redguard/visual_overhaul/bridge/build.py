"""Build the swamp rope bridge: its plank, pole, rope and rope binding."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent)]

from overhaul_build import source_image
from parts import cap, resampled, sheet, sweep
from remodel import Family, Look, Model, run
from skins import Skin, Stuff, grid, grime, noise, redraw, rope_skin, step, tint, wood_grain


#: How a rope's end enters its binding: units past the source's end, units down, radius (the post's own radius is 6).
TUCK = np.array([(3.7, .7, 3.9), (7.5, 2.4, 1.4)])


def plank_skin():
    """The source plank with its cracks cut in."""
    timber = Stuff((112, 88, 54), "wood", gloss=.22)
    skin, _ = redraw(source_image("132_2"), [timber, Stuff((26, 22, 14), "wood", -7, .08)], seed=3, shading=.8)
    skin.height += 3 * noise(skin.height.shape, (7, 2), 3, 9)
    return grime(skin, .2, 4, (.08, .07, .04))


def end_skin():
    """Sawn end grain: yearly rings about a heart below the plank, and drying splits."""
    shape = (512, 512)
    u, v = grid(shape)
    away, turn = np.hypot(u - .5, v - 1.1), np.arctan2(u - .5, v - 1.1)
    away = away + .012 * noise(shape, (4, 4), 3, 2)
    rings = .5 + .5 * np.sin(away * 170)
    split = step(.93, 1, np.cos(turn * 26 + noise(shape, (3, 3), 2, 5))) * step(.35, .5, away)
    tone = .62 + .22 * rings + .07 * noise(shape, (60, 60), 2, 6) - .45 * split
    color = tint(np.broadcast_to(np.array((.50, .40, .26)), (*shape, 3)), tone)
    return Skin(color, 1.6 * rings - 5 * split, np.full(shape, .15))


def pole_skin():
    """Gray, weathered wood running up the pole."""
    skin, _ = redraw(source_image("267_7"), [Stuff((62, 60, 64), "wood", gloss=.16)], seed=8, upright=True, shading=.5)
    grain, _ = wood_grain(skin.height.shape, 21, upright=True)
    skin.color = tint(skin.color, grain ** 2 * 1.3)
    return grime(skin, .15, 2, (.06, .06, .04))


def plank(shell):
    """The source plank with worn, slightly wavy edges and sawn end grain."""
    half = np.ptp(shell.points, axis=0) / 2
    turn = np.radians([0, 30, 60, 90])
    corner = np.column_stack([np.cos(turn), np.sin(turn)]) * 2.6 - 2.6
    quarter = np.vstack([[0, -.5 * half[2] / half[1]], corner / half[1:]]) + (1, 1)
    quarter[0, 1] = .45
    ring = np.vstack([quarter, quarter[::-1] * (-1, 1), quarter * (-1, -1), quarter[::-1] * (1, -1), quarter[:1]])
    x = np.r_[-half[0], np.linspace(-half[0] + 1.6, half[0] - 1.6, 25), half[0]]
    side, top = np.sign(ring[:, 0]) * (np.abs(ring[:, 0]) > .9), np.sign(ring[:, 1])
    wave = 1.1 * np.sin(x[:, None] / 13 + side) * np.sin(x[:, None] / 31 + 2 * side) - .5
    y = ring[:, 0] * half[1] + side * (wave - 1.2 * (np.abs(x[:, None]) > half[0] - .5))
    z = ring[:, 1] * half[2] + .5 * np.sin(x[:, None] / 41 + y / 30) - top * (np.abs(x[:, None]) > half[0] - .5)
    points = np.dstack(np.broadcast_arrays(x[:, None], y, z))
    across = np.where(np.abs(ring[:, 0]) > .94, .91 + ring[:, 1] * .09, 0) + np.where(
        np.abs(ring[:, 0]) > .94, 0, .5 + y / 64)
    model = Model()
    model.add("plank", sheet(points, np.dstack(np.broadcast_arrays(.5 - x[:, None] / 256, across)), flip=True))
    for loop, way in ((points[0], (-1, 0, 0)), (points[-1], (1, 0, 0))):
        rows = cap(loop, np.array(way, float))
        rows[:, 6:] = rows[:, 1:3] / 64 + .5
        model.add("plank_end", rows)
    return model


def pole(shell):
    """The source pole as a rough-hewn round post with a few knots and a worn top."""
    low, high = shell.points[:, 2].min(), shell.points[:, 2].max()
    z = np.r_[np.linspace(low, high - 2.5, 15), high - .8, high]
    bend = np.column_stack([.5 * np.sin(z / 31), .5 * np.sin(z / 23 + 2), z])
    wide = np.ptp(shell.points, axis=0)[:2].mean() / 2 * .96
    knots = .06 * np.exp(-((z - 21) / 6) ** 2) + .05 * np.exp(-((z + 38) / 5) ** 2)
    radius = wide * (1 + .05 * np.sin(z / 8.3) + knots)
    radius[-2:] *= .93, .74
    model = Model()
    model.add("pole", sweep(bend, radius, 12, (.5, 168.0)))
    return model


def rope(shell):
    """The source's sagging rope as a smooth round one, its ends tucked into the binding on each post."""
    stations = np.unique(np.round(shell.points[:, 0]))
    middles = np.array([shell.points[np.abs(shell.points[:, 0] - x) < 2].mean(0) for x in stations])
    model = Model()
    path = resampled(middles, 61)
    past, down, size = TUCK.T
    first, last = (end + np.column_stack([way * past, 0 * past, -down]) for end, way in ((path[0], -1), (path[-1], 1)))
    radius = np.r_[size[::-1], np.full(len(path), 4.6), size]
    model.add("rope", sweep(np.vstack([first[::-1], path, last]), radius, 9, (1.0, 40.0)))
    return model


def coil(radius, low, high, turns, start=0.0):
    """A helix path around z."""
    turn = start + np.linspace(0, 2 * np.pi * turns, int(20 * turns) + 1)
    return np.column_stack([radius * np.cos(turn), radius * np.sin(turn), np.linspace(low, high, len(turn))])


def binding(_):
    """The source's rope collar as wound rope: an inner and an outer coil and a tucked end."""
    model = Model()
    for radius, low, high, turns, start in ((7.6, -3.6, 3.6, 2.6, 1.0), (12.0, -3.4, 3.4, 2.5, 0.0)):
        path = coil(radius, low, high, turns, start)
        size = 2.95 * np.minimum(1, .15 + np.minimum(np.arange(len(path)), np.arange(len(path))[::-1]) / 3)
        model.add("rope", sweep(path, size, 8, (1.0, 22.0)))
    tuck = resampled([(10, 7, 4), (13.5, 4, 3.5), (15, 0, 0), (14.6, -4, -4)], 9)
    model.add("rope", sweep(tuck, np.linspace(2.4, 1.8, 9), 7, (1.0, 22.0)))
    return model


FAMILY = Family(
    "rope_bridge",
    {"ncplak01": plank, "ncpole01": pole, "nc_rope": rope, "nc_ropek": binding},
    {"plank": plank_skin, "plank_end": end_skin, "pole": pole_skin,
     "rope": partial(rope_skin, 512, 3, (.54, .38, .23), (.09, .05, .02), 5)},
    {"plank": Look(glossiness=10, specular=.25), "plank_end": Look(glossiness=8, specular=.15),
     "pole": Look(glossiness=10, specular=.2), "rope": Look(glossiness=8, specular=.2)},
    reach=14.0, shade=.7)

if __name__ == "__main__":
    run(FAMILY, __doc__)
