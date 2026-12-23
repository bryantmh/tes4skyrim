"""Build the three bare trees: the source's limbs rounded and gnarled, a flared root and twigs at every branch end."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent)]

from parts import resampled, sweep
from refine import Shell, unit
from remodel import Family, Look, Model, run
from setpiece import add_faces, deepened, pushed

SKINS = {"265_17": partial(deepened, "265_17", carve=46, seed=3)}
TWIGS = ((.55, .95, 34, .0), (.70, .85, 30, 2.2), (.84, .70, 36, 4.3), (.94, .6, 24, 1.1))


def tips(shell):
    """(end, start) of every limb: a point where one narrow end closes, and the middle of the ring before it."""
    links = np.unique(np.sort(shell.faces[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2)), axis=0)
    out = []
    for spot, end in enumerate(shell.points):
        around = shell.points[np.setdiff1d(links[(links == spot).any(1)], [spot])]
        if len(around) and end[2] > shell.points[:, 2].min() + 40:
            start = around.mean(0)
            reach, wide = np.linalg.norm(end - start), np.linalg.norm(around - start, axis=1).max()
            if reach > 45 and wide < .45 * reach:
                out.append((end, start))
    return out


def twigs(model, end, start, seed):
    """Forked twigs along the last stretch of a limb."""
    way, size = unit(end - start), min(np.linalg.norm(end - start), 170.0)
    side = unit(np.cross(way, (0, 0, 1) if abs(way[2]) < .9 else (0, 1, 0)))
    other = np.cross(way, side)
    for place, share, lean, turn in TWIGS:
        out = np.cos(turn + seed) * side + np.sin(turn + seed) * other
        ahead = np.cos(np.radians(lean)) * way + np.sin(np.radians(lean)) * out
        foot = start + (end - start) * place
        bend = foot + ahead * size * .22 * share + out * size * .03
        tip = foot + ahead * size * .5 * share + np.array((0, 0, size * .06))
        thick = max(1.8, size * .02)
        model.add("265_17", sweep(resampled(np.array([foot, bend, tip]), 6), np.linspace(thick, .7, 6), 5, (.3, 60.0)))


def flared(shell):
    """`shell` with its foot widened into roots."""
    points, low = shell.points.copy(), shell.points[:, 2].min()
    foot = points[points[:, 2] < low + 30, :2].mean(0)
    angle = np.arctan2(points[:, 1] - foot[1], points[:, 0] - foot[0])
    grow = .55 * np.exp(-(points[:, 2] - low) / 38) * (1 + .5 * np.sin(angle * 4))
    points[:, :2] += (points[:, :2] - foot) * grow[:, None]
    return Shell(points, shell.faces, shell.uv, shell.page)


def tree(shell):
    """A bare tree."""
    model = Model()
    for i, (end, start) in enumerate(tips(shell)):
        twigs(model, end, start, i * 1.7)
    fine = flared(shell.rounded(125, .85, 15, .26))
    add_faces(model, pushed(fine, shell, SKINS, {"265_17": 3.5}), 80)
    return model


FAMILY = Family("barren_trees", dict.fromkeys(("nctree1", "nctree02", "nctree03"), tree), SKINS,
                {"265_17": Look(glossiness=9, specular=.2)}, reach=45.0, shade=.6)

if __name__ == "__main__":
    run(FAMILY, __doc__)
