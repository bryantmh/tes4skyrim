"""Build the creature parts N'Gasta asks for: the Spriggan's ear, salamander, Daedra heart, Unicorn's horn and pig's sac."""
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from cage_sculpt import along, polyline_distance, smoothstep, spline
from statue import Statue, inside, run

CUBES = "textures/cubemaps/".replace("/", chr(92))
#: The ear lies along the source's long diagonal: that way and the way across it, in the ground's plane.
EAR_WAYS = np.array(((.762, .648), (-.648, .762)))
#: The ear's outline from its tip round the back edge to the torn root and along the lobe, as (along, across).
EAR = ((11.3, .1), (8.6, 1.5), (5.2, 2.6), (1.4, 3.2), (-2.4, 3.0), (-5.6, 2.1), (-8.2, .9), (-10.6, .2), (-9.7, -.5), (-10.9, -1.0), (-9.3, -1.5), (-9.6, -2.2),
       (-7.2, -2.8), (-4.8, -4.3), (-2.4, -6.0), (.2, -6.5), (2.8, -5.6), (5.0, -4.0), (7.4, -2.5), (9.6, -1.1))
#: The salamander from its snout to the end of its curled tail, with its half widths.
BODY = ((6.75, 1.38, -.34), (5.7, 1.05, -.16), (4.7, .42, -.12), (3.5, -.42, -.12), (2.0, -1.35, -.02), (.2, -2.2, .02), (-1.6, -2.65, -.02), (-3.3, -2.6, -.12), (-4.7, -1.7, -.25), (-5.3, -.2, -.35), (-5.25, 1.35, -.45), (-4.55, 2.55, -.52), (-3.5, 3.25, -.6), (-2.5, 3.65, -.7))
GIRTH = (.42, .86, .88, .72, 1.02, 1.12, 1.02, .82, .64, .54, .44, .33, .2, .06)
#: Its legs, as (hip, knee, foot) places.
LEGS = (((3.0, -.1, -.3), (2.75, 1.25, -.2), (3.55, 1.95, -.66)), ((3.6, -1.1, -.3), (4.4, -1.75, -.2), (4.0, -2.65, -.66)),
        ((-2.2, -1.9, -.3), (-2.35, -.6, -.2), (-1.35, -.15, -.66)), ((-2.7, -3.2, -.3), (-2.0, -4.1, -.2), (-3.1, -4.55, -.66)))
#: The heart's two great vessels, as (places, half width); both are cut off short.
VESSELS = ((((-1.6, 3.6, .4), (-3.0, 6.0, .3), (-4.0, 8.6, -.7)), 1.95), (((3.0, 3.4, .2), (5.0, 5.3, -.2), (6.6, 7.2, -1.0)), 1.6))
#: Veins over the heart's face, from its crown to its point.
VEINS = (((1.0, 4.0), (.3, 1.6), (.9, -1.2), (.2, -4.0), (.8, -7.4)), ((.3, 1.6), (-1.8, .2), (-2.6, -2.4), (-1.9, -4.6)), ((.9, -1.2), (2.5, -2.4), (2.9, -4.4)), ((-1.8, .2), (-4.0, -.5), (-4.6, -2.0)),
         ((.6, 2.4), (2.8, 1.4), (4.4, .9), (5.3, -.6)), ((-2.4, -1.6), (-3.4, -3.4)), ((.5, -2.8), (-.6, -4.2), (-.9, -6.0)), ((2.8, 1.4), (3.6, -.8), (4.1, -2.4)))
