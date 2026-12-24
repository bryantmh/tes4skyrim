"""Build the ruined shrine circle: its paneled red pillars, whole, broken off and fallen, and the two pieces of its ring."""
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE.parent / "town")]

from building import house, settled, shallower
import pages
from relief import broken
from remodel import Family, Look, run

PAGES = ("97_0", "97_1", "97_2", "97_3", "97_4", "97_5")
SKINS = {page: pages.SKINS[page] for page in PAGES}
FITTINGS = shallower({page: pages.FITTINGS[page] for page in PAGES if page in pages.FITTINGS}, .4)


def ruin(shell):
    """One stone of the circle: its painted panels raised, its broken faces torn, but not the flat foot of a fallen pillar."""
    shell = settled(shell)
    model = house(shell, SKINS, fittings=FITTINGS, crease=30, deep=2.0, wear=.35)
    torn = shell.on("97_0")
    whole = np.isin(torn.points.round(1).view("f8,f8,f8").ravel(), shell.on("97_3").points.round(1).view("f8,f8,f8").ravel())
    torn = torn.pick(~whole[torn.faces].all(1))
    return broken(model, torn.split(8).points, 5.0, 14.0, 7.0, 30.0) if len(torn.faces) else model


FAMILY = Family("shrine_circle", dict.fromkeys(("sh_pila", "sh_pilb", "sh_pilc", "sh_top1", "sh_top2"), ruin), SKINS,
                {page: Look(True, glossiness=14, specular=.25) for page in PAGES}, reach=50.0, shade=.6)

if __name__ == "__main__":
    run(FAMILY, __doc__)
