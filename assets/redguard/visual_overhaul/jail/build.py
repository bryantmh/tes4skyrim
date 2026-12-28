"""Build the jail: its cells and passages of mossy squared stone, wrought gratings, cave ledges, roof timbers and lamp."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE.parent / "town")]

from building import house, one_door, settled
from jail.pages import LAYERS, SKINS
import pages as town
from plated import Drawing, carve
from remodel import Family, Look, Model, run


def cell(shell, **how):
    """A room of the jail: its masonry and gratings cut in the model, the rest eased at the edges."""
    model, shell = Model(), one_door(settled(shell))
    drawn = np.isin(shell.page, tuple(LAYERS))
    if drawn.any():
        carve(model, shell.pick(drawn), Drawing(LAYERS), 14.0, (8, 4, 3, 3))
    if not drawn.all():
        for skin, rows in house(shell.pick(~drawn), skins=SKINS, fittings={"16_7": town.FITTINGS["16_7"]}, deep=0.0, wear=.1, **how).rows.items():
            model.rows.setdefault(skin, []).extend(rows)
    return model


ROOMS = (*(f"jail_{number:03d}" for number in range(19) if number not in (6, 8)), *(f"jail_{side}s{part}" for side in "lr" for part in "wtb"), "jail_lwt", "jail_rwt", "jail_les", "jail_res", "jail_rft", "jailp1")
STONE, IRON, LIGHT = Look(True, glossiness=16, specular=.25), Look(True, glossiness=35, specular=.6), Look(glossiness=10, specular=.05, glow=.8)
LOOKS = {page: STONE for page in SKINS} | dict.fromkeys(("70_1", "70_17", "70_4", "70_6", "148_12", "16_7"), IRON) | dict.fromkeys(("fff667", "b1c3ff", "70_0"), LIGHT)
FAMILY = Family("jail", {**dict.fromkeys(ROOMS, partial(cell, crease=14)), "jaillite": partial(house, skins=SKINS, crease=20, deep=0.0, wear=.05)}, SKINS, LOOKS, reach=90.0, shade=.6)

if __name__ == "__main__":
    run(FAMILY, __doc__)
