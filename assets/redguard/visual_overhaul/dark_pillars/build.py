"""Build the Necromancer's Isle pillars: the skull pillar, the plain pedestal, the post with three claws and the spiked post."""
from functools import partial
from pathlib import Path
import sys

import numpy as np
from scipy.ndimage import map_coordinates

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from cage_sculpt import along, smoothstep, spline
from statue import TEXELS, Brush, Statue, grooves, inside, run

#: The joints between a green base's fitted stones: (share of a quarter turn, share of its height from the top).
JOINTS = (((-.4, .07), (.2, .08), (.6, .065), (1.4, .075)), ((-.4, .915), (.25, .92), (.7, .91), (1.4, .915)),
          ((.20, .08), (.16, .17), (.13, .25), (.33, .42), (.36, .5), (.15, .6)), ((.70, .07), (.66, .17), (.63, .25), (.84, .42), (.80, .5), (.65, .6)),
          ((.15, .6), (.28, .72), (.25, .92)), ((.65, .6), (.78, .72), (.73, .91)), ((.36, .5), (.5, .47), (.65, .6)), ((.80, .5), (.98, .47), (1.15, .6)),
          ((-.2, .5), (-.02, .47), (.15, .6)))
#: How much larger the skulls stand than they are drawn in `skull`.
GROWN = 1.2
#: The two claws of one arm from root to tip as (out from the post's middle, height), and their half widths.
OUTER = ((22, 84), (38, 128), (58, 165), (88, 179), (111, 163), (118, 140), (115, 112))
INNER = ((40, 122), (62, 150), (81, 143), (83, 118), (72, 99), (53, 84))
OUTER_WIDE, INNER_WIDE = (11, 15, 16, 13, 9, 5.6, .7), (11, 13, 10.5, 8, 5, .6)
#: The sunken panels of the spiked post, as (across, height).
LOWER = ((-15.5, 7), (-8, 11), (-6.6, 9), (-6.2, 0), (6.2, 0), (6.6, 9), (8, 11), (15.5, 7), (15.5, -31), (11.5, -31.5), (10.6, -38), (5, -40.5),
         (0, -36.5), (-5, -40.5), (-10.6, -38), (-11.5, -31.5), (-15.5, -31))
UPPER = ((-15.5, 71), (15.5, 71), (15.5, 54), (11.5, 53.5), (10.6, 47), (5, 44.5), (0, 48.5), (-5, 44.5), (-10.6, 47), (-11.5, 53.5), (-15.5, 54))


def stone(brush, size, seed):
    """Old cut stone: worn hollows, chisel marks and grit, `size` units broad at the coarsest."""
    brush.rough(.022 * size, size, seed)
    brush.rough(.011 * size, .3 * size, seed + 1)
    brush.rough(.004 * size, .09 * size, seed + 2)


def fissures(brush, starts, long, wide, seed):
    """Cracks that wander from the points `starts` over the surface, thinning out over `long` units."""
    rng = np.random.default_rng(seed)
    for start, way in starts:
        way, path = np.array(way, float), [np.array(start, float)]
        for _ in range(7):
            turn = rng.normal(size=3) * .55 * np.linalg.norm(way)
            path.append(path[-1] + (way + turn * (np.abs(way) > .05)) * long / 7)
        brush.tube(path, wide * np.linspace(1, .25, 8), k=.5 * wide, carve=True, smooth=False)


def fitted(brush, middle, foot, top, seed, high=121, wide=146):
    """Work a drum between the heights `foot` and `top` into irregular fitted stones with deep, worn joints.

    The pattern is `high` units tall from the `top` down, and `wide` for each quarter of its round.
    """
    x, y = (brush.points[:, :2] - middle).T
    share, z = np.mod(np.arctan2(y, x) / (np.pi / 2), 4), brush.points[:, 2]
    flat = np.column_stack([np.mod(share, 1) * wide, top - z])
    low, gaps = grooves(tuple(tuple((u * wide, v * high) for u, v in line) for line in JOINTS), ())
    wander = np.column_stack([np.sin(z / 9 + 7 * share), np.sin(6 * np.pi * share + z / 14)])
    gap = map_coordinates(gaps, ((flat + 1.3 * wander - low) * TEXELS).T[::-1], order=1, mode="nearest")
    where = smoothstep(foot - 2, foot + 2, z) * smoothstep(top + 1.5, top - 1.5, z)
    lean = .5 * np.sin(4 * np.pi * share + seed) * np.sin(z / 19 + seed)
    brush.swell(where * (3.4 * (1 - np.exp(-(gap / 3.2) ** 1.4)) - 2.7 - 1.6 * np.exp(-(gap / 1.1) ** 2) + lean))


