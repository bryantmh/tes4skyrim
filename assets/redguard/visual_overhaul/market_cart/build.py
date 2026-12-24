"""Build the market hand cart: a shallow plank box on two legs, a carpet thrown over its ridge pole, a pull bar in front."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE.parent / "town"), str(SOURCE)]

from joinery import Joiner, material, turned_over
from parts import lathe, sheet, sweep
from remodel import Family, Look, run
from scans import Stuff
from wagons.cloth import carpet

PINE = Stuff("Wood062", .5, relief=2.2, contrast=1.35, gloss=.2, hue=.2)
#: The box, floor to rim: its low and high corners, and the wider rim that lies on it.
LOW, HIGH = (-62.4, -195.2, -37.7), (65.6, 60.8, -5.7)
RIM_LOW, RIM_HIGH = (-74.5, -211.2, -5.7), (77.5, 76.8, 2.3)
MIDDLE = -2.1


def box(model):
    """The plank box: its floor, two boards to a side, corner posts, and the broad mitered rim."""
    for number in range(8):
        left = LOW[0] + 16 * number
        model.box("pine", (left + .2, LOW[1] + 1, LOW[2]), (left + 15.8, HIGH[1] - 1, LOW[2] + 3), 1, bevel=.5, stations=4)
    for low, high in ((LOW[2], LOW[2] + 15.6), (LOW[2] + 16, HIGH[2])):
        for x in (LOW[0], HIGH[0] - 3.4):
            model.box("pine", (x, LOW[1], low), (x + 3.4, HIGH[1], high), 1, bevel=.6, stations=5)
        for y in (LOW[1], HIGH[1] - 3.4):
            model.box("pine", (LOW[0] + 3.5, y, low), (HIGH[0] - 3.5, y + 3.4, high), 0, bevel=.6, stations=4)
    for x, y in ((x, y) for x in (LOW[0] + 5.6, HIGH[0] - 5.6) for y in (LOW[1] + 5.6, HIGH[1] - 5.6)):
        model.box("pine", (x - 2.1, y - 2.1, LOW[2] + 3), (x + 2.1, y + 2.1, HIGH[2]), 2, bevel=.4)
    for number in range(9):
        front = RIM_LOW[1] + 32 * number
        model.box("pine", (RIM_LOW[0], front + .2, RIM_LOW[2] + .4), (RIM_HIGH[0], front + 31.8, RIM_HIGH[2]), 0, bevel=1.0, stations=5)
        for x in (LOW[0] + 1.7, HIGH[0] - 1.7):
            model.rivets("iron", [(x, front + share, RIM_HIGH[2]) for share in (8, 24)], (0, 0, 1), .9)


def frame(model):
    """The legs, the crossbar the cart hangs on, the shaft and its grip, and the two posts with the ridge pole."""
    for x in (-66, 69.9):
        model.box("pine", (x - 4, 64.1, -72.8), (x + 4, 72.1, -5.8), 2, bevel=1.0, stations=4)
        model.board("pine", (x, 66, -44), (x, 44, -20), 5, 3.4, up=(1, 0, 0), bevel=.6)
        model.rivets("iron", [(x + side * 4, 68, z) for side in (-1, 1) for z in (-12, -20)], (1, 0, 0), 1.0)
    model.box("oldpine", (-83.6, -147.2, -49.6), (85.8, -139.2, -37.9), 0, bevel=1.0, stations=6)
    for x in (-81, 83):
        model.add("iron", lathe((x, -143.2, -43.8), (1, 0, 0), ((-2, 6.2), (-1.6, 7.0), (1.6, 7.0), (2, 6.2)), 12, (.6, 30.0)))
    model.box("oldpine", (-9.1, 40, -29.7), (6.9, 194, -21.7), 1, bevel=1.4, stations=5)
    for y in (70, 186):
        model.box("iron", (-9.8, y - 2.4, -30.4), (7.6, y + 2.4, -21.0), 0, bevel=.4)
    for low, high in (((-33.1, 192.6, -29.7), (-13, 216.6, -21.7)), ((10.8, 192.6, -29.7), (30.9, 216.6, -21.7))):
        model.box("oldpine", low, high, 0, bevel=1.6)
    model.box("oldpine", (-13.4, 192.6, -29.7), (11.2, 199.6, -21.7), 0, bevel=1.2)
    model.box("oldpine", (-13.4, 209.6, -29.7), (11.2, 216.6, -21.7), 0, bevel=1.2)
    for y in (-191.2, 56.8):
        model.box("pine", (MIDDLE - 4, y - 4, 2), (MIDDLE + 4, y + 4, 126), 2, bevel=.9, stations=5)
        for way in (-1, 1):
            model.board("pine", (MIDDLE + way * 17, y, 2.5), (MIDDLE + way * 3, y, 24), 4.4, 4, up=(0, 1, 0), bevel=.6)
    model.box("pine", (MIDDLE - 4, -197, 125.2), (MIDDLE + 4, 62.6, 132.4), 1, bevel=1.2, stations=6)


def awning(model):
    """The carpet lying over the ridge pole and down to the rim on both sides, sagging and hemmed with cord."""
    along, across = np.meshgrid(np.linspace(0, 1, 27), np.linspace(-1, 1, 37))
    out = np.abs(across)
    x = MIDDLE + across * 74.6
    z = 133.6 - 128.4 * out - 4.0 * np.sin(np.pi * out) * (.75 + .25 * np.cos(2 * np.pi * along))
    z += 1.5 * np.sin(17 * along + 4 * out) * np.sin(np.pi * np.minimum(out, .96)) + 1.0 * np.sin(31 * along) * out ** 2
    y0, y1 = -211.2 + 15.5 * (1 - out), 76.8 - 15.5 * (1 - out)
    y = y0 + (y1 - y0) * along
    spots = np.dstack([x, y, z])
    for half in (across <= 1e-9, across >= -1e-9):
        rows = np.flatnonzero(half[:, 0])
        page = np.dstack([along[rows], out[rows]])
        top = sheet(spots[rows], page)
        top = top if top[:, 5].mean() > 0 else turned_over(top)
        model.add("carpet", top)
        under = turned_over(top)
        under[:, :3] += under[:, 3:6] * .9
        model.add("carpet", under, .7)
    for line in (spots[0], spots[-1], spots[:, 0], spots[:, -1]):
        model.add("cord", sweep(line, 1.1, 6, (.15, 14.0)))
    for x_, y_ in ((MIDDLE - 74, -207), (MIDDLE - 74, 73), (MIDDLE + 77, -207), (MIDDLE + 77, 73)):
        model.add("iron", lathe((x_, y_, 2), (0, 0, 1), ((0, 1.6), (4.6, 1.6), (5.2, 2.6), (6.2, 2.4), (6.6, .05)), 8, (.3, 20.0)))


def cart(shell):
    """The whole cart."""
    model = Joiner(seed=12, vary=.1)
    box(model)
    frame(model)
    awning(model)
    return model


SKINS = {"pine": partial(material, PINE, (126, 84, 56), 1), "oldpine": partial(material, PINE, (76, 46, 26), 2), "iron": partial(material, Stuff("Metal023", .5, relief=1.0, contrast=.9, gloss=.42, hue=.3), (56, 52, 49), 3, 256),
         "carpet": partial(carpet, "138_3"), "cord": partial(material, Stuff("Fabric030", .3, relief=1.4, gloss=.05), (92, 60, 32), 4, 256)}
LOOKS = {**dict.fromkeys(("pine", "oldpine"), Look(glossiness=16, specular=.25)), "iron": Look(glossiness=40, specular=.7), **dict.fromkeys(("carpet", "cord"), Look(glossiness=8, specular=.08))}
FAMILY = Family("market_cart", {"mkcart1": cart}, SKINS, LOOKS, reach=35.0, shade=.6, thin=(.8, 1.4, 2.2, 2.4))

if __name__ == "__main__":
    run(FAMILY, __doc__)
