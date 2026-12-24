"""Build two dwarven doors: the bronze-bound steel panel with its cast plaque, and the arched slab of cracked stone."""
from functools import partial
from pathlib import Path
import sys


SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import settled
from observatory.plates import BRONZE, FITTINGS, SKINS as PLATES
from plated import Drawing, carve
from relief import Layer, box, carved, every, polygon, rim, stroke
from remodel import Family, Look, Model, run
from scans import Stuff, surface

STONE = Stuff("Rock030", relief=2.8, contrast=1.2, gloss=.14, hue=.2)
#: The slab's outline on its page.
ARCH = polygon((120, 157), (120, 57), (117, 31.5), (99, 8.7), (77, 0), (43, 0), (21, 8.9), (2.5, 31.7), (0, 57), (0, 157))
CRACKS = every(stroke(1.8, (38, 40), (41, 54), (44, 63), (50, 69), (57, 76), (67, 86), (75, 99)), stroke(1.2, (57, 76), (54, 88), (47, 97)), stroke(1.6, (67, 118), (71, 133), (81, 145), (107, 155)),
               stroke(1.0, (71, 133), (62, 140)))
LAYERS = {"239_2": (Layer(CRACKS, -2.2, STONE, (22, 24, 32), lift=10.0, wear=.0), Layer(rim(ARCH, 9), 4.0, STONE, lift=11.0), Layer(box(-9, 136, 129, 142), -2.0, STONE, (48, 50, 62), lift=8.0)),
          "283_5": (), "247_1": (Layer(every(box(-9, -9, 137, 4), box(-9, 28, 137, 41)), 1.4, BRONZE, lift=9.0),), "21_0": ()}


def door(shell):
    """One door: its panel fitted or its slab carved, on both faces, with its edges."""
    model = Model()
    carve(model, settled(shell), Drawing(LAYERS, {"21_0": FITTINGS["21_0"]}), 7.0, (6, 4, 2, 2))
    return model


def slab():
    """The stone door's face, without the light the source painted on it."""
    return carved("239_2", STONE, LAYERS["239_2"], (88, 91, 106), form=.6, tiling=False)


SKINS = {"21_0": PLATES["21_0"], "239_2": slab, "247_1": partial(surface, "247_1", BRONZE, blur=4.0, form=.4), "283_5": partial(surface, "283_5", STONE, blur=2.0, form=.8)}
FAMILY = Family("dwarven_doors", {"dr_dor01": door, "dr_dorc": door}, SKINS,
                {"21_0": Look(True, glossiness=50, specular=.8, mirror=.3), "247_1": Look(True, glossiness=55, specular=.9, mirror=.4), "239_2": Look(True, glossiness=18, specular=.3), "283_5": Look(True, glossiness=18, specular=.3)},
                reach=25.0, shade=.55)

if __name__ == "__main__":
    run(FAMILY, __doc__)