def skull(face):
    """A skull standing half out of the wall, on a frame whose z looks out of it: brow, sockets, cheekbones, nose and teeth."""
    half = face.fold(0.0)
    face.ball((0, 14, 1), (29, 25, 17), k=3)
    face.ball((0, -8, 1), (20, 18, 13), k=4)
    half.tube(((4, 1.5, 14.5), (13, 4.5, 15.5), (23, 1, 10)), (3.2, 3.8, 2.8), k=3)
    half.tube(((26, -2, 6), (21, -11, 11), (12, -14, 13)), (3.4, 4.2, 3.2), k=2.6)
    half.tube(((21, -13, 4), (17, -23, 6), (9, -30, 8), (0, -32, 9)), (3.4, 3.6, 3.8, 4.0), k=3)
    face.ball((0, -21, 5), (13, 9, 10), k=3)
    half.ball((12.2, -4.5, 16), (8.4, 7.2, 10), k=1.6, carve=True)
    half.ball((12.2, -4.5, 8), (5.4, 4.8, 7), k=2, carve=True)
    half.tube(((2.2, -9, 17), (3.2, -15.5, 16)), (2.0, 2.9), k=1.0, carve=True)
    half.ball((17, -20, 13), (4.5, 6, 6), k=2, carve=True)
    for tooth in range(4):
        half.ball((1.7 + 3.3 * tooth, -22.6 + .25 * tooth ** 2, 15.2 - .55 * tooth ** 2), (1.55, 2.9, 1.7), k=.35)
        half.ball((1.7 + 3.2 * tooth, -28.4 + .3 * tooth ** 2, 14.0 - .55 * tooth ** 2), (1.5, 2.5, 1.6), k=.35)
    face.tube([(x, -25.5 + .035 * x * x, 16.4 - .06 * x * x) for x in np.linspace(-13, 13, 9)], np.full(9, .7), k=.5, carve=True)
    face.tube(((10, 36, 10), (6, 29, 15), (8, 22, 18), (3, 15, 19)), (1.0, .9, .7, .3), k=.5, carve=True, smooth=False)
    x, y, z = face.points.T
    face.swell(0 * x, .6 * smoothstep(1.5, 5, z) * (np.abs(x) < 32) * (y > -38) * (y < 42))


def faces(brush, middle, out, height):
    """The brush in the frame of each of the four sides of a square shaft, its z looking outward, in skulls' units."""
    for x, y in ((0, -1), (1, 0), (0, 1), (-1, 0)):
        side = brush.local((middle[0] + out * x, middle[1] + out * y, height), np.array(((-y, x, 0), (0, 0, 1), (x, y, 0)), float))
        yield Brush(side.clay, side.size * GROWN)


def chipped(brush, middle, half, low, high, count, size, seed):
    """Chips off the four upright edges of a square shaft."""
    for step, (x, y) in enumerate(((1, 1), (1, -1), (-1, -1), (-1, 1))):
        spot = (middle[0] + half * x, middle[1] + half * y)
        brush.nicks([(*spot, low), (*spot, high)], count, size, seed + step)


def skull_pillar(brush):
    """The pillar with a skull on each side of its waist, between a drum of fitted stones and a flaring stone bowl."""
    middle = (0, 2.5)
    fitted(brush, middle, -144, -23, 1)
    fitted(brush, middle, 172, 233, 4, high=88)
    x, y, z = brush.points.T
    brush.ball((*middle, 236), (82, 82, 40), k=3, carve=True)
    brush.tube([(88 * np.cos(a), 2.5 + 88 * np.sin(a), 231) for a in np.linspace(np.pi / 8, 2.125 * np.pi, 9)], np.full(9, 4.6), k=3, smooth=False)
    square = np.maximum(np.abs(x), np.abs(y - 2.5))
    brush.swell(2.6 * (np.exp(-((z - 91) / 2.6) ** 4) + np.exp(-((z - 136) / 2.6) ** 4)) * (square > 50) - 1.6 * np.exp(-((z - 113) / 9) ** 4) * (square < 50))
    for face in faces(brush, middle, 57.5, 49):
        skull(face)
    chipped(brush, middle, 58, 2, 94, 5, 5, 3)
    chipped(brush, middle, 58, 132, 168, 3, 5, 9)
    fissures(brush, (((-59, -40, 80), (.1, 1, -.9)), ((40, -57, 8), (.8, 0, .9)), ((59, 45, 70), (0, -.7, -1)), ((-45, 61, 90), (.7, 0, -1)),
                     ((-20, -56, 160), (.9, 0, -.5)), ((60, 5, 160), (0, .9, -.4)), ((30, -90, -40), (.3, .3, -1)), ((-93, 20, -60), (0, -.5, -1))), 46, 2.2, 5)
    stone(brush, 34, 2)


