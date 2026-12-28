"""Build N'Gasta's swamp sculptures: the mossy horns, the two horned blade sculptures and their carved stone base."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from cage_sculpt import along, smoothstep, spline
from statue import Statue, inside, run

ARC = ((95, 305), (190, 205), (250, 75), (240, -60), (185, -165), (70, -250), (-60, -268), (-180, -215), (-240, -165), (-300, -100))
SPINE = ((-15, 205), (30, 110), (35, 20), (5, -30), (-5, -90), (-36, -225))
CRESCENT = ((0, 142), (-85, 105), (-116, 25), (-112, -40), (-80, -98), (0, -142))
SPUR = ((-112, 12), (-60, 14), (-30, 6), (-7, -8))
CROOK = ((48, -80), (42, -20), (36, 30), (20, 62), (-10, 74), (-40, 66), (-44, 10))
BARB = ((-8, 62), (-13, 32), (-10, 6), (13, -20))
HOOK = ((58, 16), (30, 20), (0, 10), (-42, 3), (-70, -20))
PLATE = ((68, 37), (62, 5), (64, -36))


def blades(brush, planes, pitch, joints=()):
    """Horned blades in place of the source's flat slabs, with growth rings across them.

    `planes` are (axis across the slab, its middle, its half thickness, the lines that run along it); a
    thin horn along each of the `joints` ties tips that meet.
    """
    parts = [brush.lens(axis, middle, half) for axis, middle, half, _ in planes]
    brush.clay.dist[:] = np.min(parts, axis=0)
    solid = np.zeros(len(brush.points))
    for axis, middle, half, lines in planes:
        flat = brush.points.copy()
        flat[:, axis] = middle
        own = (np.abs(brush.points[:, axis] - middle) < 1.3 * half) * smoothstep(.1 * half, .9 * half, brush.depth(flat))
        solid = np.maximum(solid, own)
        paths = [spline(np.insert(np.array(line, float), axis, middle, axis=1), steps=4) for line in lines]
        places, gaps = (np.array(rows) for rows in zip(*(along(brush.points.astype(float), path) for path in paths)))
        nearest = gaps.argmin(0), np.arange(gaps.shape[1])
        growth_rings(brush, own, places[nearest], gaps[nearest], half, pitch)
    for joint in joints:
        brush.tube(joint, (4.5, 3.6, 4.5), k=3)
    brush.rough(.08 * planes[0][2] * (.15 + .85 * solid), 2.6 * planes[0][2], 5)


def growth_rings(brush, own, place, gap, half, pitch):
    """Uneven horn ridges every `pitch` or so of `place`, fading in stretches, with fibers running along the horn."""
    near = own * smoothstep(3.2 * half, 1.6 * half, gap)
    turn = (place + .15 * gap + 1.1 * pitch * np.sin(place / (3.7 * pitch)) + .3 * pitch * np.sin(place / (1.3 * pitch) + 2)) / pitch
    worn = .55 + .45 * np.sin(place / (5.3 * pitch) + 1)
    wave = np.mod(turn, 1)
    lip = smoothstep(0, .75, wave) * smoothstep(1, .88, wave)
    fiber = np.sin(gap / half * 23 + np.sin(place / pitch / 2.3)) * (.5 + .5 * np.sin(gap / half * 7 + place / pitch / 3))
    brush.swell(near * half * (.16 * worn * (lip - .5) + .014 * fiber))


def panel(shape, both=True):
    """A drawing in the source page's pixels as (across, up) units on a side of the base; `both` mirrors it."""
    drawn = [((px - 64) / 128 * 179, -36 - py / 128 * 200) for px, py in shape]
    return tuple(drawn + [(-x, z) for x, z in drawn[::-1]]) if both else tuple(drawn)


def sides(points):
    """(distance along its side, distance out, height) of each point of the twelve-sided base."""
    x, y, z = points.T
    way = np.round(np.arctan2(y, x) / (np.pi / 6)) * np.pi / 6
    return np.stack([y * np.cos(way) - x * np.sin(way), x * np.cos(way) + y * np.sin(way), z], 1)


FIELD = (panel(((64, 13), (93, 13), (112, 38), (112, 93), (92, 114), (64, 114))),)
MASK = (panel(((64, 26), (72, 40), (78, 51), (85, 53), (92, 46), (101, 30), (101, 44), (97, 56), (90, 62), (76, 63), (70, 78), (64, 88))),)
SHIELD = (panel(((64, 84), (71, 78), (77, 66), (86, 65), (84, 73), (76, 88), (64, 101))),)
HOLLOW = (panel(((64, 33), (69, 45), (71, 58), (64, 81))),)
STUDS = tuple(panel(((c - 7, top), (c, tip), (c + 7, top)), both=False) for c in (13.5, 114.5) for top, tip in ((14, 25), (113, 102)))


def cap_edge(points):
    """How far a point of the neck lies above the lower edge of its cap, which has a tooth every eighth of a turn."""
    around = np.mod(np.arctan2(points[:, 1], points[:, 0]) + np.pi / 8, np.pi / 4) - np.pi / 8
    return np.maximum(points[:, 2] - 203, np.minimum(30 - 205 * np.abs(around), points[:, 2] - 166))


