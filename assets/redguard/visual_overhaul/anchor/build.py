"""Build the great iron anchor on the harbor tower's floor: forged shank, arms and palms, its stock and ring, pitted and rusting."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from joinery import Joiner, loft, patchy
from parts import beam, lathe, resampled, sweep
from remodel import Family, Look, run
from scans import Stuff

IRON = Stuff("Metal023", .8, relief=2.6, contrast=1.1, gloss=.35, hue=.4)
#: The middle of the iron, above the floor it lies on.
HIGH = 4.0
#: Half of a palm's outline from its root to its point: (along, half width, half thickness).
PALM = ((-3.2, 4.4, 3.0), (-2.4, 8.6, 3.4), (-.2, 11.4, 3.2), (1.6, 10.2, 3.0), (5.2, 6.6, 2.5), (9.4, 2.9, 1.7), (12.6, .5, .5))


def forged(path, wide, thick):
    """A hammered bar along `path` (x, y places), `wide` across in the anchor's plane and `thick` out of it at each place."""
    path = np.column_stack([path, np.full(len(path), HIGH)])
    way = np.gradient(path, axis=0)
    side = np.cross(way / np.linalg.norm(way, axis=1)[:, None], (0, 0, 1))
    sizes = np.column_stack([wide, thick]) * (1 + np.random.default_rng(len(path)).uniform(-.02, .02, (len(path), 2)))
    outline = beam(.5, .5, .3)[:-1]
    loops = path[:, None] + outline[None, :, :1] * sizes[:, None, :1] * side[:, None] + outline[None, :, 1:] * sizes[:, None, 1:] * np.array((0, 0, 1))
    return loft(loops, 1, crease=44.0, tile=40.0)


def palm(side):
    """One arm's palm: a broad barbed blade, thick at its root and drawn thin to its point and edges."""
    way, across = np.array((side * .7071, .7071, 0)), np.array((.7071, -side * .7071, 0))
    root, loops = np.array((side * 62.5, -28.5, HIGH)), []
    ring = ((-1, 0), (-.55, -.8), (0, -1.15), (.55, -.8), (1, 0), (.55, .8), (0, 1.15), (-.55, .8))
    for along, half, thick in PALM:
        loops.append([root + way * (along - 2.4 * abs(a) * (along < 1)) + across * a * half + (0, 0, b * thick) for a, b in ring])
    return loft(np.array(loops), 2, crease=38.0, tile=40.0)


def anchor(shell):
    """The anchor lying flat, its crown toward -y."""
    model, up = Joiner(seed=71), np.linspace(46, -56, 12)
    model.add("iron", forged(np.column_stack([0 * up, up]), np.interp(up, (-56, -40, 36, 46), (17, 14, 8.4, 7.4)), np.interp(up, (-56, 46), (8, 6.4))))
    for side in (-1, 1):
        arm = resampled(np.array([(0, -55, 0), (side * 18, -53, 0), (side * 37, -48, 0), (side * 52, -39, 0), (side * 64, -27, 0)], float), 12)[:, :2]
        model.add("iron", forged(arm, np.linspace(14.5, 8, 12), np.linspace(8, 6, 12)))
        model.add("iron", palm(side))
        model.add("iron", lathe((side * 11.3, 37, HIGH), (side, 0, 0), ((-9, 3.5), (0, 3.4), (.4, 3.9), (1.6, 3.9), (2.2, 2.8), (2.4, .02)), 12, (.6, 40.0)))
    crown = resampled(np.array([(-7, -57.5, 0), (0, -62.4, 0), (7, -57.5, 0)], float), 5)[:, :2]
    model.add("iron", forged(crown, (2, 6, 8, 6, 2), (6, 7.6, 7.8, 7.6, 6)))
    model.box("iron", (-5.6, 32.6, HIGH - 3.9), (5.6, 41.4, HIGH + 3.9), 0, bevel=.9, tint=.95)
    turn = np.linspace(0, 2 * np.pi, 25)
    ring = np.column_stack([6.7 * np.cos(turn), 52.4 + 7.4 * np.sin(turn), HIGH + .5 * np.sin(turn + 1)])
    model.add("iron", sweep(ring, 1.65, 10, (1.0, 40.0)))
    return model


SKINS = {"iron": partial(patchy, IRON, (50, 47, 45), (((78, 46, 30), .22, .5), ((30, 28, 27), .25, .5)), 3, 1024, .4)}
FAMILY = Family("anchor", {"ht_ankor": anchor}, SKINS, {"iron": Look(glossiness=30, specular=.5)}, reach=12.0, shade=.6, thin=.2)

if __name__ == "__main__":
    run(FAMILY, __doc__)