def pedestal(brush):
    """The plain square pedestal on its drum of fitted stones, its shaft drafted along the edges and cracked."""
    middle = (0, .5)
    fitted(brush, middle, -124, -3, 1)
    x, y, z = brush.points.T
    flat = np.minimum(np.abs(x), np.abs(y - .5))
    border = np.minimum(57 - flat, np.minimum(z - 20, 128 - z))
    shaft = (z > 22) * (np.maximum(np.abs(x), np.abs(y - .5)) > 48) * (z < 127)
    brush.swell(shaft * 1.8 * (smoothstep(7, 9.5, border) - .5))
    chipped(brush, middle, 57.5, 24, 126, 7, 6, 3)
    for low, high in (((-57, -56), (57, -56)), ((57, -56), (57, 57)), ((57, 57), (-57, 57)), ((-57, 57), (-57, -56))):
        brush.nicks([(*low, 128), (*high, 128)], 5, 5.5, int(low[0] + 2 * high[1]) % 97)
    fissures(brush, (((-57, -30, 126), (0, .5, -1)), ((20, -56, 127), (.4, 0, -1)), ((58, 40, 110), (0, -.8, -.6)), ((-30, 57, 60), (.9, 0, .5)),
                     ((-50, -56, 40), (1, 0, .3)), ((58, -40, 30), (0, .6, .7)), ((-20, -92, -40), (.6, -.1, -1))), 66, 2.4, 8)
    stone(brush, 38, 6)


def arms():
    """(rows, middle) of each arm's frame: x out of the post, y across it, z up."""
    for x, y in ((1, 0), (-1, 0), (0, -1)):
        yield np.array(((x, y, 0), (-y, x, 0), (0, 0, 1)), float), np.array((0, 47, 0.0))


def clawed_post(brush):
    """A square post that three pairs of great ringed claws grow out of, splitting the stone round their roots."""
    x, y, z = brush.points.T
    brush.clay.dist[:] = 1e3
    brush.slab((0, 47, -24.5), (28, 28, 167.5), rounding=1.6, k=.4)
    chipped(brush, (0, 47), 27.5, -185, 140, 14, 4.5, 2)
    fissures(brush, (((27, 40, 70), (0, .3, -1)), ((-28, 52, 72), (0, -.3, -1)), ((4, 19, 68), (.25, 0, -1)), ((-10, 75, 130), (.4, 0, -1)),
                     ((28, 60, -60), (0, -.6, -1)), ((-28, 30, -40), (0, .5, -1)), ((-15, 19, -70), (.5, 0, -1))), 80, 2.0, 4)
    stone(brush, 26, 3)
    for rows, middle in arms():
        arm = brush.local(middle, rows)
        spots = arm.points.astype(float)
        for path, wide in ((OUTER, OUTER_WIDE), (INNER, INNER_WIDE)):
            line = spline(np.array([(out, 0, up, thick) for (out, up), thick in zip(path, wide)], float), steps=6)
            arm.tube(line[:, :3], line[:, 3], k=5)
        arm.tube(((25, 0, 56), (27, 0, 72), (30, 0, 100)), (3.5, 9, 13), k=6)
        arm.tube(((26, -11, 74), (31, -13, 100), (40, -9, 130)), (2.5, 6, 6), k=5)
        arm.tube(((26, 11, 74), (31, 13, 100), (40, 9, 130)), (2.5, 6, 6), k=5)
        ringed, tint = np.zeros(len(spots)), clawed(spots)
        for path, reach in ((OUTER, 20), (INNER, 16)):
            place, gap = along(spots, spline(np.array([(out, 0, up) for out, up in path], float), steps=6))
            total = np.linalg.norm(np.diff(path, axis=0), axis=1).sum()
            near = (gap < reach) * smoothstep(.22, .34, place / total) * smoothstep(.92, .7, place / total)
            ringed = np.where(near > np.abs(ringed), near * (np.abs(np.sin(.42 * place + .5 * np.sin(place / 11))) ** .6 - .62), ringed)
        grain = np.sin(1.1 * spots[:, 1] + .9 * np.sin(spots[:, 2] / 9)) * (spots[:, 2] < 135)
        brush.swell(tint * (1.1 * ringed + .28 * grain), tint)


def clawed(spots):
    """0..1 where points in an arm's frame belong to its claws and not to the post."""
    out, across, up = spots.T
    return smoothstep(28.2, 29.6, out) * smoothstep(50, 58, up) * (np.abs(across) < 24)