#: The horn's middle line from its broken base to its point, with its half widths.
HORN, HORN_GIRTH = ((15.3, .1, .0), (10.0, .0, .0), (4.7, .1, .0), (-.6, .4, .0), (-5.6, .95, .0), (-10.8, 1.75, .0), (-15.4, 2.75, .0)), (4.45, 3.95, 3.3, 2.55, 1.75, .95, .1)
#: The sac from one gathered end to the other, with its half widths.
SAC, SAC_GIRTH = ((.9, -10.3, -1.0), (-.6, -7.6, -.5), (-2.9, -4.5, -.1), (-4.0, -.6, .1), (-3.2, 3.2, .1), (-.2, 6.2, -.1), (3.6, 6.9, -.5), (6.6, 5.7, -.9), (8.8, 5.0, -1.2)), (1.75, 2.6, 3.6, 4.5, 4.9, 4.4, 3.5, 2.6, 1.7)
#: Veins branching over the sac's upper side.
SAC_VEINS = (((-1.5, -7.0), (-3.2, -4.0), (-5.2, -1.4), (-5.4, 1.6), (-4.0, 4.4), (-1.0, 6.4)), ((-3.2, -4.0), (-2.2, -1.6), (-2.4, .6), (-1.2, 2.2)), ((-5.4, 1.6), (-3.6, 2.4), (-2.2, 4.2)),
             ((-1.0, 6.4), (1.0, 5.2), (3.4, 5.6), (6.0, 5.0)), ((-4.0, 4.4), (-3.6, 6.2), (-2.0, 8.0)), ((-5.2, -1.4), (-7.0, -.4), (-7.6, 1.4)), ((1.0, 5.2), (.2, 3.6)), ((-2.2, -1.6), (-.8, -.6)))


def bare(brush):
    """Take all of the source's clay away: the shape is drawn anew over its footprint."""
    brush.clay.dist[:] = 60.0


def paths(line, steps=8):
    """The smooth curve through `line` as an array of places."""
    return spline(np.array(line, float), steps=steps)


def drawn_gap(points, lines):
    """How far each point lies from the nearest of the curves `lines`, seen from above."""
    flat = np.column_stack([points[:, :2], np.zeros(len(points))]).astype(float)
    curves = [np.column_stack([paths(line), np.zeros(len(paths(line)))]) for line in lines]
    return np.min([polyline_distance(flat, curve, np.zeros(len(curve))) for curve in curves], 0)


def flat_veins(brush, lines, wide, high):
    """Raise branching cords, drawn in the ground's plane, on the upper side of whatever lies under them."""
    for order, line in enumerate(lines):
        size = wide * max(1.15 - .09 * order, .55)
        brush.swell(high * np.exp(-(drawn_gap(brush.points, (line,)) / size) ** 2) * (brush.points[:, 2] > -1.7))


def resting(brush, low, soft=.5):
    """Flatten what would sink below the ground at `low`."""
    brush.cut(low - brush.points[:, 2], k=soft)


def ear_places(points):
    """(along, across, height) of `points` in the ear's own directions."""
    return *(points[:, :2] @ EAR_WAYS.T).T, points[:, 2]


def ear(brush):
    """A long pointed ear of living wood: a rolled rim, a deep hollow with a ridge in it, bark fibers, and a splintered root."""
    bare(brush)
    a, b, z = ear_places(brush.points)
    depth = inside(np.column_stack([a, b]), (EAR,))
    rim = np.exp(-((depth - .55) / .5) ** 2)
    hollow = smoothstep(.7, 2.4, depth) * smoothstep(-7.5, -3.0, a) * smoothstep(10.5, 6.0, a)
    ridge = np.exp(-((b + 1.3 + .10 * a) / .55) ** 2) * smoothstep(-6, -3.5, a) * smoothstep(6.5, 3.0, a)
    warp = a + .5 * np.sin(b * 1.7) + .35 * np.sin(a * .9)
    fiber = np.sin((b + .22 * np.sin(warp * .7) + .05 * a) * 9.0) * .6 + np.sin((b + .3 * np.sin(warp * .45 + 1)) * 17.0) * .4
    top = .55 + .85 * rim - 1.15 * hollow + .75 * ridge * hollow + .010 * a * a + .19 * fiber * (1 - .4 * hollow)
    low = -1.95 + .008 * a * a + .9 * smoothstep(1.4, 0, depth) + .10 * fiber
    shape = np.maximum(np.maximum(z - top, low - z) * .8, -depth)
    brush.clay.blend(np.arange(len(z)), (shape * brush.size).astype(np.float32), .35 * brush.size)
    for start, end, size in (((-9.4, .3), (-11.6, .5), .34), ((-9.0, -.6), (-11.9, -.8), .30), ((-8.8, -1.6), (-10.9, -2.3), .36), ((-8.6, .7), (-10.2, 1.3), .26)):
        spots = np.array((start, end)) @ EAR_WAYS
        brush.tube(((*spots[0], -.7), (*spots[1], -1.1)), (size * 1.5, .06), k=.3, smooth=False, material=.7)


