"""Build the temple's hanging braziers: a stone bowl on three gold chains with a knob below, and the gold hook on the wall."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from joinery import Joiner, material, turned_about
from parts import lathe, sheet, sweep
from remodel import Family, Look, run
from scans import Stuff
from skins import noise

STONE = Stuff("Granite001A", .5, relief=1.4, contrast=.7, gloss=.25, hue=.15)
GILT = Stuff("Metal007", .6, relief=1.6, contrast=1.2, gloss=.6)
#: The bowl from the knob up over its lip, as (height, radius); the dark band the source paints is a groove cut round it.
BOWL = ((-46.4, 3.0), (-45, 7), (-42.4, 14.6), (-39, 21.4), (-34.6, 25.6), (-30, 27.6), (-24.6, 28.7), (-23.6, 28.8), (-23.2, 27.7), (-20, 27.9), (-19.6, 29.2), (-17.4, 30),
        (-16.4, 31.6), (-15.4, 32), (-10.4, 32.3), (-9.2, 31.8), (-8.7, 30.6), (-9.2, 29.2))


def brazier(shell):
    """The brazier, its bowl filled with ash and dead coals."""
    model, turn = Joiner(seed=8, vary=.05), np.linspace(0, 2 * np.pi, 33)
    model.add("stone", lathe((0, 0, 0), (0, 0, 1), BOWL, 32, (3.0, 60.0)))
    out = np.array((29.3, 25, 20, 14.5, 9, 4, .1))
    rough = noise((64, 64), (7, 7), 3, 6)
    x, y = out[:, None] * np.cos(turn), out[:, None] * np.sin(turn)
    z = (-9.4 - 8.4 * (1 - (out / 29.3) ** 2))[:, None] + 1.5 * rough[(x + 32).astype(int) % 64, (y + 32).astype(int) % 64] * (out < 27)[:, None]
    model.add("ash", sheet(np.dstack([x, y, z]), np.dstack([x, y]) / 50, flip=True))
    model.add("gold", lathe((0, 0, 0), (0, 0, 1), ((-59, .05), (-58.4, 1.6), (-56.6, 4.4), (-54, 6), (-51, 6.2), (-48.6, 5.2), (-47.2, 3.6), (-46.8, 4.4), (-45.8, 4.6), (-45.2, 3.6)), 18, (1.0, 40.0)))
    for degrees in (30, 150, 270):
        x, y = np.cos(np.radians(degrees)), np.sin(np.radians(degrees))
        model.add("gold", turned_about(sweep([(27.6 + 3.2 * np.cos(t), 0, -8 + 3.4 * np.sin(t)) for t in np.linspace(-.6, np.pi + .6, 11)], .95, 8, (.2, 20.0)), degrees))
        model.chain("gold", (28 * x, 28 * y, -5.4), (1.4 * x, 1.4 * y, 52.6), .8, 4.0, 2.2)
    model.add("gold", sweep([(3.4 * np.cos(t), 0, 54.6 + 3.8 * np.sin(t)) for t in np.linspace(0, 2 * np.pi, 17)], 1.0, 8, (.4, 20.0)))
    return model


def hook(shell):
    """The corner bracket: two square bars from the walls meeting in a pointed knob."""
    model = Joiner(seed=9, vary=.04)
    model.board("gold", (-25, 10, 0), (9, 10, 0), 9.4, 7.6, bevel=1.1, stations=4, worn=.12)
    model.board("gold", (10, -25, 0), (10, 9, 0), 9.4, 7.6, bevel=1.1, stations=4, worn=.12)
    model.add("gold", lathe((15, 15, 0), (0, 0, 1), ((-12, .05), (-11, 1.6), (-8.6, 4.2), (-6, 8.2), (-4.2, 10.2), (-3.2, 10.8), (3.2, 10.8), (4.2, 10.2), (6, 8.2), (8.6, 4.2), (11, 1.6), (12, .05)), 16, (1.5, 40.0)))
    return model


SKINS = {"stone": partial(material, STONE, (84, 84, 83), 1), "gold": partial(material, GILT, (138, 104, 26), 2, 512), "ash": partial(material, Stuff("Rock030", .3, relief=3.0, contrast=1.2, gloss=.06), (48, 50, 54), 3, 512)}
LOOKS = {"stone": Look(glossiness=24, specular=.35), "gold": Look(glossiness=60, specular=1.0, mirror=.5), "ash": Look(glossiness=6, specular=.05)}
FAMILY = Family("temple_braziers", {"t_braze": brazier, "t_holder": hook}, SKINS, LOOKS, reach=10.0, shade=.6, thin=(.25, .8, 1.5, 1.6))

if __name__ == "__main__":
    run(FAMILY, __doc__)
