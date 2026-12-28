"""Build the stone crown: five barbed points on a bent band, cut from one slab, its faces cracked and its edges worn."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from joinery import patchy, shaped
from relief import crags, split_near
from refine import corner_normals
from remodel import Family, Look, Model, run
from scans import Stuff

SANDSTONE = Stuff("Rock030", .5, relief=2.4, contrast=1.1, gloss=.12, hue=.25)
#: The crown's outline as (x, z), round from its left foot; its front and back stand at y -16 and 32.
OUTLINE = ((-311, -79), (-287, -67), (-316, 69), (-224, -31), (-248, -43), (-224, -91), (-152, -55), (-166, -5), (-198, -20), (-178, 128), (-89, 19), (-124, 8), (-110, -39), (-34, -31), (-34, 17), (-69, 16),
           (-8, 175), (51, 16), (19, 16), (19, -32), (78, -42), (98, 5), (72, 16), (175, 116), (178, -31), (154, -17), (134, -67), (194, -103), (225, -53), (201, -40), (316, 52), (295, -87), (271, -75), (218, -175),
           (110, -115), (-9, -91), (-128, -115), (-236, -175))


def crown(shell):
    """The crown, cut from the source's outline and weathered all over."""
    rows = split_near(shaped(OUTLINE, -16, 32, axis=1, seed=3, bevel=3.0, crease=30.0), lambda spots: np.ones(len(spots), bool), 13.0)
    at = rows[:, :3].round(3)
    edge = np.clip(1 - np.minimum(at[:, 1] + 16, 32 - at[:, 1]) / 9, 0, 1)
    worn = at.copy()
    for axis, amount in enumerate((3.2, 2.6, 3.2)):
        worn[:, axis] += amount * crags(at, 58.0, 5 + 7 * axis) * (.45 + .55 * edge)
    points, index = np.unique(worn.round(2), axis=0, return_inverse=True)
    rows = np.column_stack([worn, corner_normals(points, index.reshape(-1, 3), 34.0).reshape(-1, 3), rows[:, 6:] * 72 / 180])
    model = Model()
    model.add("stone", rows)
    return model


SKINS = {"stone": partial(patchy, SANDSTONE, (93, 78, 58), (((118, 101, 74), .3, .5), ((58, 47, 35), .25, .55)), 8, 1024, .3, (6, 6), .8)}
FAMILY = Family("stone_crown", {"crown": crown}, SKINS, {"stone": Look(glossiness=15, specular=.15)}, reach=60.0, shade=.6, thin=.3)

if __name__ == "__main__":
    run(FAMILY, __doc__)