def ear_tones(points):
    """(hollow, moss, shade) of the ear: greener outside the rim, dark down in the hollow."""
    a, b, z = ear_places(points)
    depth = inside(np.column_stack([a, b]), (EAR,))
    deep = smoothstep(1.2, 2.6, depth) * smoothstep(-7.0, -3.5, a) * smoothstep(9.5, 5.5, a) * (z > -1.2)
    return np.stack([.75 * deep, .5 * smoothstep(1.1, .4, depth), .55 * deep], 1)


def salamander(brush):
    """A dead salamander, curled as the source is: a blunt wide head, four splayed legs, ribbed sides and a tapering tail."""
    bare(brush)
    line = paths(np.column_stack([BODY, GIRTH]))
    brush.tube(line[:, :3], line[:, 3], k=.2, smooth=False)
    for side in (-1, 1):
        across = np.array((.45, -.85, 0)) * side
        brush.ball(np.array((5.25, .78, -.1)) + across * .55, (.62, .50, .52), k=.35)
        eye = np.array((5.55, .98, .42)) + across * .58
        brush.ball(eye, (.24, .24, .24), k=.10)
        brush.ball(eye + across * .05 + (0, 0, .03), (.17, .17, .18), k=.02, material=1.0)
        brush.ball(np.array((6.72, 1.42, .02)) + across * .20, (.06, .06, .06), k=.03, carve=True)
    mouth = np.array(((5.0, 1.75, -.32), (6.0, 1.95, -.28), (6.9, 1.62, -.26), (7.1, 1.35, -.26), (6.75, .75, -.26), (6.0, .3, -.28), (5.25, -.2, -.32)))
    brush.tube(mouth, .07, k=.05, carve=True)
    for hip, knee, foot in np.array(LEGS):
        brush.tube((hip, knee, foot), (.42, .29, .20), k=.25, smooth=False)
        way = foot - knee
        turn = np.arctan2(way[1], way[0])
        for spread in (-.9, -.3, .3, .9):
            tip = foot + (.78 * np.cos(turn + spread), .78 * np.sin(turn + spread), -.05)
            brush.tube((foot, (foot + tip) / 2 + (0, 0, .10), tip), (.13, .10, .075), k=.08)
            brush.ball(tip, (.10, .10, .07), k=.04)
    place, gap = along(brush.points.astype(float), line[:, :3])
    trunk = smoothstep(4.2, 5.2, place) * smoothstep(14.5, 12.0, place)
    brush.swell(.045 * trunk * np.sin(place * 6.6) * smoothstep(1.4, .9, gap))
    brush.swell(-.10 * trunk * np.exp(-(off_spine(brush.points, line) / .13) ** 2) * (brush.points[:, 2] > .3))
    brush.rough(.03, .35, 4)
    resting(brush, -.8, .15)


def off_spine(points, line):
    """How far each point lies from the salamander's middle line, seen from above."""
    return along(points.astype(float) * (1, 1, 0), line[:, :3] * (1, 1, 0))[1]


