"""Build the bookcases and shelves: paneled ends, plank backs and molded tops, the post shelf and the wall shelf."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from joinery import Joiner, material, moved, shaped, turned_about
from remodel import Family, Look, run
from scans import Stuff

RED = Stuff("Wood067", relief=1.4, contrast=.95, gloss=.32, hue=.2)
GOLDEN = Stuff("Wood062", relief=1.4, contrast=1.1, gloss=.32, hue=.2)
SKINS = {"red": partial(material, RED, (116, 58, 35), 1), "golden": partial(material, GOLDEN, (142, 86, 40), 2),
         "dark": partial(material, RED, (66, 34, 22), 3), "plain": partial(material, RED, (84, 43, 27), 4)}


def paneled(model, corner, size, thick, axis):
    """A frame of four boards round a lighter panel, standing on `corner` (low x, y, z), `size` (across, tall), `thick` on `axis`."""
    across, stile = 1 - axis, .16 * min(size)

    def part(skin, near, far, inset, grain, **how):
        """One board between two (across, up) places, `inset` from both faces."""
        low, high = np.array(corner, float), np.array(corner, float)
        low[[across, 2]] += near
        high[[across, 2]] += far
        low[axis], high[axis] = low[axis] + inset, high[axis] + thick - inset
        model.box(skin, low, high, grain, **how)
    wide, tall = size
    part("red", (0, 0), (stile, tall), 0, 2, bevel=.9)
    part("red", (wide - stile, 0), (wide, tall), 0, 2, bevel=.9)
    for low, high in ((0, stile), (tall - stile, tall)):
        part("red", (stile - .2, low), (wide - stile + .2, high), .3, across, bevel=.9)
    part("golden", (stile - .5, stile - .5), (wide - stile + .5, tall - stile + .5), .22 * thick + 1.2, 2, bevel=.4)
    raised = 1.9 * stile
    part("golden", (raised, raised), (wide - raised, tall - raised), .7, 2, bevel=2.2)


def bookcase(shell, half, deep, tall, shelves, back):
    """A bookcase open to the front (y = 0), `half` its width, with `shelves` ((z, thickness), ...) over a paneled plinth."""
    model, side = Joiner(seed=int(half), vary=.08), 8.0
    floor, top = -tall, tall
    for low in (-half, half - side):
        paneled(model, (low, 2.0, floor), (deep - 2.0, 2 * tall - 7), side, 0)
        model.box("red", (low - .4, -.4, floor), (low + side + .4, 3.0, top - 6), 2, bevel=1.0)
    model.box("red", (-half - 1.5, -2.0, top - 7.5), (half + 1.5, deep + .5, top - 3), 0, bevel=1.4)
    for near, far in ((-1.0, .5 * deep), (.5 * deep, deep)):
        model.box("golden", (-half - .5, near, top - 3.4), (half + .5, far - .2, top), 0, bevel=.9)
    model.box("red", (-half - 1.2, -1.8, floor), (half + 1.2, 1.5, floor + 7), 0, bevel=1.2)
    for z, thick in shelves:
        for near, far in ((.6, .5 * back), (.5 * back, back)):
            model.box("red", (-half + side - .5, near, z - thick), (half - side + .5, far - .15, z), 0, bevel=.7)
    edges = np.linspace(-half + side, half - side, 9)
    for low, high in zip(edges, edges[1:]):
        model.box("golden", (low + .15, back, floor + 4), (high - .15, deep - .6, top - 6), 2, bevel=.6)
    base = shelves[-1][0] - shelves[-1][1]
    for low, high in ((-half + side, 0), (0, half - side)):
        paneled(model, (low, .3, floor + 6), (high - low, base - floor - 5.5), 5.0, 1)
    return model


def turned(model):
    """The bookcase turned to open toward -x, its back edge where the source has it."""
    for rows in model.rows.values():
        for part in rows:
            part[:, :3] = np.column_stack([part[:, 1], -part[:, 0], part[:, 2]])
            part[:, 3:6] = np.column_stack([part[:, 4], -part[:, 3], part[:, 5]])
    return model


def placed(shell, turn=False, **how):
    """A bookcase moved onto the source's place."""
    model = bookcase(shell, **how)
    model = turned(model) if turn else model
    for rows in model.rows.values():
        for part in rows:
            part[:, 0 if turn else 1] += shell.points[:, 0 if turn else 1].min()
    return model


def bent(shell):
    """Two bookcases meeting at a blunt corner, a post filling the gap between their backs."""
    model = Joiner(seed=7)
    for side in (-1, 1):
        half = bookcase(shell, half=106.0, deep=64.0, tall=112.0, shelves=((56, 8), (8, 8), (-40, 8)), back=48.0)
        for skin, parts in half.rows.items():
            for part in parts:
                turned_part = moved(turned_about(part[:, :8], -side * 10.9), (side * 104, -17, 0))
                model.rows.setdefault(skin, []).append(np.column_stack([turned_part, part[:, 8:]]))
    model.lay("red", shaped, ((-1, 4), (1, 4), (12.6, 67), (-12.6, 67)), -112, 111.6, 2, bevel=.5)
    return model


def post_shelf(shell):
    """Two broad boards let into a pair of square posts, pegged from the side."""
    model = Joiner(seed=4, vary=.12)
    for x in (-32, 28):
        model.box("dark", (x, 13.6, -36), (x + 4, 18, 20), 2, bevel=.5)
        for z in (-30, 14):
            model.rivets("plain", [(x + (0 if x < 0 else 4), 15.8, z)], (np.sign(x), 0, 0), .6)
    for bottom in (-32, 12):
        for low, high in ((-18, -2.2), (-2, 13.8)):
            model.box("plain", (-32, low, bottom + .9), (32, high, bottom + 4), 0, bevel=.45, stations=4)
        for x in (-29, 26.6):
            model.box("dark", (x, -16.5, bottom), (x + 2.4, 13.8, bottom + 1.2), 1, bevel=.3)
    return model


def wall_shelf(shell):
    """Two joined boards between breadboard ends."""
    model = Joiner(seed=6, vary=.1)
    for low, high in ((-16, -1), (-.8, 16)):
        model.box("plain", (-63, low, -2), (63, high, 2), 0, bevel=.6, stations=6)
    for x in (-68, 63.2):
        model.box("plain", (x, -16, -2.1), (x + 4.8, 16, 2.1), 1, bevel=.6)
        model.rivets("dark", [(x + 2.4, y, 2.0) for y in (-11, 0, 11)], (0, 0, 1), .8)
    return model


MODELS = {"nccase01": bent, "nccase03": partial(placed, half=128.0, deep=64.0, tall=112.0, shelves=((56, 8), (8, 8), (-40, 8)), back=48.0),
          "mg_shlf1": partial(placed, turn=True, half=112.0, deep=64.0, tall=112.0, shelves=((56, 8), (8, 8), (-40, 8)), back=48.0),
          "nccase02": partial(placed, half=104.0, deep=64.0, tall=80.0, shelves=((32, 8), (-16, 8)), back=48.0),
          "shelves": post_shelf, "ss_shelf": wall_shelf}
FAMILY = Family("bookcases", MODELS, SKINS, {name: Look(True, glossiness=45, specular=.55) for name in SKINS}, reach=30.0, shade=.6)

if __name__ == "__main__":
    run(FAMILY, __doc__)
