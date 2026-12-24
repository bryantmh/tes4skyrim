"""Build the four feather shrines: a stepped stone platform with a bird in a marked circle cut into its slab."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE.parent / "town"), str(SOURCE)]

from building import house
import pages as town
from relief import Layer, carved, emboss, every, oval, polygon, rim, stroke, within
from remodel import Family, Look, run
from scans import Stuff

SLAB = Stuff("Rock030", relief=2.2, contrast=1.0, gloss=.14, hue=.15)
DEEP = (36, 38, 38)
BIRD = polygon((33, 68), (45, 63.4), (53, 57.6), (64, 51), (77, 45.8), (93, 43.2), (105.6, 48), (93, 48), (81, 52.6), (73.6, 58.6), (71.4, 63.2), (86.4, 64.4), (93, 68), (80, 67.4), (69.4, 68), (67.6, 71.2), (57.6, 72.2), (50.6, 69), (43, 67.4))
#: The marks each shrine's circle carries, in degrees clockwise from the right; they are what tells the four apart.
MARKS = {"325_1": (-44, 136), "325_2": (0, 180, -44, 70), "325_3": (0, 180, -44), "325_4": (0, 180, 70)}


def cuts(page):
    """The bird, the circle and the marks of one shrine's slab, all sunk."""
    marks = [stroke(3.0, *((64 + r * np.cos(turn), 64 + r * np.sin(turn)) for r in (44, 55))) for turn in np.radians(MARKS[page])]
    ring = within(rim(oval(64, 64, 57), 3.6), oval(64, 64, 57))
    return Layer(every(ring, *marks), -2.6, SLAB, DEEP, 9.0), Layer(BIRD, -3.4, SLAB, DEEP, 12.0)


LAYERS = {page: cuts(page) for page in MARKS}


def slab(page):
    """The texture of one shrine's slab."""
    return carved(page, SLAB, LAYERS[page], blur=5.0, form=.5, tiling=False)


def shrine(shell, page):
    """The stone steps in the town's masonry, and the slab with its carving."""
    model = house(shell.on("131_2"), SKINS, deep=0.0, wear=.35)
    emboss(model, shell, page, LAYERS[page], fineness=3.0)
    return model


SKINS = {"131_2": town.SKINS["131_2"], **{page: partial(slab, page) for page in MARKS}}
MODELS = {f"shrine{number:02d}": partial(shrine, page=page) for number, page in ((1, "325_4"), (2, "325_1"), (3, "325_2"), (4, "325_3"))}
FAMILY = Family("shrines", MODELS, SKINS, dict.fromkeys(SKINS, Look(glossiness=12, specular=.2)), reach=16.0, shade=.7, thin=(.6, 1.4, 2.4, 2.4))

if __name__ == "__main__":
    run(FAMILY, __doc__)