def salamander_tones(points):
    """(dark band, 0, 0): the source's even bands of slate and pale blue across body, legs and tail."""
    place = along(points.astype(float), paths(BODY))[0]
    wander = .16 * np.sin(points[:, 0] * 3.1 + points[:, 2] * 4) + .14 * np.sin(points[:, 1] * 4.3)
    band = smoothstep(-.25, .25, np.sin((place + wander) * 2 * np.pi / 2.1))
    return np.stack([band, 0 * band, 0 * band], 1)


def heart(brush):
    """A Daedra's heart: heavy chambers twisted to a point, ropy vessels cut off open, and veins over it all."""
    bare(brush)
    brush.ball((.2, .3, -.8), (6.0, 5.8, 3.5), k=.5)
    brush.tube(((-.1, .4, -.8), (.3, -3.0, -1.0), (.5, -6.2, -1.6), (.6, -8.3, -2.1)), (4.9, 4.4, 2.6, .9), k=1.6)
    brush.ball((-5.6, 2.7, -1.0), (2.9, 2.5, 1.9), k=1.2)
    brush.ball((5.2, -2.5, -1.2), (3.2, 3.1, 1.9), k=1.6)
    brush.ball((4.6, 3.0, -.9), (2.6, 2.5, 1.9), k=1.2)
    for places, size in VESSELS:
        line = paths(places)
        brush.tube(line, size, k=.8)
        way = (line[-1] - line[-4]) / np.linalg.norm(line[-1] - line[-4])
        beyond = (brush.points - line[-1]) @ way
        brush.cut(np.where(np.linalg.norm(brush.points - line[-1], axis=1) < 2.4 * size, beyond, -9.0), k=.25)
        brush.tube((line[-1] - way * 1.8, line[-1] + way * 1.5), (size * .5, size * .66), k=.15, smooth=False, carve=True)
    x, y, z = brush.points.T
    twist = x + .32 * y + .5 * np.sin(y * .5)
    ropes = np.abs(np.sin(twist * 1.75 + .25 * np.sin(y * 1.3))) ** .7
    brush.swell(.20 * (ropes - .6) * smoothstep(3.0, .5, y) * smoothstep(-8.6, -6.5, y))
    brush.swell(-.40 * np.exp(-((x - 1.3 - .16 * y) / .45) ** 2) * smoothstep(4.0, 2.0, y) * (z > -1))
    flat_veins(brush, VEINS, .17, .20)
    brush.swell(.06 * np.sin(x * 2.1 + np.sin(y * 1.7)) * np.sin(y * 1.9 + np.sin(x * 1.3)))
    brush.rough(.06, .6, 8)
    resting(brush, -2.8, .3)


def heart_tones(points):
    """(blue flesh, vein, shade): blue-black in the chambers, gray cords, and the vessels' open ends dark."""
    x, y, _ = points.T
    ends = np.min([np.linalg.norm(points - np.array(places[-1]), axis=1) / size for places, size in VESSELS], 0)
    chamber = smoothstep(-.4, .6, np.sin(x * .8 + 1.1) * np.sin(y * .7 + .4))
    return np.stack([chamber, .6 * smoothstep(.22, .06, drawn_gap(points, VEINS)), .7 * smoothstep(.75, .35, ends)], 1)


def horn(brush):
    """The Unicorn's horn: two flutes wound round it to the point, finely ringed, and its base broken off rough."""
    bare(brush)
    line = paths(np.column_stack([HORN, HORN_GIRTH]))
    brush.tube(line[:, :3], line[:, 3], k=.2, smooth=False)
    x, y, z = brush.points.T
    place = along(brush.points.astype(float), line[:, :3])[0]
    middle, size = (np.interp(x, line[::-1, 0], line[::-1, column]) for column in (1, 3))
    wind = np.arctan2(z, y - middle) * 2 + .62 * place + .012 * place ** 2
    flute = np.abs(np.sin(wind / 2)) ** .55
    brush.swell(.17 * size * (flute - .82))
    brush.swell(.010 * size * np.sin(place * 7 + 1.5 * np.sin(place * .8)) * flute)
    brush.rough(.03, .5, 3)
    broken = 15.1 + .35 * np.sin(y * 1.9 + z) + .28 * np.sin(z * 2.7 - y * .8) - .22 * smoothstep(2.6, .4, np.hypot(y, z)) + .05 * np.sin(y * 6.1) * np.sin(z * 5.3)
    brush.cut(x - broken, k=.12)


