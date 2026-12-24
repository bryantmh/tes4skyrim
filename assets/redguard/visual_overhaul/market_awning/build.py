"""Build the market awning: a carpet stretched from a wall over a bar on two leaning poles, its end hanging free."""
from functools import partial
from pathlib import Path
import sys

import numpy as np
from scipy.interpolate import PchipInterpolator

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE.parent / "town"), str(SOURCE)]

from joinery import Joiner, material, turned_over
from parts import sheet, sweep
from remodel import Family, Look, run
from scans import Stuff
from wagons.cloth import carpet

WOOD = Stuff("Wood067", .5, relief=2.0, contrast=1.2, gloss=.2, hue=.2)
#: The cloth's line from the wall over the bar to its hanging end, as (y, z).
LINE = np.array(((0, 144), (38.9, 104), (75.2, 72), (112, 48), (133.4, 40.4), (141, 30), (144, 8)), float)


def cloth(model):
    """The carpet: slack between its corners, creased where it is pulled, hemmed all round, seen from both sides."""
    long = np.r_[0, np.cumsum(np.linalg.norm(np.diff(LINE, axis=0), axis=1))]
    along, across = np.meshgrid(np.linspace(0, long[-1], 33), np.linspace(-1, 1, 25), indexing="ij")
    y, z = (PchipInterpolator(long, LINE[:, i])(along) for i in (0, 1))
    free = np.sin(np.pi * np.clip(along / long[4], 0, 1))
    z = z - 4.5 * free * (1 - across ** 2) + 1.1 * free * np.sin(9 * across + along / 40)
    hung = np.clip((along - long[4]) / (long[-1] - long[4]), 0, 1)
    y = y + 2.4 * hung * np.sin(11 * across + 1)
    x = 72 * across * (1 - .02 * free)
    spots, uv = np.dstack([x, y, z]), np.dstack([along / 144, (across + 1) / 2])
    top = sheet(spots, uv)
    top = top if top[:, 5].mean() > 0 else turned_over(top)
    under = turned_over(top)
    under[:, :3] += under[:, 3:6] * .9
    model.add("138_6", top)
    model.add("138_6", under, .72)
    for line in (spots[0], spots[-1], spots[:, 0], spots[:, -1]):
        model.add("cord", sweep(line, 1.0, 6, (.15, 14.0)))


def awning(shell):
    """The whole awning."""
    model = Joiner(seed=16, vary=.08)
    for side in (-1, 1):
        low, high = np.array((82.0 * side, 8.2, -70)), np.array((82.0 * side, 132, 56))
        model.board("wood", low, high, 11.4, 11.4, up=(1, 0, 0), bevel=2.6, stations=7, worn=.2)
        coil = np.linspace(0, 7 * np.pi, 40)
        model.add("cord", sweep(np.column_stack([side * 82 + side * (-8 + .74 * coil), 127 + 6.7 * np.cos(coil), 32 + 6.7 * np.sin(coil)]), 1.2, 6, (.5, 14.0)))
    model.add("wood", sweep([(x, 127 + .5 * np.sin(x / 30), 32 + .7 * np.cos(x / 41)) for x in np.linspace(-104, 104, 9)], (5.2, 5.6, 5.9, 6.0, 6.0, 5.9, 5.8, 5.6, 5.1), 10, (.4, 80.0)))
    for x in (-103.9, 103.9):
        model.rivets("wood", [(x, 127, 32)], (np.sign(x), 0, 0), 5.0)
    cloth(model)
    return model


SKINS = {"138_6": partial(carpet, "138_6"), "wood": partial(material, WOOD, (84, 40, 22), 1), "cord": partial(material, Stuff("Fabric030", .3, relief=1.4, gloss=.05), (112, 84, 54), 4, 256)}
LOOKS = {"wood": Look(glossiness=18, specular=.25), **dict.fromkeys(("138_6", "cord"), Look(glossiness=8, specular=.08))}
FAMILY = Family("market_awning", {"canaa002": awning}, SKINS, LOOKS, reach=30.0, shade=.55, thin=(.5, 1.2, 2.2, 2.4))

if __name__ == "__main__":
    run(FAMILY, __doc__)
