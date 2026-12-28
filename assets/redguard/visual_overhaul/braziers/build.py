"""Build the goblin caverns' stone braziers: clawed fire bowls on posts, the stooping idol that holds a flame, the crooked torch."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from cage_sculpt import along, smoothstep, spline
from statue import Statue, run

#: The upright middle of the bowls on posts, as (x, y).
MIDDLE = np.array((5.5, -1.5))
#: The tall claws from their roots to their tips, as (x, y) at the heights in RISE over the rim, and their half widths.
CLAWS = (((-18, 18.5), (-19.5, 20), (-17.3, 17), (-15, 12), (-13, 4)), ((-23, -14.5), (-25, -15.5), (-22.3, -15), (-16.3, -14.7), (-8, -15)),
         ((5.5, -29), (5.7, -31), (6.3, -28.7), (8.3, -23.3), (11, -15)), ((29, -6.5), (31, -7), (28.7, -6), (24.3, -2.7), (17, 2)),
         ((14.5, 22), (15.5, 24), (14, 22.3), (9.3, 19), (3, 14)))
RISE, CLAW_WIDE = (-3, 11, 21, 32, 40), (6.4, 5.4, 4.4, 2.7, .5)
#: The tips of the short thorns round the low bowl.
THORNS = ((-23, -14), (-17, 19), (7, -30), (16, 24), (31, -7))
#: The bent pole of the torch.
POLE = ((-1.5, -2.5, -68), (-4, -5, -50), (-9, -8, -26), (-3, -2.5, -8), (4, 3.5, 9), (6, 5.5, 30), (5.5, 4.5, 50), (5, 3.5, 56))
#: The idol's right forearm from elbow to tip.
BLADE = ((45, -37, -5), (43, -56, 15), (39, -76, 34), (32, -92, 50), (26, -105, 63))


def stone(brush, seed=1):
    """Hacked cave stone: broad lumps, tool marks and grit."""
    brush.rough(.55, 22, seed)
    brush.rough(.30, 7, seed + 1)
    brush.rough(.11, 2.2, seed + 2)


def turned(brush):
    """(angle, distance out, height) of every point round the middle of a bowl."""
    x, y = (brush.points[:, :2] - MIDDLE).T
    return np.arctan2(y, x), np.hypot(x, y), brush.points[:, 2]


def coals(brush, middle, wide, seed):
    """Burnt lumps heaped in a bowl about `middle`."""
    rng = np.random.default_rng(seed)
    for way, share, size in zip(rng.uniform(0, 2 * np.pi, 22), rng.uniform(0, 1, 22) ** .6, rng.uniform(.13, .25, 22)):
        spot = (middle[0] + wide * share * np.cos(way), middle[1] + wide * share * np.sin(way), middle[2] - .12 * wide * share)
        brush.ball(spot, wide * size * rng.uniform(.7, 1.2, 3), k=.3)


def clawed_bowl(brush, rim, foot, tall):
    """A hollowed bowl gripped by five claws, or by thorns when not `tall`, on a ridged post swollen at its neck and foot."""
    turn, out, z = turned(brush)
    brush.cut(np.minimum(z - rim, 40), k=.5)
    ring = [(*(MIDDLE + 24.5 * np.array((np.cos(a), np.sin(a)))), rim - .6) for a in np.linspace(0, 2 * np.pi, 25)]
    brush.tube(ring, np.full(25, 2.5), k=2.0)
    brush.ball((*MIDDLE, rim + 7), (21, 21, 15), k=1.2, carve=True)
    coals(brush, (*MIDDLE, rim - 5.4), 15, 4)
    paths = [[(*spot, rim + rise) for spot, rise in zip(claw, RISE)] for claw in CLAWS] if tall else [
        [(*(MIDDLE + share * (np.array(tip) - MIDDLE)), rim + rise) for share, rise in ((.86, -7), (.95, -1), (1.01, 5), (1, 10))] for tip in THORNS]
    for path in paths:
        brush.tube(path, CLAW_WIDE if tall else (5.6, 5.0, 2.9, .5), k=2.4)
        place, gap = along(brush.points.astype(float), spline(path, steps=5))
        knuckle = (gap < 7) * smoothstep(4, 9, place) * smoothstep(30, 14, place)
        brush.swell(.55 * knuckle * (np.abs(np.sin(place / 1.9)) ** .5 - .6))
    neck, root = rim - 15, foot + 5
    post = smoothstep(neck + 1, neck - 6, z) * smoothstep(foot - 1, foot + 7, z)
    brush.swell(post * (1.1 * np.abs(np.sin(2.5 * turn + .035 * z + .35 * np.sin(z / 6))) ** .7 - .6))
    for height, wide, thick in ((neck - 1, 9.4, 2.0), (neck - 5.5, 9.2, 1.3), (root - 2.2, 10.2, 3.6)):
        collar = [(*(MIDDLE + wide * np.array((np.cos(a), np.sin(a)))), height + .5 * np.sin(3 * a)) for a in np.linspace(0, 2 * np.pi, 19)]
        brush.tube(collar, np.full(19, thick), k=2.6)
    stone(brush)


def idol(brush):
    """The stooping stone idol: a cowled back, ribs over a hollow belly, blade arms that end in one great claw each."""
    half = brush.fold(0.0)
    x, y, z = brush.points.T
    place, gap = along(half.points.astype(float), spline(BLADE, steps=6))
    reach = np.linalg.norm(np.diff(BLADE, axis=0), axis=1).sum()
    half.tube(BLADE, (6.0, 6.2, 5.2, 3.4, .6), k=3)
    half.tube(((33, -23, 44), (40, -26, 24), (45, -36, -4)), (9, 7.4, 6.8), k=4)
    half.tube(((45, -37, -5), (47, -28, -13), (48, -20, -18)), (5.8, 3.6, .7), k=2.5)
    half.ball((33, -22, 48), (9.5, 11, 9), k=5)
    grooved = (gap < 11) * smoothstep(.08, .16, place / reach) * smoothstep(.75, .45, place / reach)
    brush.swell(.7 * grooved * (np.abs(np.sin(place / 3.1)) ** .5 - .6))
    for step in range(4):
        rise = 5 * step
        half.tube([(2, -37 - .6 * step, 9 + rise), (11, -37 - .6 * step, 11 + rise), (19, -29, 14 + rise)], (1.5, 1.7, 1.2), k=1.2)
    cowl = smoothstep(34, 44, z) * (np.abs(x) < 34)
    fold = np.abs(np.sin(.16 * x * (1 + .012 * (y + 60)))) ** .6
    brush.swell(cowl * (1.0 * fold - .6))
    for spot in range(6):
        brush.ball((0, -10 - 2.2 * abs(spot - 1.5), 44 - 9 * spot), (3.4, 3.4, 3.0), k=2.4)
    legs = smoothstep(-28, -36, z) * smoothstep(-80, -74, z) * smoothstep(3.4, 1.0, np.abs(x))
    brush.swell(-3.0 * legs)
    for height in (-14, -18.5):
        brush.swell(1.0 * np.exp(-((z - height + .08 * y) / 1.2) ** 2) * (np.abs(x) < 22))
    for toe in (-14, -5, 4, 13):
        brush.ball((toe + .5, -44, -84), (3.8, 6.5, 4.2), k=2)
    stone(brush, 3)


def torch(brush):
    """A crooked pole like a dead branch, knotted at its bends, that opens into a cup of embers."""
    brush.clay.dist[:] = 1e3
    brush.tube(POLE, (4.6, 3.9, 4.0, 3.5, 3.4, 3.2, 3.0, 3.6), k=1)
    for spot, size in ((POLE[2], 5.0), (POLE[4], 4.5), ((6, 5.4, 40), 3.8), ((-1.8, -3, -65), 5.6)):
        brush.ball(spot, (size, size, 1.15 * size), k=2.5)
    for start, end in (((-9, -8, -26), (-15, -11, -21)), ((4, 3.5, 9), (9, 7.5, 13)), ((5.7, 5, 40), (1.5, 1.5, 44))):
        brush.tube([start, end], (2.4, 1.0), k=1.6, smooth=False)
    brush.tube([(5, 3.5, 52), (5, 3.5, 58), (5, 3.5, 63), (5, 3.5, 67)], (3.4, 5.0, 7.0, 8.0), k=1.5)
    brush.cut(brush.points[:, 2] - 67.6, k=.6)
    brush.ball((5, 3.5, 69), (6.4, 6.4, 6.6), k=.6, carve=True)
    coals(brush, (5, 3.5, 64.5), 4.6, 6)
    place, gap = along(brush.points.astype(float), spline(POLE, steps=6))
    turn = np.arctan2(brush.points[:, 1] - np.interp(brush.points[:, 2], [p[2] for p in POLE], [p[1] for p in POLE]),
                      brush.points[:, 0] - np.interp(brush.points[:, 2], [p[2] for p in POLE], [p[0] for p in POLE]))
    brush.swell(.34 * (gap < 9) * (np.abs(np.sin(2.5 * turn + place / 9 + .5 * np.sin(place / 4))) ** .6 - .6))
    brush.rough(.25, 9, 2)
    brush.rough(.10, 2.6, 3)


def bowl_tones(points, rim):
    """(moss, gold, shade): burnt coals and a sooty bowl."""
    out = np.hypot(*(points[:, :2] - MIDDLE).T)
    soot = smoothstep(21, 17, out) * smoothstep(rim - 1, rim - 3.5, points[:, 2]) * (points[:, 2] > rim - 10)
    moss = .45 * smoothstep(rim - 8, rim - 22, points[:, 2]) * (.5 + .5 * np.sin(points[:, 0] / 5 + 1.7 * np.sin(points[:, 2] / 8)))
    return np.stack([moss, 0 * soot, .92 * soot], 1)


def idol_tones(points):
    """(moss, gold, shade): moss over its back and feet, darkness under the cowl."""
    x, y, z = points.T
    moss = .6 * smoothstep(-25, -8, y) + .4 * smoothstep(-60, -80, z)
    return np.stack([moss * (.6 + .4 * np.sin(x / 7 + z / 9)), 0 * x, 0 * x], 1)


def torch_tones(points):
    """(moss, gold, shade): embers in the cup."""
    ember = smoothstep(7.2, 6, np.hypot(points[:, 0] - 5, points[:, 1] - 3.5)) * smoothstep(62, 63.5, points[:, 2]) * smoothstep(67.4, 66.6, points[:, 2])
    return np.stack([.35 * smoothstep(-20, -60, points[:, 2]), 0 * ember, .92 * ember], 1)


ROCK = {"paint": "cavestone", "cube": None, "glossiness": 15.0, "specular": .25, "rounding": 1.6}
STATUES = {
    "cv_lite1": Statue((partial(clawed_bowl, rim=23, foot=-33, tall=False),), partial(bowl_tones, rim=23), size=5.0, triangles=3200, texture=1024, **ROCK),
    "cv_lite3": Statue((partial(clawed_bowl, rim=8, foot=-48, tall=True),), partial(bowl_tones, rim=8), size=5.0, triangles=3800, texture=1024, **ROCK),
    "cv_lite4": Statue((partial(clawed_bowl, rim=23, foot=-63, tall=True),), partial(bowl_tones, rim=23), size=5.0, triangles=4000, texture=1024, **ROCK),
    "cv_lite5": Statue((idol,), idol_tones, size=4.0, triangles=6000, texture=1024, **ROCK),
    "cv_lite7": Statue((torch,), torch_tones, size=6.0, triangles=1600, texture=512, **ROCK)}

if __name__ == "__main__":
    run("braziers", STATUES, __doc__)
