"""Build the giant horned skeleton: its skull, the vertebrae with their ribs and tall spines, and the bones of its neck and tail."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from cage_sculpt import along, frame, smoothstep, spline
from statue import Statue, run

HORN = ((36, 37, -8), (56, 33, 20), (72, 30, 42), (79, 25, 64), (76, 22, 84), (61, 18, 107), (40, 15, 128))
HORN_WIDE = (13.5, 11.5, 9.6, 8.4, 7.0, 4.4, .7)
TUSK = ((42, 32, -52), (66, 24, -73), (86, 9, -87), (94, -12, -94), (90, -34, -99), (82, -66, -104), (72, -97, -107))
TUSK_WIDE = (10.0, 9.4, 8.6, 7.6, 6.4, 3.8, .6)
SOCKET, SOCKET_WAY = (31, 14, -32), (.62, -.78, .06)
NOSE = ((0, -13, -45), (0, -33, -68), (0, -55, -92), (0, -68, -114))
#: Each joint face of the vertebrae: (its middle, the way it faces, half its width, half its height).
JOINTS = {
    "skelvrt1": (((0, -11, 13.5), (0, -.78, .63), 9.5, 7.5), ((0, 27.6, -9.5), (0, .94, .34), 10, 5.4)),
    "skelvrt2": (((0, -24, 9), (0, -.96, .29), 10, 8), ((0, 38.5, 0), (0, .8, .59), 10.5, 6.5)),
    "skelvrt3": (((0, -26.9, .5), (0, -.99, -.1), 10.5, 6.4), ((0, 28.1, 1.8), (0, .88, .48), 10.5, 8.6)),
    "skelvrt5": (((0, -34.8, -.4), (0, -.83, -.56), 10.5, 7.6), ((0, 36.6, .8), (0, .89, .45), 10.5, 8.6)),
    "skelvrt6": (((0, -35, 13.5), (0, -.96, .29), 14, 11.5), ((0, 56, -.6), (0, .78, .63), 15, 9.5)),
    "skelvrt7": (((0, -48.1, -.8), (0, -.81, -.58), 14.5, 10), ((0, 50.4, 1.4), (0, .88, .47), 14.5, 11.6)),
    "skelvrt8": (((0, -37, 12.5), (0, -.76, -.65), 9.5, 11), ((0, 50.4, -4), (0, .89, .46), 14.5, 12)),
    "skelvrt9": (((0, -41.8, 5), (0, -.78, -.62), 14.5, 12.5), ((0, 44.2, 1), (0, .87, .49), 14.5, 15)),
    "skelvrx1": (((0, -15, -8), (0, -1, 0), 15, 10.5), ((0, 15, -8), (0, 1, 0), 15, 10.5)),
    "skelvrx2": (((0, -18, -31), (0, -1, 0), 18, 13), ((0, 20, -31), (0, 1, 0), 18, 13)),
    "skelvrx3": (((2.5, -13, 9), (0, -.98, .2), 21, 18), ((2.5, 29.3, 9), (0, 1, 0), 21, 18)),
    "skelvrx4": (((3, -23.5, 21), (0, -.98, .2), 24, 21), ((3, 24.3, 21), (0, 1, 0), 24, 21)),
    "skelvrx5": (((2.5, -19, 40), (0, -.98, .2), 18.5, 16), ((2.5, 19.3, 40), (0, 1, 0), 18.5, 16)),
    "skelvrx6": (((2, -15, 35.5), (0, -.98, .2), 15, 13), ((2, 15.3, 35.5), (0, 1, 0), 15, 13)),
    "skelvrx7": (((1, -10.3, 24.2), (0, -.98, .2), 10.5, 9.3), ((1, 10.3, 24.2), (0, 1, 0), 10.5, 9.3))}
#: The top edge of the plain vertebrae as (y, z), their half width at the foot and at the top.
RIDGES = {
    "skelvrt1": (((-4, 22), (6, 8), (25, -1)), 16, 10), "skelvrt2": (((-21, 19), (10, 9), (32, 9)), 16, 10),
    "skelvrt3": (((-28, 11), (3, 2), (21, 15)), 16, 10), "skelvrt5": (((-42, 10), (5, 21), (30, 14)), 16, 10),
    "skelvrt6": (((-31, 28), (15, 13), (46, 12)), 23, 15), "skelvrt7": (((-58, 13), (7, 29), (41, 19)), 22, 14),
    "skelvrt8": (((-48, 25), (-3, 19), (41, 12)), 22, 14), "skelvrt9": (((-55, 21), (-5, 14), (31, 22)), 22, 14)}
#: Where the corner knobs of the notched vertebra sit, as (y, z); the others have theirs beside the joints.
KNOBS = {"skelvrt8": ((-31, -15), (42, -11))}
#: The end of a wing of the vertebrae without ribs, as (x, z), and how round it is.
WINGS = {"skelvrx1": ((42, -5), 5.5), "skelvrx2": ((52, -27), 6.5)}
#: The ribs from the spine to their tips, right and left, the tall spine, and the size of each ribbed vertebra.
RIBS = {
    "skelvrx3": (((58, 7, -15), (119, 7, -56), (137, 7, -130), (60, 6, -210)), ((-53, 7, -16), (-118, 7, -52), (-133, 7, -134), (-57, 6, -210)),
                 ((3, 15, 30), (3, 12, 80), (3, 5, 132), (3, -14, 176), (3, -30, 209)), .92),
    "skelvrx4": (((68, -1, -5), (138, -1, -53), (158, -1, -137), (69, -2, -229)), ((-62, 0, -7), (-135, -1, -48), (-153, -1, -142), (-66, -2, -229)),
                 ((3, 6, 46), (3, 10, 97), (3, 11, 146), (3, 2, 192), (3, -12, 228)), 1.0),
    "skelvrx5": (((52, -1, 18), (106, -1, -18), (121, -1, -82), (53, -2, -153)), ((-48, 0, 17), (-104, -1, -14), (-118, -1, -86), (-50, -2, -153)),
                 ((2.5, 6, 58), (2.5, 9, 75), (2.5, 10, 92), (2.5, 2, 125), (2.5, -8, 152.5)), .78),
    "skelvrx6": (((42, 0, 18), (86, -1, -11), (98, -1, -64), (43, -2, -121)), ((-39, 0, 17), (-84, -1, -8), (-96, 0, -66), (-41, -2, -121)),
                 ((2, 5, 51), (2, 7, 64), (2, 8, 77), (2, 8.5, 99), (2, 9, 120.5)), .62),
    "skelvrx7": (((28, 0, 13), (59, 0, -8), (68, 0, -44), (30, -.5, -83)), ((-26, 0, 12), (-58, 0, -6), (-66, 0, -46), (-28, -1, -83)),
                 ((1.5, 4, 34), (1.5, 5, 44), (1.5, 5.5, 53), (1.5, 6, 68), (1.5, 6, 82.5)), .43)}


def cupped(brush, joints):
    """The hollow face of every joint: a dished floor inside a worn, raised rim."""
    for middle, way, wide, tall in joints:
        side = np.array((1.0, 0, 0))
        way = np.array(way) / np.linalg.norm(way)
        piece = brush.local(middle, np.array([side, np.cross(way, side), way]))
        turn, deep = np.linspace(0, 2 * np.pi, 17), min(.42 * wide, .55 * tall)
        ring = np.column_stack([1.02 * wide * np.cos(turn), 1.02 * tall * np.sin(turn), np.full(17, -.06 * wide)])
        piece.tube(ring, np.full(17, .17 * wide), k=.12 * wide)
        piece.ball((0, 0, .10 * wide), (.90 * wide, .90 * tall, deep + .10 * wide), k=.10 * wide, carve=True)
        for turn in np.radians((25, 100, 170, 235, 310)):
            piece.ball((.5 * wide * np.cos(turn), .5 * tall * np.sin(turn), -.88 * deep), .11 * wide, k=.04 * wide, carve=True)


def weathered(brush, size, seed):
    """Old bone: soft lumps, a fine grain and pits."""
    brush.rough(.030 * size, 1.4 * size, seed)
    brush.rough(.007 * size, .40 * size, seed + 1)
    brush.rough(.0025 * size, .12 * size, seed + 2)


def vertebra(brush, name):
    """A bone of the neck or tail: waisted between its two joints, a low crest along the top and knobs at its corners."""
    ridge, foot, top = RIDGES[name]
    first, last = JOINTS[name]
    y0, y1 = first[0][1], last[0][1]
    middle, long = (y0 + y1) / 2, abs(y1 - y0)
    low = min(first[0][2], last[0][2])
    for side in (-1, 1):
        brush.ball((side * 1.22 * foot, middle, low + .2 * foot), (.62 * foot, .30 * long, .55 * foot), k=.35 * foot, carve=True)
        for y, z in KNOBS.get(name, ((y0 + .10 * long, first[0][2] - .25 * foot), (y1 - .10 * long, last[0][2] - .25 * foot))):
            brush.ball((side * .86 * foot, y, z), (.30 * foot, .13 * long, .28 * foot), k=.22 * foot)
        brush.tube([(side * .55 * top, y, z - .24 * top) for y, z in ridge], np.full(3, .24 * top), k=.3 * top)
    crest = [(0, y, z + lift * top) for (y, z), lift in zip(ridge, (-.10, .06, -.10))]
    brush.tube(crest, (.26 * top, .34 * top, .26 * top), k=.35 * top)
    cupped(brush, JOINTS[name])
    weathered(brush, foot, 3)


def winged(brush, name):
    """A vertebra without ribs: its short wings end in blunt knobs, and the arch over its middle is pinched."""
    middle, _, wide, tall = JOINTS[name][0]
    (x, z), radius = WINGS[name]
    for side in (-1, 1):
        brush.ball((side * x, 0, z), (radius, .8 * wide, radius), k=radius)
        brush.ball((side * 1.32 * wide, 0, middle[2] + 1.35 * tall), (.34 * wide, 2 * wide, .55 * tall), k=.4 * wide, carve=True)
        brush.ball((side * .8 * wide, 0, middle[2] - 1.6 * tall), (.35 * wide, .5 * wide, .55 * tall), k=.4 * wide, carve=True)
    cupped(brush, JOINTS[name])
    weathered(brush, wide, 5)


def limb(brush, path, wide, k, steps=8):
    """A round bone along the smooth `path`; returns (place along it 0..1, distance from it) of every point."""
    line = spline(np.column_stack([path, wide]), steps=steps)
    brush.tube(line[:, :3], line[:, 3], k=k)
    place, gap = along(brush.points.astype(float), line[:, :3])
    return place / np.linalg.norm(np.diff(line[:, :3], axis=0), axis=1).sum(), gap


def ribbed(brush, name):
    """A vertebra with a tall spine and a pair of ribs: the source's block for its body, round tapering bones for the rest."""
    right, left, spine, size = RIBS[name]
    (cx, _, cz), _, half, _ = JOINTS[name][0]
    x, y, z = brush.points.T
    brush.cut(np.maximum(np.abs(x - cx) - 3.05 * half, np.maximum(z - cz - 1.55 * half, cz - 1.5 * half - z)), k=.1 * half)
    grain = np.zeros(len(x))
    for path in (right, left):
        ax, ay, az = path[0]
        start = (cx + .62 * (ax - cx), ay, az + .18 * abs(ax - cx))
        place, gap = limb(brush, (start, *path), np.array((15, 13.5, 12, 11, 1.4)) * size, 5 * size)
        turn = np.arctan2(y - ay, np.hypot(x - cx, z - cz) / 6)
        grain += (gap < 20 * size) * smoothstep(.12, .3, place) * np.sin(26 * turn + 5 * place + 2 * np.sin(17 * place))
        brush.ball((ax, ay, az), (17 * size, 16 * size, 14 * size), k=6 * size)
    limb(brush, spine, np.array((21, 14, 10.5, 7.5, 4.2)) * size, 9 * size)
    for side in (-1, 1):
        foot = (cx + side * 9 * size, spine[0][1], spine[0][2] - 14 * size)
        brush.tube([foot, (cx + side * 5 * size, spine[1][1], spine[1][2])], (8 * size, 2 * size), k=6 * size)
    brush.swell(.32 * size * grain, .75 * np.max([raw_root(brush.points, path, 20, .05, .36) for path in (right, left)], axis=0))
    cupped(brush, JOINTS[name])
    weathered(brush, 22 * size, 7)


