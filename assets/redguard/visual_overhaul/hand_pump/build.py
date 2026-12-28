"""Build the hand pump: a rusted pipe bent over into a spout, its iron foot, flange and lever."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from joinery import Joiner, loft, patchy, rivet
from parts import beam, lathe, resampled, sweep
from remodel import Family, Look, run
from scans import Stuff

IRON = Stuff("Metal021", .5, relief=1.8, contrast=1.2, gloss=.35, hue=.2)
CAST = Stuff("Metal023", .5, relief=1.4, contrast=1.1, gloss=.4, hue=.2)
#: The pipe's middle line from the foot to the spout's mouth, as (x, z).
PIPE = ((-1.6, -31), (-1.6, 12), (-1.6, 20.5), (-3.0, 24.6), (-6.6, 27.2), (-11.5, 27.6), (-17.2, 27.4), (-20.2, 25.6), (-22.6, 22.2), (-24.2, 19.6))
#: The foot's and the flange's five corners, as (x, y).
CORNERS = ((-10, 0), (-5, -7), (3, -4.2), (3, 4.2), (-5, 7))


def slab(model, stations):
    """A five-cornered casting through (height, share of the full width) stations, its corners rounded."""
    corners = np.array(CORNERS, float) - (-2.8, 0)
    before, after = np.roll(corners, 1, 0), np.roll(corners, -1, 0)
    shape = np.concatenate([[c + (b - c) * .16, c + (b - c) * .03 + (a - c) * .03, c + (a - c) * .16] for b, c, a in zip(before, corners, after)])
    model.lay("iron", loft, [np.column_stack([shape * share + (-2.8, 0), np.full(len(shape), z)]) for z, share in stations], crease=40.0)


def pump(shell):
    """The whole pump."""
    model = Joiner(seed=41, vary=.04)
    slab(model, ((-34, .98), (-33.6, 1), (-32.8, 1), (-32.2, .93), (-31.4, .74), (-30, .62), (-29.4, .56)))
    slab(model, ((1.7, .96), (2, 1), (4.7, 1), (5.1, .95)))
    line = resampled(np.array([(x, 0, z) for x, z in PIPE], float), 40)
    model.add("rust", sweep(line, 3.9, 14, (1.0, 48.0), up=(0, 1, 0)))
    for low, high, radius in ((-30, -27.6, 4.7), (.2, 1.9, 4.9), (4.9, 6.8, 4.8), (17.6, 20.0, 4.6)):
        ring = ((low, 3.6), (low + .1, radius - .3), (low + .4, radius), (high - .4, radius), (high - .1, radius - .3), (high, 3.6))
        model.add("rust", lathe((-1.6, 0, 0), (0, 0, 1), ring, 14, (1.0, 48.0)))
    way = line[-1] - line[-2]
    model.add("rust", lathe(line[-1], way, ((-1.6, 3.7), (-1.4, 4.6), (.3, 4.7), (.6, 4.3), (.5, 3.2), (.3, 3.0)), 14, (1.0, 48.0)))
    model.add("dark", lathe(line[-1], way, ((.25, 3.3), (.2, .01)), 12, (1.0, 40.0)))
    for turn in np.radians((36, 108, 180, 252, 324)):
        model.add("iron", rivet((-2.8 + 6.1 * np.cos(turn), 5.0 * np.sin(turn), 4.9), (0, 0, 1), .75, 6))
    lever(model)
    return model


def lever(model):
    """The lever: a flat iron bar from its fork on the pipe up to a worn grip, and the pin it turns on."""
    for side in (-1, 1):
        cheek = ((.4, 6.6), (4.4, 8.2), (5.0, 11.6), (.4, 11.4))
        model.lay("iron", loft, [[(x, side * 2.6 + out, z) for x, z in cheek] for out in (-.45, .45)], crease=30.0)
    model.add("iron", lathe((3.3, 0, 9.9), (0, 1, 0), ((-3.6, .01), (-3.6, 1.0), (-3.1, 1.2), (3.1, 1.2), (3.6, 1.0), (3.6, .01)), 10, (.4, 40.0)))
    bar = resampled(np.array(((.8, 0, 6.8), (3.3, 0, 9.9), (9, 0, 18.4), (16.4, 0, 27.4), (18.6, 0, 28.8), (22, 0, 30.4), (27, 0, 32.2)), float), 18)
    size = np.interp(np.arange(18), (0, 2, 11, 13, 17), (1.0, 1.15, .95, 1.0, 1.1))
    model.add("iron", sweep(bar, size, beam(1.5, 1.5, .5), (.4, 48.0), up=(0, 1, 0)))
    model.add("iron", lathe(bar[-1], bar[-1] - bar[-2], ((-.8, 1.4), (-.4, 1.9), (.4, 1.9), (.9, 1.2), (1.0, .01)), 10, (.4, 40.0)))


SKINS = {"rust": partial(patchy, IRON, (68, 50, 46), (((96, 58, 40), .26, .6), ((92, 90, 88), .18, .6), ((40, 30, 28), .24, .6)), 1, 1024, .3, (9, 9), .5),
         "iron": partial(patchy, CAST, (78, 77, 78), (((92, 66, 48), .16, .6), ((52, 52, 56), .25, .5)), 2, 1024, .3, (8, 8), .6), "dark": partial(patchy, IRON, (14, 13, 12), (), 3, 128)}
LOOKS = {"rust": Look(glossiness=35, specular=.5), "iron": Look(glossiness=45, specular=.7, mirror=.12), "dark": Look()}
FAMILY = Family("hand_pump", {"pump": pump}, SKINS, LOOKS, reach=9.0, shade=.6, thin=.08)

if __name__ == "__main__":
    run(FAMILY, __doc__)