def horn_tones(points):
    """(pith, 0, shade): the brown, spongy inside at the break."""
    x, y, z = points.T
    pith = smoothstep(14.0, 14.5, x) * smoothstep(3.6, 3.0, np.hypot(y - .1, z))
    return np.stack([pith, 0 * x, .35 * pith], 1)


def sac(brush):
    """The pig's sac: a slack wet bag, full in the middle, puckered to a gathered neck at each end."""
    bare(brush)
    line, flat = paths(np.column_stack([SAC, SAC_GIRTH])), np.array((1, 1, 1.55))
    lower, path = brush.points * flat, line[:, :3] * flat
    place, gap = along(lower.astype(float), path)
    total = np.linalg.norm(np.diff(path, axis=0), axis=1).sum()
    steps, share = np.linspace(0, total, len(line)), np.clip(place / total, 0, 1)
    brush.clay.blend(np.arange(len(gap)), ((gap - np.interp(place, steps, line[:, 3])) * .72 * brush.size).astype(np.float32), .2 * brush.size)
    ends = np.clip(smoothstep(.20, .04, share) + smoothstep(.80, .96, share), 0, 1)
    away = lower - np.column_stack([np.interp(place, steps, column) for column in path.T])
    way = [np.interp(place, steps, np.gradient(path[:, axis])) for axis in (0, 1)]
    turn = np.arctan2(away[:, 2], (away[:, 0] * way[1] - away[:, 1] * way[0]) / np.maximum(np.hypot(*way), 1e-6))
    brush.swell(.24 * ends * (np.abs(np.sin(turn * 5 + .5 * np.sin(place))) - .6))
    brush.swell(.16 * (1 - ends) * np.sin(place * 1.5 + 1.3 * np.sin(turn * 2 + .4)) * np.sin(turn * 3 + .55 * place))
    flat_veins(brush, SAC_VEINS, .15, .15)
    brush.rough(.07, .9, 6)
    resting(brush, -2.0, .4)


def sac_tones(points):
    """(brown patch, vein, shade): dark blotches as the source paints them, and red veins."""
    x, y, _ = points.T
    patch = smoothstep(.25, .85, .6 * np.sin(x * .9 + 1.4 * np.sin(y * .5)) + .5 * np.sin(y * .8 + 1.1 * np.sin(x * .7) + 2))
    return np.stack([patch, .7 * smoothstep(.26, .08, drawn_gap(points, SAC_VEINS)), 0 * x], 1)


SMALL = {"texture": 1024, "reach": 60.0, "rounding": .1}
WET = {"cube": CUBES + "shinyglass_e.dds", "glossiness": 90.0}
STATUES = {"xear": Statue((ear,), ear_tones, size=14.0, triangles=3600, paint="barkear", cube=None, glossiness=25.0, specular=.35, detail=1.3, **SMALL),
           "xsally": Statue((salamander,), salamander_tones, size=22.0, triangles=5000, paint="salamander", specular=.9, detail=1.2, **SMALL, **WET),
           "xheart": Statue((heart,), heart_tones, size=14.0, triangles=5000, paint="blackheart", specular=1.5, detail=1.2, **SMALL, **WET),
           "xhorn": Statue((horn,), horn_tones, size=12.0, triangles=3600, paint="unicorn", cube=None, glossiness=45.0, specular=.7, detail=1.2, **SMALL),
           "xpigsac": Statue((sac,), sac_tones, size=12.0, triangles=4400, paint="sac", specular=1.0, detail=1.2, **SMALL, **WET)}

if __name__ == "__main__":
    run("remains", STATUES, __doc__)
