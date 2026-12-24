"""Build the palace's entrance hall and the king's chamber: zigzag cornice, scrolled dado and medallion, blue mosaics,
and marble panels in borders of small glazed tiles."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import house, settled
from palace_entrance import friezes, medallion, tiles
from palace_halls.pages import from_doors
import palace_stairs.build as stairs
from plated import Drawing, carve
from remodel import Family, Look, Model, run
from setpiece import plain
from throne_hall import walls

LAYERS = {"126_0": friezes.DADO, "126_4": friezes.CORNICE, "126_3": friezes.DAISIES, "126_1": medallion.LAYERS, "116_0": tiles.WINDOW}
SKINS = {**friezes.SKINS, **medallion.SKINS, **tiles.SKINS, **{page: walls.SKINS[page] for page in ("113_0", "113_5", "113_7")}, "113_6": stairs.SKINS["113_6"], "110_9": partial(from_doors, "110_9"),
         "129_3": partial(walls.surface, "129_3", walls.MARBLE, blur=3.0, form=.1), "92bcb7": partial(plain, (146, 188, 183), "smooth", .3)}


def hall(shell):
    """A hall of the palace: its cornice, dado, medallion and windows worked in the model, the mosaics on eased walls."""
    model, shell = Model(), settled(shell)
    drawn = np.isin(shell.page, tuple(LAYERS))
    if drawn.any():
        carve(model, shell.pick(drawn), Drawing(LAYERS), 16.0, (12, 6, 4, 4))
    for skin, rows in house(shell.pick(~drawn), skins=SKINS, crease=14, deep=0.0, wear=.05).rows.items():
        model.rows.setdefault(skin, []).extend(rows)
    return model


GLAZED, PLASTERED = Look(True, glossiness=60, specular=.6), Look(True, glossiness=16, specular=.25)
LOOKS = {page: GLAZED for page in SKINS} | dict.fromkeys(("116_1", "116_2", "116_3"), Look(True, glossiness=50, specular=.35)) | {page: PLASTERED for page in friezes.SKINS} | {"126_1": Look(True, glossiness=30, specular=.4), "116_0": Look(True, glossiness=70, specular=.8, glow=.7, mapped=True)}
FAMILY = Family("palace_entrance", dict.fromkeys(("pikgchbr", "pientbas"), hall), SKINS, LOOKS, reach=90.0, shade=.6)

if __name__ == "__main__":
    run(FAMILY, __doc__)
