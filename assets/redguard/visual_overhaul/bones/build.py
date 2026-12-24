"""Build the bones that lie about N'Gasta's isle: rib cages with dried flesh in them, and long bones, short and tall."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from joinery import Joiner, loft, patchy
from organic import finer, tusk
from refine import unit
from remodel import Family, Look, run
from scans import Stuff

BONE = Stuff("Concrete034", .6, relief=2.0, contrast=1.2, gloss=.35, hue=.25)
HIDE = Stuff("Ground048", .5, relief=1.6, contrast=.9, gloss=.25, hue=.2)
#: Each pair of ribs: height at the spine, how far it sinks to its front, half its width, share of the way round.
RIBS = ((11.2, 1.0, 5.2, 1), (9.2, 2.2, 8.6, 1), (7.0, 3.4, 10.8, 1), (4.7, 4.2, 11.8, 1), (2.3, 4.6, 12.0, 1), (-.2, 4.6, 11.8, 1), (-2.6, 6.2, 11.2, .80), (-4.9, 6.6, 10.4, .66), (-7.0, 6.2, 9.4, .52))
#: The spine from the neck down, and the breastbone, as (y, z).
SPINE = ((3.2, 14), (5.4, 11), (8.0, 7), (7.8, 2), (6.6, -3), (5.2, -9.4))
BREAST = ((-2.6, 12.4), (-5.4, 9.4), (-8.0, 5), (-9.2, 1.4), (-9.0, -1.2))
WAY = (1.0, 0, 0)


def on(line, z):
    """The y of a (y, z) `line` at height `z`."""
    line = np.array(line)[::-1]
    return np.interp(z, line[:, 1], line[:, 0])


def rib_path(side, high, sink, half, part, count=17, shrink=1.0):
    """One rib's middle line, from beside the spine round to the breastbone."""
    share = np.linspace(.03, part, count)
    turn = np.pi * share
    z = high - sink * np.sin(np.pi / 2 * share) ** 1.3 + (.9 * sink * np.clip(share - .78, 0, 1) / .22 * .35)
    back, front = on(SPINE, high) - .4, on(BREAST, high - sink)
    middle, deep = (back + front) / 2, (back - front) / 2
    return np.column_stack([side * half * shrink * np.sin(turn) ** .8, middle + deep * shrink * np.cos(turn), z])


def rib_cage(shell):
    """A rib cage: the spine, nine pairs of ribs, breastbone, collarbones and shoulder blades, dried flesh stretched inside."""
    model, spine = Joiner(seed=61, vary=.05), [((0, y, z), 1.0, 1.35) for y, z in SPINE]
    fine, _ = finer(spine, WAY, 12 * 5 + 1)
    for number in range(12):
        part = fine[5 * number:5 * number + 6]
        tusk(model, "bone", [(spot, thick * size, wide * size, way) for (spot, thick, wide, way), size in zip(part, (.7, 1.0, .82, .8, 1.0, .72))], 9, number, .06)
        place, way = part[2][0], unit(part[4][0] - part[1][0])
        back = np.cross(way, WAY)
        back = back * np.sign(back[1])
        tusk(model, "bone", [(place + back * .6, .3, .55, way), (place + back * 1.7 + way * .5, .22, .4, way), (place + back * 2.3 + way * .8, .1, .15, way)], 7, 40 + number, .06)
    for number, (high, sink, half, part) in enumerate(RIBS):
        for side in (-1, 1):
            path = rib_path(side, high, sink, half, part)
            out = path - (0, path[:, 1].mean(), 0)
            sizes = np.interp(np.linspace(0, 1, len(path)), (0, .15, .8, 1), (.42, .5, .46, .34))
            tusk(model, "bone", [(spot, .62 * size, 1.45 * size, np.cross(unit(np.gradient(path, axis=0)[i]), unit(out[i]))) for i, (spot, size) in enumerate(zip(path, sizes))], 8, 60 + 2 * number + side, .05)
    breast, _ = finer([((0, y, z), .45, wide) for (y, z), wide in zip(BREAST, (1.9, 1.3, 1.2, 1.1, .4))], WAY, 11)
    tusk(model, "bone", breast, 12, 90, .08)
    for side in (-1, 1):
        collar, _ = finer([((side * x, y, z), thick, thick * 1.15) for x, y, z, thick in ((1.2, -3.0, 12.6, .75), (5, -3.6, 13.4, .5), (10, -.8, 13.6, .5), (14.8, 2.0, 13.0, .8))], (0, 1, 0), 13)
        tusk(model, "bone", collar, 9, 92 + side, .06)
        blade, _ = finer([((side * x, y, z), .32, wide) for x, y, z, wide in ((12.6, 4.6, 11.4, 1.0), (10.6, 7.4, 9.2, 3.0), (8.6, 8.9, 6.0, 2.8), (7.0, 8.6, 1.4, 1.0), (6.7, 8.3, .4, .3))], (side * 1.0, -.55, .55), 15)
        tusk(model, "bone", blade, 14, 95 + side, .05)
        ridge, _ = finer([((side * x, y, z), thick, thick) for x, y, z, thick in ((14.4, 3.4, 12.4, .8), (11, 7.6, 10.6, .5), (7.4, 9.6, 8.6, .35))], (0, 0, 1), 9)
        tusk(model, "bone", ridge, 8, 98 + side, .06)
    lining(model)
    return model


