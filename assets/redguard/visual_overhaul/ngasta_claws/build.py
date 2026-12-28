"""Build the great claws that ring N'Gasta's tower, ridged and split like old horn, and the bent iron bar from his halls."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import settled
from joinery import patchy
from refine import crosses, unit
from relief import broken
from remodel import Family, Look, Model, run
from scans import Stuff
from setpiece import add_faces, boxed

HORN = Stuff("Bark012", .8, relief=3.2, contrast=1.1, gloss=.3, hue=.25)
IRON = Stuff("Metal023", .35, relief=1.2, contrast=.7, gloss=.4, hue=.3)


def claw(shell, skin="rust_horn", fineness=24.0, craggy=5.0):
    """A claw: its flat sides swelled round, its thorns worn, and its hide cracked."""
    model, whole = Model(), boxed(settled(shell), tuple(np.unique(shell.page)), skin, 210.0)
    for part in whole.pieces():
        round_ = part.split(2 * fineness).softened(5, .5, 30).rounded(80, .9, fineness, .3)
        way = unit(crosses(round_.points, round_.faces))
        add_faces(model, round_, 70, .12)
        spots = round_.points[round_.faces[np.abs(way).max(1) > 0]].mean(1)
    return broken(model, spots, craggy, 3 * fineness, fineness, 4 * fineness) if craggy else model


def bar(shell):
    """The bent bar, hammered from one piece, its edges beaten round."""
    model = Model()
    add_faces(model, boxed(settled(shell), tuple(np.unique(shell.page)), "iron", 40.0).split(1.5).softened(2, .4, 40), 50, .05)
    return model


SKINS = {"rust_horn": partial(patchy, HORN, (128, 62, 26), (((196, 92, 24), .3, .7), ((62, 30, 18), .3, .8)), 3, 1024, .3), "gray_horn": partial(patchy, HORN, (88, 70, 60), (((104, 120, 108), .3, .7), ((48, 34, 30), .3, .8)), 4, 1024, .3),
         "iron": partial(patchy, IRON, (46, 36, 38), (((80, 44, 28), .25, .6),), 5, 512, .2)}
FAMILY = Family("ngasta_claws", {"nt_claw3": claw, "nt_claw4": partial(claw, skin="gray_horn", fineness=16.0), "ncbar01": bar}, SKINS, {**dict.fromkeys(("rust_horn", "gray_horn"), Look(True, glossiness=28, specular=.45)), "iron": Look(glossiness=40, specular=.8)},
                reach=60.0, shade=.6, thin=(.6, 1.2, 1.2, 1.2))

if __name__ == "__main__":
    run(FAMILY, __doc__)
