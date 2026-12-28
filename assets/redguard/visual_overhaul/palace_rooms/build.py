"""Build the palace's bedrooms and blue room: marble panels sunk in walls of small glazed tiles, shining windows, and the
glass roof on its timbers."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import house, settled
import palace.build as palace
from palace_halls.pages import FITTINGS, from_doors
from palace_rooms.panels import LAYERS, SKINS as PANELED
import palace_stairs.build as stairs
from plated import Drawing, carve
from remodel import Family, Look, Model, run
from throne_hall import walls

SKINS = {**PANELED, "113_6": stairs.SKINS["113_6"], "113_7": walls.SKINS["113_7"], **{page: palace.SKINS[page] for page in ("289_20", "132_0")}, "110_9": partial(from_doors, "110_9")}


def room(shell):
    """A room with its panels, moldings and windows worked in the model."""
    model, shell = Model(), settled(shell)
    drawn = np.isin(shell.page, tuple(LAYERS))
    carve(model, shell.pick(drawn), Drawing(LAYERS), 16.0, (12, 6, 4, 4))
    if not drawn.all():
        for skin, rows in house(shell.pick(~drawn), skins=SKINS, fittings={"111_8": FITTINGS["111_8"]}, crease=14, deep=0.0, wear=.06).rows.items():
            model.rows.setdefault(skin, []).extend(rows)
    return model


GLAZED, SHINING = Look(True, glossiness=50, specular=.35), Look(True, glossiness=70, specular=.8, glow=.7, mapped=True)
LOOKS = {page: GLAZED for page in SKINS} | {"116_0": SHINING, "117_10": SHINING, "132_0": Look(True, glossiness=28, specular=.4), "289_20": Look(True, glossiness=28, specular=.4)}
ROOMS = ("pibrmfrp", "pirm01it", "pirm01xt", "pirm02xt", "pirm03it", "pirm03xt", "pirm04it", "pirm04xt", "piblrmlw", "piblrmtp")
FAMILY = Family("palace_rooms", dict.fromkeys(ROOMS, room), SKINS, LOOKS, reach=90.0, shade=.6)

if __name__ == "__main__":
    run(FAMILY, __doc__)
