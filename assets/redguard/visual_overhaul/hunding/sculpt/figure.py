"""The whole Hunding figure as one callable form: the rounded source cage plus every sculpted region."""
from functools import lru_cache
from pathlib import Path

import numpy as np

from arms import forge_shield, forge_sword
from cage_sculpt import Clay, load_cage, smoothstep
import heads
import limbs
from relief import designs
from source_cage import rounding

GILT, SKIN = 1.0, 9.0
COLLAR_TOP = [(-166, -150, 162), (-78, -192, 146), (6, -150, 162), (22, 64, 172), (-78, 106, 172), (-178, 64, 172)]
COLLAR_FOOT = [(-166, -150, 112), (-78, -184, 82), (6, -150, 112), (22, 64, 120), (-78, 106, 120), (-178, 64, 120)]
ROBE_FRONT = [(8, -148, 112), (22, -162, 40), (30, -177, -50), (30, -160, -122), (30, -121, -168), (10, -112, -230),
              (-14, -124, -296)]
ROBE_BACK = [(22, 66, 118), (34, 92, 40), (34, 76, -50), (34, 32, -168), (48, 40, -230), (56, 60, -280)]
AWAY = [((-318, -575, 130), (-318, -932, 1340)), ((348, -54, -300), (348, -54, -1300)),
        ((348, -250, -350), (348, -160, -1000)), ((348, 150, -350), (348, 60, -1000))]


@lru_cache(1)
def plates():
    """The traced plate designs, drawn once per process."""
    return designs()


def lay_plates(clay, cage):
    """Raise the painted cuirass and greave plates where the source projects them."""
    for name, high, bead in (("chest", 15, 2.2), ("back", 11, 2), ("greave_front", 9, 1.8), ("greave_side", 8, 1.8)):
        cover = cage.mask(name, clay.points)
        if name in ("chest", "back"):
            cover = cover * smoothstep(-300, -276, clay.points[:, 2])
        near = np.flatnonzero(cover > .02)
        if len(near):
            full, edge = plates()[name].sample(clay.points[near])
            clay.dist[near] -= cover[near] * (high * (full - .62) + bead * edge)
            clay.material[near] = np.maximum(clay.material[near], .75 * edge * cover[near])


def shape_torso(clay):
    """Breastbone medallion, waist belt and the gorget with its row of bosses."""
    clay.ball((-71, -214, 26), (13, 9, 19), k=3, material=GILT)
    near = clay.near(np.array((-275., -200, -330)), np.array((120., 90, -265)), 0)
    z = clay.points[near, 2] + 298
    clay.dist[near] -= 8 * np.exp(-(z / 13) ** 6) + 4 * np.exp(-((np.abs(z) - 12) / 3.6) ** 2)
    clay.material[near] = np.maximum(clay.material[near], np.exp(-((np.abs(z) - 12) / 4) ** 4))
    clay.tube(COLLAR_TOP, 7, k=3, closed=True, material=GILT)
    clay.tube(COLLAR_FOOT, 6, k=3, closed=True, material=GILT)
    middle = (np.array(COLLAR_TOP, float) + COLLAR_FOOT) / 2
    for a, b in zip(middle, np.roll(middle, -1, axis=0)):
        for t in (.1, .3, .5, .7, .9):
            clay.ball(a + (b - a) * t, (9, 9, 14), k=3)


def fold_wave(turn, count, sharp=.75):
    """Rounded cloth crests with tight valleys, -.6 to .4."""
    return np.abs(np.sin(turn * count / 2)) ** sharp - .6


def drape_robe(clay, cage):
    """Hanging folds of the skirt, and the gathered cloth pulled from the left shoulder to the waist."""
    cloth = cage.mask("robe", clay.points)
    near = np.flatnonzero(cloth > .02)
    if not len(near):
        return
    x, y, z = clay.points[near].T
    turn = np.arctan2(y - 40, x + 10)
    down = np.clip((-300 - z) / 1036, 0, 1)
    sway = .16 * np.sin(z / 210 + 2 * turn) + .07 * np.sin(z / 87 + 5 * turn)
    skirt = (5 + 14 * down ** .7) * fold_wave(turn + sway, 19) + 1.2 * down * fold_wave(turn - sway + .3, 43, 1.2)
    pull = np.arctan2(y + 30, x - 5) + (z - 100) * .0016 + .1 * np.sin(z / 60)
    shoulder = 10 * fold_wave(pull, 15) + 2.5 * fold_wave(pull + .1 * np.sin(z / 37), 34, 1.2)
    skirt = skirt * (.2 + .8 * smoothstep(320, 130, y))
    hang, hem = smoothstep(-270, -330, z), np.exp(-((z + 1300) / 9) ** 4)
    clay.dist[near] -= cloth[near] * (hang * (skirt + 5 * hem) + (1 - hang) * shoulder)
    clay.material[near] = np.maximum(clay.material[near], cloth[near] * .8 * hem)