def stone_base(brush):
    """The twelve-sided base: a horned mask in a sunken panel on every side, a toothed cap round the neck, worn stone."""
    rows = sides(brush.points)
    side = np.flatnonzero((rows[:, 1] > 300) & (rows[:, 2] < -34) & (rows[:, 2] > -238))
    flat, lift = rows[side][:, [0, 2]], np.zeros(len(rows))
    depths = [inside(flat, shapes) for shapes in (FIELD, MASK, SHIELD, HOLLOW, STUDS)]
    field, mask, shield, hollow, studs = depths
    height = -8 * smoothstep(-1, 5, field) + 1.6 * np.exp(-((field + 3) / 1.6) ** 2)
    height += 10 * np.maximum(np.sqrt(smoothstep(-1.5, 9, mask)), .8 * np.sqrt(smoothstep(-1.5, 9, shield)))
    height += 6 * smoothstep(-.5, 7, studs) - 5 * smoothstep(-1, 5, hollow)
    lift[side] = height
    cap = (rows[:, 2] > 100) * ((rows[:, 1] > 185) | (rows[:, 2] > 222)) * smoothstep(-2, 2, cap_edge(brush.points))
    gold = .7 * cap * (rows[:, 1] > 190)
    gold[side] = .8 * np.maximum(smoothstep(0, 2, np.maximum(mask, shield)) * (1 - .8 * smoothstep(0, 3, hollow)), smoothstep(0, 2, studs))
    brush.swell(lift + 7 * cap, gold)
    brush.rough(1.3, 60, 2)
    brush.rough(.55, 15, 4)
    for step in range(12):
        rim = (step + .5) * np.pi / 6
        brush.nicks([(346 * np.cos(rim), 346 * np.sin(rim), -36), (346 * np.cos(rim), 346 * np.sin(rim), -236)], 3, 6, step)


def base_tones(points):
    """The base's sunken fields are dark, the slope and neck plain stone."""
    rows = sides(points)
    amounts = np.zeros((len(points), 3))
    side = np.flatnonzero((rows[:, 1] > 300) & (rows[:, 2] < -34) & (rows[:, 2] > -238))
    flat = rows[side][:, [0, 2]]
    amounts[side, 0] = .25 + .6 * smoothstep(-1, 2, inside(flat, FIELD)) * smoothstep(1, -1, np.maximum(inside(flat, MASK), inside(flat, SHIELD)))
    return amounts


def reddened(where, points):
    """Olive horn that turns rusty red where `where(x, z)`, in units, is above zero, over about 40 units."""
    x, y, z = points.T
    mottled = 14 * np.sin(x / 9 + 1.3 * np.sin(z / 13)) * np.sin(y / 11 + z / 8 + 1.1 * np.sin(x / 17))
    red = smoothstep(-20, 20, where(x, z) + mottled)
    return np.stack([.9 * red, .25 * (1 - red), 0 * red], 1)


def low_red(x, z):
    """The lower half."""
    return -z


def shaft_red(x, z):
    """A horn's shaft."""
    return -20 - z


def foot_red(x, z):
    """Only the ends of the crooked horn."""
    return np.abs(z) - 30


def tips_red(x, z):
    """The great arc's upper tip and the lower half of the spine that stands in it."""
    return np.where(np.abs(x) < 60, np.minimum(45 - z, z + 215), z - 60)


TIES = tuple(((*(-34 * way), 129 * end), (0, 0, 139 * end), (*(34 * way), 129 * end)) for way in np.eye(2) for end in (1, -1))
TIES += tuple(((*(-12 * way), -5), (0, 0, -12), (*(12 * way), -5)) for way in np.eye(2))
HORN = {"paint": "swamp", "cube": None, "glossiness": 25.0, "specular": .45}
STATUES = {
    "nchorn1": Statue((partial(blades, planes=((0, 0, 12, (CROOK, BARB)),), pitch=7),), partial(reddened, shaft_red), size=3.0, triangles=3000, texture=1024, **HORN),
    "nchorn2": Statue((partial(blades, planes=((0, 0, 10, (HOOK, PLATE)),), pitch=6.5),), partial(reddened, foot_red), size=3.0, triangles=2600, texture=1024, **HORN),
    "ncsculp1": Statue((stone_base,), base_tones, rounding=2.0, size=2.0, triangles=12000, paint="mossy", cube=None,
                       glossiness=20.0, specular=.35),
    "ncsculp2": Statue((partial(blades, planes=((1, -51.5, 16.5, (ARC,)), (0, -3.5, 8, (SPINE,))), pitch=17),), partial(reddened, tips_red), size=2.5,
                       triangles=6000, texture=1024, **HORN),
    "ncsculp3": Statue((partial(blades, pitch=10, joints=TIES, planes=tuple(
        (axis, 0, 8, tuple(tuple((side * a, b) for a, b in line) for side in (1, -1) for line in (CRESCENT, SPUR)))
        for axis in (0, 1))),), partial(reddened, low_red), size=3.0, triangles=7000, texture=1024, **HORN)}

if __name__ == "__main__":
    run("swamp_sculptures", STATUES, __doc__)
