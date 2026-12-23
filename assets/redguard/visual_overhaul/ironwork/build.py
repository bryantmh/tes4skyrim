"""Build the harbor's small ironwork: the two forged sign brackets and the tower bell with its clapper."""
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from cage_sculpt import frame, spline
from statue import Statue, run

STEEL = "textures" + chr(92) + "cubemaps" + chr(92) + "shinydull_e.dds"
#: The bell's outline as (height, radius) from its lip to its crown
OUTLINE = np.array(((-31, 43), (-27, 41.6), (-20, 37.6), (-11, 34), (0, 32), (10, 30.6), (20, 27.6), (27, 23.8), (31, 19), (34, 12)))


def forged_bar(brush, path, half, turns=0.0):
    """A square bar with worn corners along `path`, twisted by `turns` over its middle third."""
    line = spline(path, steps=14)
    for i, (start, end) in enumerate(zip(line, line[1:])):
        share = np.clip(3 * (i + .5) / (len(line) - 1) - 1, 0, 1)
        side, up, way = frame(end - start)
        turn = 2 * np.pi * turns * share
        rows = np.array([np.cos(turn) * side + np.sin(turn) * up, np.cos(turn) * up - np.sin(turn) * side, way])
        piece = brush.local((start + end) / 2, rows)
        piece.slab((0, 0, 0), (*half, np.linalg.norm(end - start) / 2 + .3), rounding=.5, k=.15)


def collar(brush, at, way, half, long=1.6):
    """A band forged around a bar at `at`."""
    brush.local(at, frame(way)).slab((0, 0, 0), (*half, long), rounding=.7, k=.4)


def hook_bracket(brush):
    """A riveted wall plate, a pyramid boss, and a bowed bar with a flared end."""
    brush.clay.dist[:] = 1e3
    brush.slab((-62.6, 11.5, -16), (1.4, 11.5, 16), rounding=1.0, k=.3)
    for y in (4, 19):
        for z in (-27.5, -4.5):
            brush.ball((-61, y, z), (1.9, 2.3, 2.3), k=.3, material=.5)
    for step in range(24):
        t = step / 23
        brush.slab((-61.5 + 11.5 * t, 11.5, -15.5 + 4.5 * t), (1.6, 7.4 - 4.2 * t, 10.6 - 6.6 * t), rounding=.8, k=.5)
    path = [(-52, 11.5, -11), (-28, 11.5, -3.6), (-4, 11.5, .6), (13, 11.5, 1.2), (29, 11.5, -1.6), (43, 11.5, -6), (57, 11.5, -10.8)]
    forged_bar(brush, path, (2.5, 3.1))
    collar(brush, (-47.5, 11.5, -9.6), (24, 0, 7.4), (3.7, 4.4))
    collar(brush, (52.5, 11.5, -9.3), (14, 0, -4.6), (3.6, 4.3))
    for step in range(16):
        t = step / 15
        brush.slab((55.5 + 6 * t, 11.8, -10.4 - 1.1 * t), (1.3, 2.8 + 4.8 * t ** 1.6, 3.2 + 2.1 * t), rounding=.8, k=.5)
    brush.ball((63, 12, -11.5), (2.2, 4.5, 3.2), k=1.2)
    brush.rough(.10, 12, 1)
    brush.rough(.04, 4, 2)


def spear_bracket(brush):
    """A straight bar, twisted along its middle, with a leaf-shaped point behind a collar."""
    brush.clay.dist[:] = 1e3
    forged_bar(brush, [(-79, 3.6, -6.4), (-36, 3.6, -6.4), (6, 3.6, -6.4), (50, 3.6, -6.4)], (2.5, 2.8), turns=1.0)
    collar(brush, (-76.5, 3.6, -6.4), (1, 0, 0), (3.6, 3.9))
    collar(brush, (48.5, 3.6, -6.4), (1, 0, 0), (3.7, 4.0))
    x, y, z = (brush.points - (0, 4, -6.4)).T
    wide = np.interp(x, (50, 54.5, 64.5), (2.6, 6.4, .2))
    leaf = np.maximum((np.abs(z) + 1.5 * np.abs(y) - wide) * .62, np.maximum(50 - x, x - 64.5))
    brush.clay.blend(np.arange(len(x)), leaf * brush.size, .5 * brush.size)
    brush.rough(.10, 12, 1)
    brush.rough(.04, 4, 2)


def cast_bell(brush):
    """The bell: a flared lip, moldings at the lip, waist and shoulder, a hollow inside and an iron clapper."""
    x, y, z = brush.points.T
    out = np.hypot(x, y)
    smooth = spline(OUTLINE, steps=6)
    radius = np.interp(z, smooth[:, 0], smooth[:, 1])
    for at, high, wide in ((-26.5, 1.3, 1.3), (-22.5, .9, .9), (-4, .7, .8), (-1.4, 1.1, .9), (1.2, .7, .8), (20.5, 1.0, 1.0), (24, .7, .7)):
        radius = radius + high * np.exp(-((z - at) / wide) ** 2)
    shell = np.maximum((out - radius) * .85, np.maximum(z - 34, -31 - z))
    wall = np.interp(z, (-31, -24, -10, 22, 27), (2.6, 5.4, 3.6, 3.2, 30))
    hollow = np.maximum((out - np.interp(z, smooth[:, 0], smooth[:, 1]) + wall) * .85, z - 28)
    brush.clay.dist[:] = np.maximum(shell, -hollow) * brush.size
    brush.tube([(0, 0, 29), (0, 0, 24)], (3.2, 2.4), k=.8)
    brush.tube([(0, 0, 26), (0, 0, -18)], (1.5, 2.1), k=.3, smooth=False)
    brush.ball((0, 0, -20), (6, 6, 6.6), k=1)
    brush.tube([(0, 0, -24), (0, 0, -30)], (2.2, 1.5), k=1, smooth=False)
    brush.rough(.12, 16, 1)
    brush.rough(.03, 4, 2)


def tones(points):
    """(cloth, gold, shade) of iron throughout."""
    return np.tile((0.0, .1, 0.0), (len(points), 1))


def bell_tones(points):
    """The bell's tones: its hollow is dark behind the lip, the clapper bare."""
    out = np.hypot(points[:, 0], points[:, 1])
    wall = np.interp(points[:, 2], OUTLINE[:, 0], OUTLINE[:, 1]) - 2
    return np.stack([0 * out, .1 + .5 * (out < 9), .75 * ((out < wall) & (out > 9) & (points[:, 2] > -29))], 1)


IRON = {"paint": "iron", "cube": STEEL, "glossiness": 55.0, "specular": 1.0, "texture": 1024}
STATUES = {"signhg01": Statue((hook_bracket,), tones, size=8.0, triangles=2200, **IRON),
           "signhg02": Statue((spear_bracket,), tones, size=8.0, triangles=1600, **IRON),
           "bell": Statue((cast_bell,), bell_tones, size=8.0, triangles=5000, reach=320.0, **IRON)}

if __name__ == "__main__":
    run("ironwork", STATUES, __doc__)
