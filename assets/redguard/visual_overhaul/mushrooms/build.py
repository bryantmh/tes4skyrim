"""Build the cavern mushrooms: the great crimson one, the blistered green one, and the small ringed ones that explode."""
from dataclasses import dataclass
from functools import partial
from pathlib import Path
import sys

import numpy as np
from scipy.ndimage import map_coordinates

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from parts import runs, sheet
from remodel import Family, Look, Model, run
from skins_wet import SIZE, SKINS, swelling

#: The cap from its middle out, as (share of its reach, share of its height), over and under.
OVER = ((.001, 1.0), (.06, .998), (.14, .985), (.24, .955), (.34, .905), (.44, .84), (.54, .76), (.64, .665), (.73, .565), (.81, .46), (.88, .34), (.94, .21), (.98, .09),
        (1.0, -.02), (.995, -.07), (.97, -.075))
UNDER = ((.97, -.075), (.93, -.02), (.80, .07), (.62, .17), (.44, .25), (.30, .30), (.20, .32))
#: The torn collar on the stem: (height, share of the stem's width, whether its edge is torn there).
COLLAR = [(.80, 1.02, 0), (.79, 1.35, 0), (.765, 1.75, 0), (.73, 1.95, 1), (.725, 1.90, 1), (.755, 1.6, 0), (.775, 1.02, 0)]


@dataclass(frozen=True)
class Kind:
    """A mushroom's measures: cap reach, rim height, rise, lean across y, middle, stem foot and neck, how far spots swell, texture size."""

    reach: float
    rim: float
    rise: float
    lean: float
    middle: float
    foot: float
    neck: float
    swell: float
    tile: float


GREAT, GREEN, SMALL = (Kind(203, 206, 112, .10, -12, 58, 37, 7.0, 230.0), Kind(93, 95, 50, .10, -5, 27, 17, 4.6, 120.0), Kind(29.5, 26.5, 15.5, 0.0, 0, 9, 6.6, 1.3, 48.0))


def polar(kind, profile, rounds, sides):
    """(points, angle, share out) of a leaning cap surface through `profile`, its rim waving a little."""
    share, height = np.array(profile, float).T
    at, given = np.linspace(0, 1, rounds), np.linspace(0, 1, len(share))
    fine, rise, turn = np.interp(at, given, share), np.interp(at, given, height), np.linspace(0, 2 * np.pi, sides + 1)
    wave = .022 * np.sin(3 * turn + 1) + .016 * np.sin(7 * turn) + .008 * np.sin(13 * turn + 2)
    out = kind.reach * fine[:, None] * (1 + wave * fine[:, None] ** 2)
    x, y = out * np.cos(turn), out * np.sin(turn) + kind.middle
    z = kind.rim + kind.rise * (rise[:, None] + 1.6 * wave * fine[:, None] ** 3) + kind.lean * y
    return np.stack([x, y, z], -1), turn, fine


def outward(points):
    """The unit normal at every point of a surface grid, looking up."""
    way = np.cross(np.gradient(points, axis=0), np.gradient(points, axis=1))
    way /= np.maximum(np.linalg.norm(way, axis=-1, keepdims=True), 1e-9)
    way[0] = way[1].mean(0)
    return way * np.sign(way[..., 2].mean() or 1)


def mushroom(shell, kind, cap, stem):
    """One mushroom: a cap swollen with its spots, real gills under it, and a ribbed stem spreading into the ground."""
    model = Model()
    points, _, _ = polar(kind, OVER, 40, 72)
    uv = points[..., :2] / kind.tile + .5
    raised = map_coordinates(swelling(cap), np.stack([uv[..., 1] * SIZE, uv[..., 0] * SIZE]), order=1, mode="grid-wrap")
    raised[:, -1] = raised[:, 0]
    model.add(cap, sheet(points + outward(points) * (kind.swell * raised)[..., None], uv))
    gills(model, kind)
    trunk(model, kind, stem)
    collar(model, kind, stem)
    return model


