"""Build the palace kitchen: its split-stone floor and block walls, tiled hood, plank gallery, rail and cellar stairs."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import house, settled
from palace_halls.pages import FITTINGS
from palace_kitchen.pages import LAYERS, SKINS
from plated import Drawing, carve
from remodel import Family, Look, Model, run


def room(shell, **how):
    """A part of the kitchen, the studs of its plastered walls standing out."""
    model, shell = Model(), settled(shell)
    drawn = np.isin(shell.page, tuple(LAYERS))
    if drawn.any():
        carve(model, shell.pick(drawn), Drawing(LAYERS), 12.0, (6, 4, 3, 3))
    for skin, rows in house(shell.pick(~drawn), skins=SKINS, fittings={"112_0": FITTINGS["112_0"]}, deep=0.0, wear=.12, **how).rows.items():
        model.rows.setdefault(skin, []).extend(rows)
    return model


STONE, WOOD = Look(True, glossiness=16, specular=.25), Look(True, glossiness=28, specular=.4)
LOOKS = {page: STONE for page in SKINS} | dict.fromkeys(("127_1", "127_2", "117_8", "112_0", "125_6", "125_3", "125_4"), WOOD)
FAMILY = Family("palace_kitchen", dict.fromkeys(("pikitchn", "piktstrs", "piktplat", "piktplt1", "picookhd", "piktrail", "piktsstr"), partial(room, crease=20)), SKINS, LOOKS, reach=90.0, shade=.6)

if __name__ == "__main__":
    run(FAMILY, __doc__)
