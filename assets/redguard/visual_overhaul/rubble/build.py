"""Build the burnt quarter's heap of rubble: scorched earth with broken stones lying in it."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import settled
from joinery import material
from refine import crosses
from relief import loose_stone
from remodel import Family, Look, run
from scans import Stuff, surface
from setpiece import piece

EARTH = Stuff("Gravel023", .5, relief=4.5, contrast=1.3, gloss=.08, hue=.15)
STONE = Stuff("Rock030", .6, relief=2.0, contrast=1.1, gloss=.14, hue=.2)


def heap(shell):
    """The source's heap, rounded and crumbled, with stones of every size half sunk in it, the large ones few."""
    model, rng = piece(settled(shell), SKINS, crease=70, deep=16.0, wear=.3), np.random.default_rng(4)
    corners = shell.points[shell.faces]
    area = np.linalg.norm(crosses(shell.points, shell.faces), axis=1)
    for number, face in enumerate(rng.choice(len(corners), 70, p=area / area.sum())):
        size = 8.5 - .5 * number if number < 9 else 1.0 + 3.2 * rng.random() ** 2
        spot = rng.dirichlet((1.6, 1.6, 1.6)) @ corners[face]
        if spot[2] > -27 + size * .4:
            model.add("stone", loose_stone(spot - (0, 0, .35 * size), size, rng), rng.uniform(.6, 1.15))
    return model


SKINS = {"162_0": partial(surface, "162_0", EARTH, blur=2.0, form=1.0), "stone": partial(material, STONE, (96, 88, 74), 2, 512)}
FAMILY = Family("rubble", {"oq_rubbl": heap}, SKINS, dict.fromkeys(SKINS, Look(True, glossiness=10, specular=.15)), reach=18.0, shade=.6)

if __name__ == "__main__":
    run(FAMILY, __doc__)