def gills(model, kind):
    """The cap's underside: folds running from the rim to the stem, every other one shorter."""
    points, turn, share = polar(kind, UNDER, 9, 144)
    fold = np.arange(145) % 2.0
    deep = np.sin(np.pi * np.clip((share - .18) / .72, 0, 1))[:, None]
    points[..., 2] -= .055 * kind.reach * fold * deep * np.where(np.arange(145) % 4 == 1, 1.0, np.clip((share[:, None] - .38) * 4, 0, 1))
    uv = np.dstack(np.broadcast_arrays((turn / (2 * np.pi) * 12)[None], (share * 2)[:, None]))
    model.add("gills", sheet(points, uv))


def stem_line(kind):
    """(shares of the height, half width, sideways bend (n,2), top) of a stem."""
    share = np.linspace(0, 1, 15)
    wide = kind.neck + (kind.foot - kind.neck) * (1 - share) ** 2.2 + .12 * kind.neck * np.sin(np.pi * share) + .35 * kind.neck * share ** 8
    bend = np.outer(np.sin(np.pi * share) * .10 * kind.neck, (1, .6)) + np.outer(kind.middle * share, (0, 1))
    return share, wide, bend, kind.rim + .26 * kind.rise + kind.lean * kind.middle


def trunk(model, kind, stem):
    """The ribbed stem, roots spreading at its foot."""
    share, wide, bend, top = stem_line(kind)
    turn = np.linspace(0, 2 * np.pi, 49)
    ribs = .05 * np.sin(5 * turn + 1) + .035 * np.sin(9 * turn) + .02 * np.sin(17 * turn + 2)
    out = wide[:, None] * (1 + ribs + .16 * np.clip(np.sin(5 * turn + .5), 0, 1) * (1 - share[:, None]) ** 5)
    height = np.broadcast_to((share * (top + 1) - 1)[:, None], out.shape)
    points = np.stack([out * np.cos(turn) + bend[:, :1], out * np.sin(turn) + bend[:, 1:], height], -1)
    uv = np.dstack(np.broadcast_arrays((turn / np.pi)[None], (1 - runs(np.column_stack([share * top, wide])) / top)[:, None]))
    model.add(stem, sheet(points, uv, flip=True))


def collar(model, kind, stem):
    """The torn skirt hanging round the stem under the cap."""
    share, wide, bend, top = stem_line(kind)
    turn, middle = np.linspace(0, 2 * np.pi, 49), [np.interp(.78, share, column) for column in (wide, *bend.T)]
    hem = .10 * np.sin(6 * turn) + .06 * np.sin(11 * turn + 1)
    out = np.array([middle[0] * size * (1 + torn * hem) for _, size, torn in COLLAR])
    height = np.array([top * (level - .03 * torn * (hem + .1)) for level, _, torn in COLLAR])
    points = np.stack([out * np.cos(turn) + middle[1], out * np.sin(turn) + middle[2], height], -1)
    model.add(stem, sheet(points, np.dstack(np.broadcast_arrays((turn / np.pi)[None], np.linspace(.1, .3, len(COLLAR))[:, None]))), .95)


LOOKS = {"crimson": Look(glossiness=60, specular=.9), "blistered": Look(glossiness=80, specular=1.1), "ringed": Look(glossiness=50, specular=.7),
         "gills": Look(True, glossiness=15, specular=.2, through=1.0), "jade": Look(True, glossiness=35, specular=.5), "tawny": Look(True, glossiness=30, specular=.4)}
MODELS = {"cv_mush1": partial(mushroom, kind=GREAT, cap="crimson", stem="jade"), "cv_mush2": partial(mushroom, kind=GREEN, cap="blistered", stem="tawny"),
          "cv_expl1": partial(mushroom, kind=SMALL, cap="ringed", stem="tawny")}
FAMILY = Family("mushrooms", MODELS, SKINS, LOOKS, reach=60.0, shade=.7, thin=(1.0, 1.5, 2.0, 2.0))

if __name__ == "__main__":
    run(FAMILY, __doc__)
