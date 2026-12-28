"""The entrance hall's pages: plaster over a scrolled dado, the painted zigzag cornice, the daisy band and the medallion."""
from functools import lru_cache

import numpy as np

from mold import Mold
from relief import Layer, box, carved, every, oval, polygon, within
from scans import Stuff
from throne_hall.walls import banded

PLASTER = Stuff("PaintedPlaster006", .7, relief=2.2, contrast=1.0, hue=.1)
CLAY = Stuff("Rock051", .7, relief=1.4, contrast=.8, gloss=.15, hue=.2)
PAINT = Stuff("Concrete034", .6, relief=1.0, contrast=.7, gloss=.3, hue=.2)
GREEN, CREAM, PINK, RED = (62, 84, 70), (212, 196, 152), (206, 148, 114), (134, 58, 34)


def below(low, high):
    """The band between `low` and `high` pixels under the zigzag's upper edge."""
    return lambda x, y: .88 * np.minimum(y - .5 * np.abs(np.mod(x, 64) - 32) - low, high - y + .5 * np.abs(np.mod(x, 64) - 32))


def beads(low):
    """Two rows of beads `low` pixels under the zigzag's edge."""
    return lambda x, y: 1.35 - np.minimum(*(np.hypot(np.mod(x + shift, 4) - 2, y - .5 * np.abs(np.mod(x, 64) - 32) - low - drop) for shift, drop in ((0, 1.6), (2, 4.8))))


def fans():
    """A palmette in each gable of the cornice."""
    return every(*(polygon((x, 47), (x + 9 * np.cos(t - .16), 47 - 9 * np.sin(t - .16)), (x + 11 * np.cos(t), 47 - 11 * np.sin(t)), (x + 9 * np.cos(t + .16), 47 - 9 * np.sin(t + .16))) for x in (32, 96) for t in np.radians((20, 45, 70, 90, 110, 135, 160))))


def daisies(spacing, first, y, size, ends):
    """A row of eight-petaled daisies."""
    middles = np.arange(first, ends, spacing)
    return every(*(oval(x + .62 * size * np.cos(t), y + .62 * size * np.sin(t), .34 * size) for x in middles for t in np.radians(range(0, 360, 45))), *(oval(x, y, .3 * size) for x in middles))


def flat(top, bottom, wide=300):
    """A band across the page."""
    return box(-9, top, wide, bottom)


CORNICE = (Layer(every(*(polygon((x, 53), (x + 7, 53), (x + 4.4, 58.6), (x - 3, 58.6)) for x in np.arange(3.4, 128, 9.14))), -.6, PAINT, (30, 44, 38), lift=4.0, dome=3.0, flat=True, wear=0), Layer(flat(51.4, 60), 1.6, PAINT, CREAM, lift=7.0), Layer(every(flat(47.6, 51.4), flat(60, 64)), 2.4, CLAY, RED, lift=8.0, dome=4.0),
           Layer(fans(), 1.0, PAINT, (150, 176, 146), lift=5.0, dome=3.0, flat=True, wear=.1), Layer(within(below(32, 35), flat(-9, 48)), 1.6, PAINT, (128, 168, 138), lift=6.0, dome=3.0), Layer(within(below(35, 70), flat(-9, 48)), -.6, PAINT, (52, 66, 54), lift=2.0),
           Layer(every(beads(8.4), beads(20.8)), .9, CLAY, PINK, lift=5.0, dome=4.0, flat=True, wear=.1), Layer(below(2, 7.6), 2.6, PAINT, GREEN, lift=9.0, dome=6.0), Layer(every(below(14.8, 16.8), below(18.2, 20)), 1.6, PAINT, (138, 142, 112), lift=6.0, dome=3.0),
           Layer(below(7.6, 27.4), .8, CLAY, (128, 78, 54), lift=3.0), Layer(within(below(27.4, 32), flat(-9, 48)), .4, CLAY, (84, 60, 38), lift=2.0), Layer(within(flat(-9, 30), below(-40, 2)), .3, CLAY, (100, 78, 42), lift=2.0))
DADO = (Layer(every(*(box(x, 225.4, x + 4, 229.4, 1) for x in range(0, 128, 6))), 1.6, CLAY, (186, 130, 90), lift=6.0, dome=4.0, flat=True, wear=.1), Layer(every(*(box(x, 252, x + 3, 256.5) for x in range(0, 128, 5))), 1.2, CLAY, (150, 104, 66), lift=5.0, flat=True, wear=.1),
        Layer(flat(223.6, 256.5), 1.0, CLAY, (112, 76, 48), lift=5.0))
DAISIES = (Layer(daisies(21.33, 10.7, 53.5, 6.4, 256), 1.4, CLAY, (150, 118, 88), lift=6.0, dome=5.0, flat=True, wear=.2), Layer(every(flat(42.6, 44.4), flat(60, 63.6)), 2.0, CLAY, (150, 122, 104), lift=7.0, dome=3.0), Layer(flat(44.4, 47.2), -1.6, CLAY, (24, 18, 12), lift=5.0),
           Layer(flat(47.2, 60), .5, CLAY, (96, 72, 44), lift=3.0))


@lru_cache(None)
def scrolls():
    """The mold of the dado: paired scrolls with leaves between two cords."""
    mold = Mold(128, 256)
    for x in np.arange(-10.67, 150, 21.33):
        for hand in (-1, 1):
            mold.scroll(x + 5.2 * hand, 240.5, 5.4, hand, 90, 1.2, 1.4, leaves=3)
            mold.leaf(x, 247, -90 + 34 * hand, 8.5, 2.0, 1.5)
        mold.leaf(x, 247.5, -90, 13, 2.2, 1.9)
        mold.ball(x + 10.67, 240, 1.6, 4.2, 1.5)
    for y in (232, 249):
        mold.strand([(-6, y), (40, y), (90, y), (134, y)], 1.1, 1.1)
    return mold


def dado():
    """Orange plaster over the dado of scrolls."""
    return banded(carved("126_0", PLASTER, DADO, None, 8, 9.0, form=.4), scrolls(), ((230.6, 250.4),), (206, 184, 150), 2.4, 1.6)


def cornice():
    """White plaster under the painted cornice."""
    return carved("126_4", PLASTER, CORNICE, None, 8, 9.0, form=.4)


def band():
    """Stained stone over the row of daisies."""
    return carved("126_3", CLAY, DAISIES, None, 8, 4.0, form=.4)


SKINS = {"126_0": dado, "126_4": cornice, "126_3": band}
