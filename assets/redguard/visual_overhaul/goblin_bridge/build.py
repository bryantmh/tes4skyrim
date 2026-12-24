"""Build the goblins' sagging log bridge and the hewn pole that marks its ends."""
from functools import partial
from pathlib import Path
import sys

import numpy as np
from scipy.interpolate import PchipInterpolator

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from joinery import Joiner, loft, patchy
from organic import squared
from parts import sweep
from refine import unit
from remodel import Family, Look, run
from scans import Stuff
from skins import rope_skin

BARK = Stuff("Wood067", .7, relief=2.6, contrast=1.3, gloss=.16, hue=.25)
GOLD = Stuff("Wood062", .7, relief=2.2, contrast=1.1, gloss=.24, hue=.2)
#: The top corners of the source's deck along both of its edges, from one end to the other.
LEFT = ((-451, -34, 90), (-346, 19, 66), (-238, 56, 41), (-130, 77, 17), (-25, 84, 1), (75, 77, 17), (168, 57, 40), (263, 20, 64), (356, -5, 87))
RIGHT = ((-385, -185, 89), (-295, -137, 65), (-203, -104, 40), (-112, -83, 16), (-23, -76, 0), (63, -80, 16), (145, -97, 39), (219, -123, 63), (315, -159, 86))
#: How many logs the source's page draws from end to end.
LOGS = 64


def log(model, skin, ends, wide, high, sides=8, stations=4, up=(0, 0, 1), power=1.0):
    """A rough pole between `ends`, half `wide` and half `high`, its thickness wandering along it, its ends chopped."""
    (start, end), rng = np.array(ends, float), model.rng
    way = unit(end - start)
    side = unit(np.cross(way, up))
    above, (across, along) = np.cross(side, way), squared(sides, power)
    shares, loops = np.r_[0, np.linspace(.012, .988, stations), 1], []
    for i, share in enumerate(shares):
        size = (1 + rng.uniform(-.07, .07, sides)) * (.86 if i in (0, len(shares) - 1) else 1)
        middle = start + (end - start) * share + rng.uniform(-.35, .35) * side + rng.uniform(-.3, .3) * above
        loops.append(middle + (across * size * wide)[:, None] * side + (along * size * high)[:, None] * above)
    model.lay(skin, loft, loops, crease=52.0, tile=90)


def bridge(shell):
    """Sixty-four logs side by side along the source's curve, on two ropes that carry them."""
    model, share = Joiner(seed=8, vary=.2), np.linspace(0, 1, len(LEFT))
    left, right = (PchipInterpolator(share, np.array(edge, float)) for edge in (LEFT, RIGHT))
    for at in (np.arange(LOGS) + .5) / LOGS:
        a, b, down = left(at), right(at), np.array((0, 0, 7.6))
        way, reach = unit(b - a), model.rng.uniform(-3, 5, 2)
        near, far = at - .5 / LOGS, at + .5 / LOGS
        pitch = np.linalg.norm(left(far) - left(near) + right(far) - right(near)) / 2
        log(model, "bark", (a - way * reach[0] - down, b + way * reach[1] - down), .53 * pitch, 7.0 * model.rng.uniform(.93, 1.05))
    places = np.linspace(0, 1, 33)
    for across in (.14, .86):
        path = left(places) * (1 - across) + right(places) * across - (0, 0, 15.6)
        model.add("rope", sweep(path, 2.6, 8, (1.0, 26.0)))
    return model


def post(shell):
    """The bridge's pole: a golden trunk squared by the ax."""
    model = Joiner(seed=3)
    log(model, "golden", ((0, 0, -54), (-1, -.5, 54)), 6.7, 6.7, 12, 8, (0, 1, 0), .62)
    return model


SKINS = {"bark": partial(patchy, BARK, (82, 38, 23), (((38, 20, 14), .3, .75), ((108, 56, 32), .14, .5)), 2),
         "golden": partial(patchy, GOLD, (146, 88, 26), (((62, 34, 14), .24, .8),), 5, 512),
         "rope": partial(rope_skin, 512, 3, (.42, .30, .18), (.08, .05, .02), 5)}
FAMILY = Family("goblin_bridge", {"cv_brdg1": bridge, "cv_brdg2": post}, SKINS, dict.fromkeys(SKINS, Look(True, glossiness=16, specular=.28)), reach=20.0, shade=.6)

if __name__ == "__main__":
    run(FAMILY, __doc__)
