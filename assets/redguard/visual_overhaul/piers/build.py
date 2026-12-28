"""Build the harbor piers and the necromancers' dock: decks of separate boards, the broad gangway, the stairs and the iron-bound mooring posts."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import house
from joinery import Joiner, shaped
import pages
from remodel import Family, Look, run

PIER = partial(house, skins=pages.SKINS, fittings=pages.FITTINGS, crease=36, deep=0.0, wear=.25)
#: The stairs' foot-worn treads: (front, height at its back, height at its front) from the landing down.
STEPS = ((-93, 101, 93), (-53, 71, 63), (-13, 41, 33), (27, 11, 3), (67, -19, -27), (107, -49, -56), (117, -79, -80))


def treads(model):
    """Two worn boards to a step and a riser behind each; gives the (y, z) line the stringers follow under them."""
    back, line = -143, []
    for number, (front, high, low) in enumerate(STEPS):
        edges, nose = np.linspace(back, front + (4 if number < 6 else 0), 2 if front - back < 20 else 3), high - 4.5
        for near, far in zip(edges, edges[1:]):
            drop = np.interp((near + far) / 2, (back, front), (0, low - high))
            model.box("132_2", (-256, near + .5, nose + drop), (256, far - .5, high + drop), 0, bevel=1.0, stations=6, tile=128.0)
        floor = STEPS[number + 1][1] if number < 6 else -144
        model.box("132_2", (-254, front - 5, floor - 4), (254, front, low - 3), 0, bevel=.6, tile=128.0)
        line += [(back, high - 4), (front - 4, low - 4)]
        back = front
    return line


def stairs(shell):
    """Broad plank stairs on five cut stringers, boarded underneath."""
    model = Joiner(seed=3, vary=.13)
    outline = [*treads(model), (113, -143), (-29, -49), (-143, 36)]
    for x in (-256, -128, -5, 118, 246):
        model.lay("132_2", shaped, outline, x, x + 10, 0, bevel=.8)
    for start, end in (((-29, -48), (117, -144)), ((-143, 39), (-29, -48))):
        ends = np.linspace(start, end, 5)
        for near, far in zip(ends, ends[1:]):
            middle, up = (near + far) / 2, (0, near[1] - far[1], far[0] - near[0])
            model.board("132_2", (-250, *middle), (250, *middle), np.linalg.norm(far - near) - 1.2, 4, up=up, tile=128.0)
    for low in (41, 71):
        model.box("132_2", (-254, -142, low), (254, -138, low + 27), 0, bevel=.6, tile=128.0)
    return model


NAMES = ("hbdock02", "hbdock03", "hbdock04", "hbdock05", "hbdock06", "hbdock07", "hbdock10", "ncdock01")
FAMILY = Family("piers", dict.fromkeys(NAMES, PIER) | {"hbdock08": stairs}, pages.SKINS,
                {**{page: Look(True, glossiness=12, specular=.25) for page in pages.SKINS}, "16_8": Look(True, glossiness=35, specular=.6)},
                reach=70.0, shade=.6)

if __name__ == "__main__":
    run(FAMILY, __doc__)