def rings(place, gap, wide, start, pitch):
    """Growth rings round the lower half of a horn, closer and stronger near its root."""
    turn = (np.maximum(place, 0) ** .8 - start) * pitch + .25 * np.sin(23 * place)
    return (gap < 1.7 * wide) * smoothstep(start, start + .04, place) * smoothstep(.72, .3, place) * (np.abs(np.sin(np.pi * turn)) ** .6 - .6)


def skull(brush):
    """The horned skull: deep sockets under a heavy brow, an open nose with its partition, cheekbones, ringed horns and tusks."""
    half = brush.fold(0.0)
    for path, clear in ((HORN, 26), (TUSK, 22)):
        place, gap = along(half.points.astype(float), spline(path, steps=6))
        brush.cut(np.minimum(place - 25, clear - gap), k=2.0)
    half.tube(((10, 4, -15), (22, 14, -12), (38, 25, -14), (49, 33, -27)), (3.4, 5.4, 6.2, 4.0), k=5)
    half.tube(((50, 32, -38), (47, 20, -56), (37, 0, -68), (27, -20, -84)), (5.4, 6.2, 5.0, 2.4), k=5)
    half.tube(((9, -6, -34), (11, -28, -62), (12, -50, -88), (10, -62, -110)), (3.0, 3.6, 3.6, 3.0), k=3)
    half.ball((27, 48, 5), (15, 24, 15), k=16)
    half.ball((44, 66, -34), (8, 16, 10), k=8, carve=True)
    socket = half.local(SOCKET, frame(SOCKET_WAY))
    socket.ball((0, 0, 0), (13.5, 12.5, 22), k=3, carve=True)
    socket.ball((0, 0, -16), (9.5, 9, 14), k=4, carve=True)
    brush.tube(NOSE, (8.4, 6.6, 5.4, 4.6), k=2.2, carve=True)
    brush.tube(((0, -8, -46), (0, -26, -70), (0, -46, -94), (0, -55, -110)), (1.2, 1.5, 1.4, 1.2), k=1.2)
    seam = ((38, 28.5), (52, 26.5), (67, 23), (79, 16.5), (89, 8.5), (95, -6), (98, -22))
    brush.tube([(1.6 * np.sin(1.9 * i), y, z) for i, (y, z) in enumerate(seam)], np.full(7, .8), k=1.0, carve=True)
    half.tube([(4 + 9 * i, 84 - 5 * i + 2 * np.sin(2.3 * i), 11 - 3 * i) for i in range(6)], np.full(6, .7), k=.9, carve=True)
    ringed = np.zeros(len(brush.points))
    for path, wide, pitch in ((HORN, HORN_WIDE, 24), (TUSK, TUSK_WIDE, 20)):
        place, gap = limb(half, path, wide, 5)
        ringed += rings(place, gap, wide[0], .12, pitch)
        half.tube(path[:2], (wide[0] * 1.22, wide[1] * .9), k=4)
    red = np.maximum(raw_root(half.points, HORN, 21, .14, .55), raw_root(half.points, TUSK, 16, .14, .55))
    brush.swell(ringed, .75 * red)
    brush.rough(.55, 34, 2)
    brush.rough(.22, 9, 3)
    brush.rough(.10, 3, 4)


