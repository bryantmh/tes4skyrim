"""Build the cask tap: a pewter spout and brass collar on an oak bung, with a wooden key that turns it."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from joinery import Joiner, loft, material, rivet
from parts import lathe, resampled, sweep
from remodel import Family, Look, run
from scans import Stuff

OAK = Stuff("Wood051", .5, relief=1.8, contrast=1.0, gloss=.25)
METAL = Stuff("Metal009", .5, relief=1.2, contrast=.9, gloss=.55, hue=.2)
#: The middle of the bung, across and up.
HUB = np.array((0, 0, -2.4))


def tap(shell):
    """The whole tap, its spout toward +y."""
    model, way = Joiner(seed=81, vary=.04), (0, 1, 0)
    for low, high in ((-11.4, -4.2), (-4.0, 4.0), (4.2, 11.4)):
        turn = np.linspace(np.arcsin(low / 11.4) + .02, np.arcsin(high / 11.4) - .02, 9)
        rim = np.column_stack([11.4 * np.cos(turn), 11.4 * np.sin(turn)])
        outline = np.vstack([rim, rim[::-1] * (-1, 1)])
        model.lay("oak", board_of, outline, crease=30.0, tile=24.0)
    model.add("pewter", lathe(HUB, way, ((-6.2, 5.6), (-5.8, 6.4), (-3.4, 6.4), (-3.0, 5.9)), 20, (2.0, 20.0)))
    model.add("brass", lathe(HUB, way, ((-3.2, 6.0), (-2.9, 6.8), (-.9, 6.8), (-.4, 6.3), (-.2, 5.2), (-.4, 4.2), (.4, 3.6)), 20, (2.0, 20.0)))
    for turn in np.radians(np.arange(5) * 72 + 18):
        model.add("pewter", rivet(HUB + (5.5 * np.cos(turn), -.55, 5.5 * np.sin(turn)), way, .7, 8))
    line = resampled(np.array([(0, -.6, -2.2), (0, 3.6, -2.2), (0, 6.0, -2.7), (0, 7.9, -4.2), (0, 8.4, -6.4), (0, 8.2, -8.9)]), 16)
    model.add("pewter", sweep(line, np.interp(np.arange(16), (0, 2, 12, 15), (3.5, 3.0, 2.6, 2.5)), 14, (1.0, 20.0)))
    model.add("pewter", lathe(line[-1], line[-1] - line[-2], ((-.9, 2.5), (-.7, 3.0), (.3, 3.0), (.55, 2.7), (.4, 1.9), (-1.2, 1.7), (-1.3, .02)), 14, (1.0, 20.0)))
    key(model)
    return model


def board_of(outline, seed, crease, tile):
    """One plank of the round bung, its face toward +y."""
    return loft([np.column_stack([outline[:, 0] * s, np.full(len(outline), y), outline[:, 1] * s + HUB[2]]) for y, s in ((-10.4, .97), (-10.0, 1), (-6.4, 1), (-6.0, .97))], seed, crease=crease, tile=tile)


def key(model):
    """The key: a pewter boss on the collar, a brass stem, and a turned wooden grip lying across it."""
    foot = np.array((0, -3.0, 0))
    model.add("pewter", lathe(foot, (0, 0, 1), ((2.6, 2.1), (4.0, 2.1), (4.4, 1.9), (6.2, 1.6), (6.6, 1.2), (6.7, .02)), 12, (.6, 20.0)))
    model.add("brass", lathe(foot, (0, 0, 1), ((6.2, .75), (7.0, .62), (10.4, .62), (11.0, .9), (11.4, .9)), 10, (.3, 20.0)))
    start, way = np.array((1.6, -4.2, 12.3)), np.array((-.72, .69, .02))
    grip = ((-.2, .02), (-.1, 1.0), (.4, 1.35), (1.6, 1.45), (2.6, 1.2), (4.2, 1.25), (7.6, 1.75), (9.6, 1.95), (10.8, 1.7), (11.3, .9), (11.4, .02))
    model.add("grip", lathe(start, way, grip, 14, (.6, 24.0)))


SKINS = {"oak": partial(material, OAK, (104, 58, 34), 1, 512), "grip": partial(material, OAK, (124, 66, 40), 2, 256), "pewter": partial(material, METAL, (98, 98, 98), 3, 512, .4), "brass": partial(material, METAL, (128, 104, 34), 4, 512, .4)}
SHINE = Look(glossiness=55, specular=.9, mirror=.5)
LOOKS = {"oak": Look(glossiness=20, specular=.25), "grip": Look(glossiness=35, specular=.4), "pewter": SHINE, "brass": SHINE}
FAMILY = Family("cask_tap", {"icasktap": tap}, SKINS, LOOKS, reach=5.0, shade=.6, thin=.05)

if __name__ == "__main__":
    run(FAMILY, __doc__)
