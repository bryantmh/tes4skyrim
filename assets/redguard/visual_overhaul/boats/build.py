"""Build the skiff, two cutters and two large ships: rounded source hulls, planked skins, real spars, sails and rigging."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from hull import GREEN_PAGES, RED_PAGES, cutter_hull, skiff_hull
from paint import SKINS
from remodel import Family, Look, Model, run
from rig import coil_on_deck, masts, sails, shrouds, stays, yards
from ship import ship

GLOSSY = ("104_5", "104_6", "106_5", "106_6", "105_5")


def cutter(shell, pages):
    """A cutter painted with `pages`."""
    model = Model()
    sheer = cutter_hull(model, shell, pages)
    main, mizzen, sprit = masts(model, shell)
    spars = yards(model, shell)
    sails(model, shell, "103_6", (1.0, .3))
    shrouds(model, main, sheer, (-18, 24, 66), .72, 9)
    shrouds(model, mizzen, sheer, (-10, 30, 66), .74, 6)
    beak = sprit[np.argmin(sprit[:, 1])]
    stays(model, [(main[1], beak), (main[1] - (0, 0, 150), sprit.mean(0)), (main[1], mizzen[1])], 7)
    for ends, _, _ in spars[:3]:
        mast = min((main, mizzen), key=lambda line: abs(line[1][1] - ends[:, 1].mean()))
        lift = mast[0] + (mast[1] - mast[0]) * min(.98, (ends[:, 2].mean() - mast[0][2] + 90) / np.ptp(mast[:, 2]))
        stays(model, [(end, lift) for end in ends], 2)
    coil_on_deck(model, (70, -20, 121))
    coil_on_deck(model, (-80, 440, 137), 11)
    return model


def skiff(shell):
    """The covered skiff."""
    model = Model()
    sheer = skiff_hull(model, shell)
    main, after = masts(model, shell, 430.0)
    yards(model, shell)
    sails(model, shell, "102_5", (1.0, .2), .12)
    shrouds(model, main, sheer, (-30, 30), .80, 0)
    shrouds(model, after, sheer, (30,), .85, 0)
    stays(model, [(main[1], after[1])], 6)
    return model


LOOKS = {key: Look(glossiness=30, specular=.6) for key in GLOSSY}
LOOKS |= {"gilt": Look(glossiness=60, specular=1.2), "iron": Look(glossiness=40, specular=.7),
          "103_6": Look(True, 8, .15), "102_5": Look(True, 8, .15), "102_1": Look(glossiness=8, specular=.15),
          "rope": Look(glossiness=8, specular=.15)}
FAMILY = Family("harbor_boats", {"boat3up": skiff, "boat4up": partial(cutter, pages=RED_PAGES),
                                 "boat5": partial(cutter, pages=GREEN_PAGES),
                                 **dict.fromkeys(("boat1", "boat1upr", "boat2", "boat2up"), ship)}, SKINS, LOOKS, reach=70.0, shade=.7,
                thin=(2.0, 1.5, 1.5, 2.0))

if __name__ == "__main__":
    run(FAMILY, __doc__)