def spiked_post(brush):
    """The slender dark post: a sunken panel with a hanging tab on each side, a heavy block on top and a long iron-hard thorn."""
    x, y, z = brush.points.T
    brush.cut(z - 132, k=1)
    square = np.maximum(np.abs(x), np.abs(y))
    across = np.where(np.abs(x) > np.abs(y), y, x)
    depth = np.maximum(inside(np.column_stack([across, z]), (LOWER,)), inside(np.column_stack([across, z]), (UPPER,)))
    front = (z < 72) * (z > -60) * (square > 13)
    lift = front * (-4.6 * smoothstep(-.6, 1.2, depth) + 1.3 * np.exp(-((depth + 1.8) / 1.0) ** 2))
    for height, wide, deep in ((31, 1.3, -1.8), (36, 1.0, -1.1), (-54, 1.3, -1.8), (-49, 1.0, -1.1), (-59, 1.0, -1.0)):
        lift += deep * np.exp(-((z - height) / wide) ** 2) * (square > 13)
    block = (z > 82) * (z < 124)
    lift += block * (square > 25) * (1.1 * smoothstep(3, 5, np.minimum(z - 80, 112 - z)) * smoothstep(3, 5, 32 - np.minimum(np.abs(x), np.abs(y))) - .5)
    brush.swell(lift, .85 * front * np.exp(-((depth + 1.4) / 1.1) ** 2))
    brush.tube(((0, 0, 122), (0, 0, 138), (.5, .3, 190), (-.3, .4, 255), (0, 0, 312)), (13, 7.6, 5.0, 2.7, .35), k=4)
    turn = np.arctan2(y, x)
    brush.swell(.55 * smoothstep(136, 150, z) * smoothstep(300, 240, z) * np.sin(3 * turn + z / 26))
    chipped(brush, (0, 0), 19.6, -315, 60, 16, 3, 2)
    chipped(brush, (0, 0), 31, 82, 112, 3, 4, 8)
    fissures(brush, (((-20, 5, -70), (0, -.2, -1)), ((6, -20, -90), (-.2, 0, -1)), ((20, -6, -120), (0, .25, -1)), ((-4, 20, -80), (.2, 0, -1)),
                     ((20, 8, -210), (0, -.2, -1)), ((-6, -20, -220), (.2, 0, -1))), 80, .9, 3)
    shaft = (square > 14) * (z < -62)
    brush.swell(.30 * shaft * np.sin(1.5 * across + 1.3 * np.sin(z / 31) + np.sin(z / 12)))
    stone(brush, 13, 5)


def green_tones(points, skulls):
    """(damp, pale, shade): damp low down, black eyes in the skulls."""
    x, y, z = points.T
    damp = .5 * smoothstep(-70, -140, z) * (.6 + .4 * np.sin(x / 17 + y / 13))
    dark = np.zeros(len(points))
    if skulls:
        across, square = np.where(np.abs(x) > np.abs(y - 2.5), y - 2.5, x), np.maximum(np.abs(x), np.abs(y - 2.5))
        side, up, out = np.abs(across) / GROWN, (z - 49) / GROWN, (square - 57.5) / GROWN
        dark = .95 * ((side - 12.2) ** 2 / 60 + (up + 4.5) ** 2 / 42 < 1) * (out < 10.5) * (out > -8)
        dark = np.maximum(dark, .85 * (np.hypot((side - 2.7) / 3, (up + 12.5) / 5.5) < 1) * (out < 13))
    return np.stack([damp, 0 * damp, dark], 1)


def claw_tones(points):
    """(red stain, orange, shade): the post stained red in clouds, the claws orange."""
    x, y, z = points.T
    red = np.clip(.55 * np.sin(z / 23 + 1.4 * np.sin(x / 13 + y / 11)) + .15 * np.sin(z / 7 + x / 5), 0, 1)
    claw = np.max([clawed((points - middle) @ rows.T) for rows, middle in arms()], axis=0)
    return np.stack([red * (1 - claw), claw, 0 * claw], 1)


def dark_tones(points):
    """(rust, pale, shade): rust climbing in tongues from the foot of the post."""
    x, y, z = points.T
    tongue = 26 * np.sin(x / 4.1 + y / 3.3) + 13 * np.sin(x / 1.9 - y / 2.3)
    rust = smoothstep(-232, -285, z + tongue)
    return np.stack([.95 * rust, 0 * rust, 0 * rust], 1)


STONE = {"cube": None, "glossiness": 18.0, "specular": .3, "texture": 2048}
STATUES = {
    "ncpiller": Statue((skull_pillar,), partial(green_tones, skulls=True), size=2.6, triangles=12000, rounding=2.0, paint="greenstone", reach=100.0, **STONE),
    "ncpillr1": Statue((pedestal,), partial(green_tones, skulls=False), size=2.6, triangles=5000, rounding=2.0, paint="greenstone", reach=100.0, **STONE),
    "ncpill01": Statue((clawed_post,), claw_tones, size=2.8, triangles=8000, rounding=1.6, paint="clawstone", **STONE | {"specular": .12}),
    "ncpill02": Statue((spiked_post,), dark_tones, size=4.0, triangles=5000, rounding=1.0, paint="darkstone", **STONE)}

if __name__ == "__main__":
    run("dark_pillars", STATUES, __doc__)