def hollow(points, joints):
    """0..1 where the points lie on the floor of one of the `joints`' cups."""
    stained = np.zeros(len(points))
    for middle, way, wide, tall in joints:
        gap, way = points - middle, np.array(way) / np.linalg.norm(way)
        deep = gap @ way
        out = np.hypot(gap[:, 0] / wide, np.linalg.norm(gap[:, 1:] - deep[:, None] * way[1:], axis=1) / tall)
        stained = np.maximum(stained, smoothstep(1.02, .72, out) * (np.abs(deep) < .6 * wide))
    return stained


def raw_root(points, path, reach, start, end):
    """0..1 over the root of a bone along `path`: full from share `start` of its length on, gone by share `end`."""
    line = spline(path, steps=6)
    place, gap = along(points.astype(float), line)
    share = place / np.linalg.norm(np.diff(line, axis=0), axis=1).sum()
    return (gap < reach) * smoothstep(start - .06, start, share) * smoothstep(end, .5 * end, share)


def bone_tones(points, name):
    """(marrow, gold, shade): brown floors in the joints."""
    marrow = hollow(points, JOINTS[name])
    return np.stack([marrow, 0 * marrow, 0 * marrow], 1)


def skull_tones(points):
    """(marrow, gold, shade): black sockets and nose."""
    half = np.abs(points * (1, 0, 0)) + points * (0, 1, 1)
    gap = (half - SOCKET) @ frame(SOCKET_WAY).T
    eye = smoothstep(1, -7, gap[:, 2]) * (np.hypot(gap[:, 0], gap[:, 1]) < 14)
    _, away = along(points.astype(float), np.array(NOSE, float))
    return np.stack([.6 * eye, 0 * eye, np.maximum(.95 * eye, .9 * smoothstep(7.5, 5, away) * (points[:, 2] < -38))], 1)