def border_robe(clay):
    """The robe's rolled edge where it crosses the cuirass, and its shoulder brooch."""
    for edge in (ROBE_FRONT, ROBE_BACK):
        clay.tube(edge, 9, k=5)
        clay.tube([(x - 8, y + 3 * np.sign(y), z) for x, y, z in edge], 3, k=2, material=GILT)
    clay.ball((34, -158, 96), (20, 11, 20), k=3, material=GILT)
    clay.ball((34, -167, 96), (10, 8, 10), k=1.5, material=GILT)


def open_door(clay):
    """The walk-in doorway to the chamber: its passage at the source's size, framed by a molding."""
    frame = [(-64, 90, -276), (-64, 90, -92), (0, 94, -66), (64, 90, -92), (64, 90, -276)]
    clay.tube(frame, 9, k=4, material=GILT, smooth=False)
    near = clay.near(np.array((-60., 50, -268)), np.array((60., 130, -84)), 12)
    x, y, z = clay.points[near].T
    right = np.interp(y, (54, 84), (36, 54))
    left = np.interp(y, (54, 84), (-58, -54))
    passage = np.max([x - right, left - x, z + 84, -268 - z, 50 - y], axis=0)
    clay.blend(near, passage, .5, carve=True)


class Figure:
    """Points in, sculpted clay out; carries only the cage folder so workers can unpickle it cheaply."""

    reach = 70.0

    def __init__(self, folder):
        """Work from the cage saved in `folder`; the chamber's own cage sits beside it in `cage_room`."""
        self.folder = str(folder)
        self.room = str(Path(folder).parent / "cage_room")

    def cover_room(self, clay):
        """Keep the torso at least SKIN thick around the chamber."""
        near = clay.near(np.array((-245., -185, -275)), np.array((85., 70, 72)), SKIN)
        if len(near):
            points = clay.points[near]
            gap = load_cage(self.room).distance(points, np.full(len(points), 5.0)) - SKIN
            gap = np.maximum(gap, points[:, 1] - 45)
            clay.blend(near, gap, 8)

    def guide(self, points):
        """A rough distance that also covers the sword and shield, which the cage leaves out."""
        cage = load_cage(self.folder)
        dist = np.abs(cage.distance(points, np.full(len(points), 8.0)))
        dist[points[:, 2] > 470] = 1e3
        for a, b in AWAY:
            line = np.linspace(a, b, 24)
            gap = np.linalg.norm(points[:, None] - line, axis=2).min(1)
            dist = np.minimum(dist, np.maximum(gap - 90, 0))
        return dist

    def __call__(self, points):
        """Sculpt the clay at `points`."""
        cage = load_cage(self.folder)
        lifted = np.column_stack([points[:, :2], np.maximum(points[:, 2], -1296)])
        dist = cage.distance(lifted, rounding(cage, lifted)).astype(np.float32)
        dist[(points[:, 2] > 470) | (points[:, 0] > 326)] = 1e3
        clay = Clay(points, dist)
        lay_plates(clay, cage)
        drape_robe(clay, cage)
        for stroke in (limbs.plate_leg, limbs.shoe_foot, shape_torso, border_robe, limbs.plate_right_arm,
                       limbs.plate_left_arm, heads.carve_helm, heads.carve_face, heads.carve_mouth, heads.carve_goblin,
                       heads.carve_goblin_ears, heads.carve_goblin_jaw, limbs.close_left_hand, limbs.close_right_hand,
                       forge_sword, forge_shield):
            stroke(clay)
        self.cover_room(clay)
        open_door(clay)
        clay.dist[:] = np.maximum(clay.dist, -1338 - points[:, 2])
        return clay
