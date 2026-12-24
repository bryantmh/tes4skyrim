"""Build the dwarven scarab machine: a jointed beetle of red bronze ribs, its panels gold leaf, green glass and red enamel."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import settled
from joinery import material
import pages
from parts import lay_rail
from plated import Drawing, carve
from remodel import Family, Look, Model, run
from scans import Stuff
from setpiece import BULGE, arrises, boxed

FLAT = ("b4705e", "080808")
#: The pages on the narrow edges between plates, which carry their own beads.
STRIPS = ("281_19", "281_20", "281_21", "281_22", "282_3", "282_4")
BIG = ("281_0", "281_1", "281_2", "281_3", "282_0", "282_1")
#: The glass of the eyes, and the jewels of the hands.
GEMS = {"281_4": ("gem", ((66, 44, 6, 17, 7.0),)), "281_5": ("gem", ((40, 47, 7.5, 17, 8.0),)), "282_0": ("leaf", ((99, 43, 17, 20, 6.0),))}
DRAWING = Drawing(pages.LAYERS, domes=GEMS, plates=BIG)


def machine(fineness, bead, shell):
    """One part: its panels set back, and a round bead of `bead` units along every sharp edge of its plates."""
    model, shell = Model(), settled(boxed(shell, FLAT, "281_18"))
    carve(model, shell, DRAWING, fineness, (8, 5, 3, 3))
    plates = tuple(np.setdiff1d(shell.page, STRIPS))
    if bead and plates:
        lay_rail(model, "rib", arrises(shell, plates, 24.0, 6.0, .3), bead, least=8 * bead, spacing=40.0)
    return model


def head(shell):
    """The head: a rounded face under a banded hood of leaf panels, with the great blue eye behind."""
    shell = settled(boxed(shell, FLAT, "281_18"))
    model, face = Model(), np.isin(shell.page, ("281_8", "281_18"))
    carve(model, shell.pick(face).rounded(70, .9, 7, BULGE), DRAWING, 3.0, (3, 3, 2, 2))
    carve(model, shell.pick(~face), DRAWING, 3.0, (8, 5, 3, 3))
    lay_rail(model, "rib", arrises(shell.pick(~face), ("281_4", "281_9"), 24.0, 6.0, .3), 1.5, least=12.0, spacing=40.0)
    return model


PARTS = {"shel": (6.0, 1.8), "tail": (5.0, 1.6), "shdl": (4.0, 1.4), "shdr": (4.0, 1.4), "arml": (4.0, 1.4), "armr": (4.0, 1.4), "hndl": (2.5, .9), "hndr": (2.5, .9),
         "legs": (4.5, 1.5), "lvrl": (3.5, 1.2), "lvrr": (3.5, 1.2), "pncr": (4.0, 1.2), "pvtl": (3.0, .8), "pvtr": (3.0, .8)}
SKINS = pages.SKINS | {"rib": partial(material, pages.BRONZE, (150, 82, 44), 1, 512), "leaf": partial(material, pages.LEAF, (206, 146, 44), 2, 512),
                       "gem": partial(material, Stuff("Metal023", relief=.1, contrast=.25, gloss=1.0, hue=.1), (22, 96, 138), 3, 256)}
METAL = Look(True, glossiness=45, specular=.8, mirror=.3)
FAMILY = Family("scarab", {f"scb_{name}": partial(machine, *how) for name, how in PARTS.items()} | {"scb_head": head}, SKINS,
                dict.fromkeys(SKINS, METAL) | {"gem": Look(glossiness=90, specular=1.0, mirror=.5, glow=.25)}, reach=30.0, shade=.7, thin=(3.0, 2.0, 2.0, 2.0))

if __name__ == "__main__":
    run(FAMILY, __doc__)