def lining(model):
    """The dried flesh inside the ribs, drawn in between them and torn open below."""
    loops, high = [], np.linspace(10.8, -8.6, 24)
    ribs = np.array(RIBS)
    for z in high:
        half = np.interp(z, ribs[::-1, 0] - .5 * ribs[::-1, 1], ribs[::-1, 2])
        near = np.exp(-(np.abs(z - (ribs[:, 0] - .5 * ribs[:, 1])).min() / .8) ** 2)
        turn = np.linspace(0, 2 * np.pi, 40, endpoint=False)
        back, front = on(SPINE, z) - 1.4, on(BREAST, z) + .9
        tuck = .86 + .06 * near + .012 * np.sin(5 * turn + z)
        lift = 4.5 * np.clip((-z - 1) / 8, 0, 1) * np.clip(-np.cos(turn), 0, 1)
        loops.append(np.column_stack([half * tuck * np.sin(turn), (back + front) / 2 + (back - front) / 2 * np.cos(turn) * tuck, z + lift]))
    model.lay("flesh", loft, np.array(loops), crease=70.0, tile=20.0)


def long_bone(shell, half, seed):
    """A long bone lying along x: a slim shaft, a ball and neck at its thick end, two knuckles at the other."""
    model, ends = Joiner(seed=seed, vary=.03), half / 14
    line = [((-half + .3, 0, 0), .75, .8), ((-half + 1.0 * ends, .0, 0), .95, 1.0), ((-half + 3.0 * ends, .1, .1), .72, .8), ((-.35 * half, .25, .2), .62, .68), ((.2 * half, .2, .15), .8, .85),
            ((half - 5 * ends, 0, 0), 1.05, 1.15), ((half - 2.4 * ends, 0, -.1), 1.5, 1.7), ((half - .9 * ends, 0, 0), 1.35, 1.75), ((half - .2, 0, 0), .5, .8)]
    fine, _ = finer(line, (0, 1, 0), 36)
    tusk(model, "bone", fine, 14, seed, .09)
    for side in (-1, 1):
        for spot, size in (((half - 1.5 * ends, side * 1.0, -.2), 1.0), ((-half + .9 * ends, side * .45, .1), .62)):
            knob = [(np.array(spot) + (step * size * .95, 0, 0), size * wide, size * wide, (0, 1, 0)) for step, wide in ((-1, .12), (-.8, .6), (-.35, .95), (.2, 1.0), (.7, .7), (1, .12))]
            tusk(model, "bone", knob, 10, seed + side, .04)
    return model


SKINS = {"bone": partial(patchy, BONE, (186, 154, 114), (((212, 184, 148), .25, .6), ((104, 72, 46), .24, .6)), 5, 1024, .35, (6, 6), 1.2),
         "flesh": partial(patchy, HIDE, (118, 66, 48), (((158, 104, 80), .25, .6), ((62, 34, 26), .30, .6)), 6, 1024, .3, (7, 7), .9)}
LOOKS = {"bone": Look(glossiness=35, specular=.4), "flesh": Look(True, glossiness=35, specular=.4)}
FAMILY = Family("bones", {"ncchest": rib_cage, "ncbone01": partial(long_bone, half=14.0, seed=71), "ncbone02": partial(long_bone, half=27.0, seed=72)}, SKINS, LOOKS, reach=5.0, shade=.6, thin=.04)

if __name__ == "__main__":
    run(FAMILY, __doc__)
