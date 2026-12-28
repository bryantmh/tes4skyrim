"""Build the palace cellar's open cask and the plank steps beside it."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from joinery import Joiner, hoop, material, staves
from parts import lathe
from remodel import Family, Look, run
from scans import Stuff

OAK = Stuff("Wood062", .5, relief=2.8, contrast=1.7, gloss=.2)
IRON = Stuff("Metal023", .5, relief=.5, contrast=.8, gloss=.45, hue=.3)
STAVE = Stuff("Wood067", .5, relief=2.4, contrast=1.7, gloss=.2, hue=.4)
#: The cask's outside (height, radius), foot to rim, a little fuller in the middle than its straight taper.
SIDE = tuple((z, 86.5 - 9.5 * z / 96 + 1.6 * (1 - (z / 96) ** 2)) for z in np.linspace(-96, 96, 9))
#: Each hoop's lower and upper edge.
HOOPS = ((-93, -87), (-79, -73), (74, 80), (88, 94))
#: The upper flight's treads (y at the far edge, height), the lower one's (x, height), and how high the landing lies.
UPPER, LOWER, LANDING = [(-192 + 32 * i, 136 - 24 * i) for i in range(7)], [(-32 - 32 * i, -56 - 24 * i) for i in range(3)], -32
FOOT = -128


def cask(shell):
    """An open cask on its broad end, wine standing a hand below its rim."""
    model = Joiner(seed=2)
    for rows, tint in staves(SIDE, 26, 18.0, seed=4, groove=1.8):
        model.add("stave", rows, tint)
    for low, high in HOOPS:
        model.add("iron", hoop([(z, r + 1.1) for z, r in SIDE], high, low, 1.4))
        for turn in (.3, .42):
            z, r = (low + high) / 2, np.interp((low + high) / 2, *np.transpose(SIDE)) + 2.5
            model.rivets("iron", [(r * np.cos(turn), r * np.sin(turn), z)], (np.cos(turn), np.sin(turn), 0), 1.1)
    model.add("wine", lathe((0, 0, 0), (0, 0, 1), ((64.0, 70.0), (64.0, .02)), 24, (1.0, 90.0)))
    return model


def tread(model, low, high, top, along):
    """A tread of two boards in the (x, y) box `low` to `high`, its face at `top`, the grain along the axis `along`."""
    across = 1 - along
    middle = (low[across] + high[across]) / 2
    for a, b in ((low[across], middle), (middle, high[across])):
        one, two = [0, 0, top - 4.5], [0, 0, top]
        one[along], two[along], one[across], two[across] = low[along], high[along], a + .25, b - .25
        model.box("plank", one, two, along, bevel=.8, stations=5)


def boarded(model, start, end, top, thick, low=FOOT):
    """Upright planks standing on the floor from `start` to `end` (x, y), `top` high, `thick` toward their left."""
    start, end = np.array(start, float), np.array(end, float)
    count = max(1, round(np.linalg.norm(end - start) / 15))
    way = (end - start) / count
    left = np.array([-way[1], way[0]]) / np.linalg.norm(way) * thick
    for number in range(count):
        a, b = start + way * (number + .015), start + way * (number + .985)
        corners = np.array([a, b, a + left, b + left])
        model.box("plank", (*corners.min(0), low), (*corners.max(0), top), 2, bevel=.7, stations=3)


def steps(shell):
    """Two flights of closed plank steps meeting at a landing, every tread and riser its own boards."""
    model = Joiner(seed=6, vary=.11)
    for y, top in UPPER:
        last = y == UPPER[-1][0]
        tread(model, (0, y), (128, y + 32), top, 0)
        for x in (3.2, 128):
            boarded(model, (x, y + .2), (x, y + 31.8), top - 4.6, 3.0)
        model.box("plank", (3.3, y + 28.4, (LANDING if last else top - 24) - .2), (124.7, y + 31.6, top - 4.6), 0, bevel=.7, stations=5)
    boarded(model, (128, -188.8), (0, -188.8), UPPER[0][1] - 4.6, 3.0)
    for left, right in ((32, 74.7), (74.7, 117.3), (117.3, 160)):
        tread(model, (0, left), (128, right), LANDING, 0)
    for x, top in LOWER:
        tread(model, (x, 32), (x + 32, 160), top, 1)
        model.box("plank", (x + .4, 35.3, max(top - 24, FOOT)), (x + 3.6, 156.7, top - 4.6), 1, bevel=.7, stations=5)
        for y in (35.2, 160):
            boarded(model, (x + 31.8, y), (x + .2, y), top - 4.6, 3.0)
    model.box("plank", (.4, 35.3, LOWER[0][1]), (3.6, 156.7, LANDING - 4.6), 1, bevel=.7, stations=5)
    boarded(model, (128, 32.2), (128, 159.8), LANDING - 4.6, 3.0)
    boarded(model, (127.8, 160), (.2, 160), LANDING - 4.6, 3.0)
    return model


SKINS = {"stave": partial(material, STAVE, (70, 35, 22), 1), "plank": partial(material, OAK, (126, 95, 61), 2), "iron": partial(material, IRON, (52, 48, 45), 3, 512),
         "wine": partial(material, Stuff("Concrete034", relief=.2, contrast=.3, gloss=.9), (34, 14, 16), 4, 256)}
LOOKS = {"stave": Look(True, 18, .3), "plank": Look(True, 14, .2), "iron": Look(True, 40, .7), "wine": Look(True, 110, 1.4)}
FAMILY = Family("casks", {"picask00": cask, "picaskst": steps}, SKINS, LOOKS, reach=45.0, shade=.65, thin=(1.2, 2.0, 3.0, 3.0))

if __name__ == "__main__":
    run(FAMILY, __doc__)
