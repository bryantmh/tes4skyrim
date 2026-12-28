"""Build the two fountains and the market's water basin: rounded basins and columns in carved stone, with rusted horns."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent)]

from building import Fitting, house
from compose import Bar, Cut, Set, composed
from ornament import domed
from remodel import Family, Look, run
from scans import Stuff, surface
from setpiece import Band, plain
from skins import noise

JADE = Stuff("Rock030", relief=2.2, contrast=1.0, gloss=.2, hue=.15)
GRANITE = Stuff("Granite001A", relief=1.5, contrast=.5, gloss=.2, hue=.1)
RUST = Stuff("Rust004", relief=1.8, contrast=1.1, gloss=.3)


def path(*spots, wide=3.0):
    """Bars from each of the `spots` to the next."""
    return tuple(Bar(*one, *two, wide) for one, two in zip(spots, spots[1:]))


#: The lotus of 267_2 with its buds and bowls, and the zigzag of 267_3.
LOTUS = tuple(map(Cut, (((43, 33), (58, 35), (63, 62), (54, 62)), ((70, 36), (85, 32), (71, 62), (65, 62)),
                        ((44, 64), (62, 66), (62, 112), (56, 112)), ((66, 66), (84, 64), (70, 112), (66, 112)),
                        ((12, 86), (34, 87), (26, 106), (16, 94)), ((92, 88), (116, 85), (112, 96), (99, 108)),
                        ((29, 114), (53, 114), (47, 121), (37, 121)), ((70, 114), (98, 113), (88, 121), (78, 121)))))
ZIGZAG = path((0, 38), (32, 80), (64, 37), (96, 80), (128, 38), wide=6.0)


def carved(stem, *pieces, paint=(136, 154, 134)):
    """A page of green stone with `pieces` standing out of it as worn carving."""
    return composed(stem, [Set(pieces, JADE, lift=12.0, corner=6.0, bevel=16.0, ragged=2.0, gap=0.0, vary=.04, paint=paint)], JADE,
                    blur=6.0, inset=0.0)


def masks():
    """119_16: a row of worn stone masks, each a curled brow over a ring mouth and a beard of three arcs."""
    skin = surface("119_16", GRANITE, scale=16, blur=9.0)
    v, u = np.mgrid[:skin.height.shape[0], :skin.height.shape[1]] / 16
    x, y = u - 32, v - 30
    side = np.abs(x)
    brow = domed(y + 16 - .010 * x ** 2, 3.4) * (side < 15)
    curls = domed(np.hypot(side - 15, y + 11) - 3.2, 2.0)
    eyes = .8 * domed(np.hypot(side - 7.5, (y + 6) * 1.3), 3.4)
    mouth = np.maximum(domed(np.hypot(x, y - 3) - 6.5, 2.4), .5 * domed(np.hypot(x, y - 3), 2.6))
    beard = [domed(np.hypot(x, y - 4) - far, 1.7) * (y > 4 + .25 * far) for far in (12.5, 17, 21.5)]
    rails = [domed(v - at, 2.6) for at in (4, 60)]
    raised = np.maximum.reduce([brow, curls, eyes, mouth, *beard, *rails])
    raised = raised * np.clip(.8 + .3 * noise(raised.shape, (14, 14), 4, 5), .2, 1)
    skin.height += 30 * raised
    skin.color *= (.86 + .24 * raised)[..., None]
    return skin


SKINS = {
    "119_16": masks,
    "480_6": partial(surface, "480_6", GRANITE, blur=5.0, form=1.0),
    "267_0": partial(surface, "267_0", JADE, blur=6.0, form=.5), "267_1": partial(surface, "267_1", JADE, blur=6.0, form=.5),
    "267_2": partial(carved, "267_2", *LOTUS), "267_3": partial(carved, "267_3", *ZIGZAG),
    "260_3": partial(surface, "260_3", RUST, blur=5.0),
    "0c0f13": partial(plain, (12, 15, 19)), "02719b": partial(plain, (22, 74, 88), "smooth", .95), "trim": partial(plain, (104, 122, 106), seed=7),
    "gray": partial(plain, (112, 112, 112), seed=8)}
CITY = [Band("267_1", 1, (.27, .52, .77), "trim", (2.5, 2.5))]
MARKET = [Band("119_16", 1, (.07, .95), "gray", (4.5, 4))]
FITTINGS = {"267_2": Fitting(0.0, ((LOTUS, 4.0),)), "267_3": Fitting(0.0, ((ZIGZAG, 3.0),))}


def fountain(shell, bands):
    """A fountain, its facets rounded before the carving is laid on them."""
    return house(shell.rounded(36, .8, 60, .13), SKINS, fittings=FITTINGS, bands=bands, deep=0.0, wear=.2)


FAMILY = Family("fountains", {"ncfount1": partial(fountain, bands=CITY), **dict.fromkeys(("jc_fount", "jc_water"), partial(fountain, bands=MARKET))}, SKINS,
                {**{page: Look(True, glossiness=16, specular=.35) for page in SKINS}, "02719b": Look(True, 90, 1.0)},
                reach=60.0, shade=.75)

if __name__ == "__main__":
    run(FAMILY, __doc__)