BONE = {"paint": "bone", "cube": None, "glossiness": 30.0, "specular": .45}


def bones(names, stroke, **how):
    """{name: Statue} of vertebrae worked by one `stroke`."""
    return {name: Statue((partial(stroke, name=name),), partial(bone_tones, name=name), **how, **BONE) for name in names}


STATUES = {"skelhead": Statue((skull,), skull_tones, rounding=2.5, size=3.0, triangles=9000, texture=2048, **BONE)}
STATUES |= bones(("skelvrt1", "skelvrt2", "skelvrt3", "skelvrt5"), vertebra, rounding=2.0, size=6.0, triangles=1100, texture=512)
STATUES |= bones(("skelvrt6", "skelvrt7", "skelvrt8", "skelvrt9"), vertebra, rounding=3.0, size=4.5, triangles=1300, texture=512)
STATUES |= bones(("skelvrx1", "skelvrx2"), winged, rounding=2.0, size=5.0, triangles=1600, texture=512)
STATUES |= bones(("skelvrx3", "skelvrx4"), ribbed, rounding=3.0, size=2.4, triangles=4200, texture=1024)
STATUES |= bones(("skelvrx5",), ribbed, rounding=2.5, size=3.0, triangles=4000, texture=1024)
STATUES |= bones(("skelvrx6",), ribbed, rounding=2.0, size=3.6, triangles=3600, texture=1024)
STATUES |= bones(("skelvrx7",), ribbed, rounding=1.5, size=5.0, triangles=3200, texture=1024)

if __name__ == "__main__":
    run("skeleton", STATUES, __doc__)
