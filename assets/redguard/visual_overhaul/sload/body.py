"""N'Gasta below the head: his hands and tail, the gown, the skull he wears on his shoulder, and his medallion.

It is drawn where Skyrim's bodies hang, arms half lowered and the ground at 0.
See: docs/commentary/assets_redguard_visual_overhaul.md#ngasta
"""
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw

from cage_sculpt import along, polyline_distance, smoothstep, spline
from grain import cells, hide, mixed, soft, srgb
from remains.build import bare

#: How much larger his head is on Skyrim's bones than in his model, the model's place that lands on ORIGIN, and ORIGIN.
HEAD, FROM, ORIGIN = 1.22, np.array((0, 7.0, 17.0)), np.array((0, -3.7, 106.5))
#: One arm's joints on Skyrim's bones: shoulder, elbow, wrist, hand.
ARM = ((13.0, -3.7, 106.5), (22.4, -3.5, 85.7), (26.5, .8, 77.5), (28.9, 3.3, 72.7))
#: His fingers, thumb first, from the knuckle out, and how thick each is.
FINGERS = (((28.5, 7.3, 70.9), (27.4, 9.8, 69.2), (26.7, 11.3, 66.9), (26.2, 12.4, 65.0)), ((31.0, 9.4, 66.7), (30.6, 10.4, 64.5), (29.8, 11.1, 62.9), (29.0, 11.6, 61.4)),
           ((31.3, 7.4, 65.9), (30.7, 8.6, 63.0), (29.8, 9.3, 61.4), (28.8, 9.8, 59.9)), ((31.0, 5.6, 65.2), (30.4, 6.5, 62.8), (29.3, 7.3, 61.3), (28.3, 7.8, 60.0)),
           ((30.3, 3.9, 64.7), (30.0, 4.5, 63.1), (29.2, 5.2, 61.6), (28.4, 5.6, 60.5)))
THICK = (1.55, 1.35, 1.4, 1.35, 1.2)
#: The middle of the fat ringed tail from inside the gown to its curled tip, with its half widths.
TAIL = ((0, -22, 18, 19), (0, -40, 17, 18), (1, -55, 15.5, 16.5), (4, -69, 12.6, 13.4), (8.5, -80, 9.6, 10.2), (13, -87.5, 7.4, 7.4), (17, -91, 6.6, 5.0), (19.6, -91.4, 7.6, 3.0), (20.6, -90, 9.2, 1.5))
#: How long each ring of the tail is, from the root.
RINGS = (0, 13, 25, 36, 46, 55, 62.5, 69, 74.5, 79, 83, 86.5, 90, 93, 97, 102)
#: The gown by height: (z, middle y, half width, reach ahead of the middle, reach behind it).
GOWN = ((-4, 0, 42, 33, 40), (10, 0, 39.5, 31, 38.5), (30, -1, 34, 28, 36), (52, -2, 28, 25.5, 34), (72, -3, 24.5, 23.5, 31.5), (90, -4, 23.5, 22, 29.5), (104, -5, 23, 19, 26.5),
        (113, -7, 21.5, 16, 22), (121, -9, 17.5, 12, 17), (127, -11, 11.5, 7, 11), (131, -12, 3, 2, 3))
#: The gown's edge round the neck, from the throat over the side to the back of the cap.
COLLAR = ((0, 20.5, 85.5), (13, 17, 88), (22, 8, 96), (23.5, -2, 108), (18, -9, 120), (8, -13, 128.5), (0, -14, 131))
#: The middle of the hide on his shoulder, and its axes as rows: ahead, up along it, and out of it.
PAD = np.array((25.4, -6.8, 112.2))
PAD_WAYS = np.array(((-.115, .993, 0), (-.475, -.055, .878), (.872, .101, .478)))
PAD_SIZE = np.array((10.8, 13.0))
#: Where the middle of the skull lies on the hide, in the hide's axes.
ON_PAD = np.array((0, .4, .2))
#: The medallion on his chest, seen from the front as (across, height): its strokes on one side with their half widths.
CREST = ((((0, 54.8), (6.8, 56.6), (11.6, 62.0), (12.6, 68.4), (9.6, 74.6), (6.8, 74.0)), (1.5, 2.0, 2.2, 1.7, .9, .25)),
         (((.8, 57.0), (4.2, 60.4), (7.4, 65.4), (7.2, 70.2), (4.8, 71.8)), (.8, 1.7, 1.9, 1.1, .3)), (((.4, 60.6), (2.8, 64.4), (4.0, 68.6), (2.4, 72.0)), (.5, 1.2, 1.1, .2)))
#: How much thinner the medallion's leaves are than wide.
FLAT = 2.4
#: The beads that hold it, one side, as (across, height, radius).
BEADS = ((8.9, 74.6, .75), (10.0, 76.2, .85), (12.3, 79.4, 2.9), (15.0, 83.2, 1.2), (17.3, 86.6, 2.5), (19.4, 90.2, 1.3), (20.6, 93.4, 1.7), (21.4, 96.8, 1.3))
#: Colors of the skin: common, pale, flushed, in the folds, and the nails.
TAN, PALE, FLUSH, DEEP, NAIL = srgb(172, 140, 114), srgb(204, 180, 150), srgb(148, 76, 62), srgb(86, 44, 36), srgb(150, 126, 92)
#: Colors of the gown: its red, faded, in the shade, and the dirt at its hem.
CRIMSON, FADED, SHADE, MUD = srgb(92, 22, 21), srgb(116, 50, 41), srgb(50, 11, 14), srgb(58, 43, 32)
#: Colors of the trophy: bone, bleached and stained, and the hide.
BONE, CHALK, STAINED, DARKHIDE = srgb(168, 152, 122), srgb(204, 192, 164), srgb(92, 70, 46), srgb(36, 38, 44)
#: Screen colors of the fur's tips and roots.
FUR, FURROOT = (176, 124, 62), (74, 44, 22)
GOLD, TARNISH = srgb(196, 146, 62), srgb(78, 50, 20)


def head_places(points):
    """Points of the whole figure as places in his own model's head."""
    return (points - ORIGIN) / HEAD + FROM


def on_head(brush):
    """The brush in the places of his model's head."""
    return brush.local(ORIGIN - HEAD * FROM, np.eye(3) / HEAD)


def near_surface(brush, gap):
    """The points within `gap` of the clay's surface."""
    return np.flatnonzero(np.abs(brush.clay.dist) < gap * brush.size)


def hands(brush):
    """Old, veined hands with swollen knuckles and long yellow nails, their wrists lost in the sleeves."""
    bare(brush)
    half = brush.fold(0)
    half.tube(((22.6, -3.0, 85), ARM[2], (28.4, 2.6, 74.0)), (3.6, 3.1, 2.9), k=1.5)
    half.tube(((28.8, 4.6, 73.0), (30.2, 6.4, 68.0)), (3.0, 2.6), k=2.0, smooth=False)
    half.tube(((29.4, 7.6, 71.0), (30.6, 7.4, 67.4)), (2.2, 2.0), k=1.8, smooth=False)
    for order, (line, thick) in enumerate(zip(FINGERS, THICK)):
        path = np.array(line)
        half.tube(path, np.array((1.1, .92, .84, .62)) * thick, k=.6 if order else 1.1)
        if order:
            half.tube((path[0], (29.2, .55 * path[0][1] + 1.7, 72.4)), (.62, .3), k=.9, smooth=False)
        for joint, more in zip(path[:3], (1.12, 1.08, 1.0)):
            half.ball(joint + (.28, .08, .05), thick * more, k=.4)
        way = (path[-1] - path[-2]) / np.linalg.norm(path[-1] - path[-2])
        nail = path[-1] + .30 * thick * way + (.42 * thick, 0, 0)
        half.tube((nail - .5 * way, nail + .55 * way, nail + 1.35 * way), (.44 * thick, .42 * thick, .16), k=.10, smooth=False, material=1.0)
    near = near_surface(half, 2.0)
    if len(near):
        spots = half.points[near]
        lift = .10 * hide(spots, (.9, .9, .5), 5) + .03 * soft(spots, .4, 9, 2) + .12 * soft(spots, (3, 3, 2), 3, 3)
        lift -= .16 * np.clip(1 - np.abs(np.sin(spots[:, 2] * 2.4 + 1.5 * soft(spots, 2, 8, 2))) / .22, 0, 1) * (spots[:, 2] < 68)
        half.clay.dist[near] -= (lift * (half.clay.material[near] < .5) * half.size).astype(np.float32)


def tail_place(points):
    """(length from the root, distance from the middle line, half width there) of points about the tail."""
    path = spline(np.array(TAIL, float), steps=6)
    place, gap = along(points.astype(float), path[:, :3])
    steps = np.r_[0, np.cumsum(np.linalg.norm(np.diff(path[:, :3], axis=0), axis=1))]
    return place, gap, np.interp(place, steps, path[:, 3])


def ring_place(points):
    """(how far through its ring each point of the tail lies, 0 to 1, that ring's length, gap to the middle, half width)."""
    place, gap, wide = tail_place(points)
    place = place + 1.3 * soft(points, 9, 61, 2)
    order = np.clip(np.searchsorted(RINGS, place) - 1, 0, len(RINGS) - 2)
    start, end = np.array(RINGS, float)[order], np.array(RINGS, float)[order + 1]
    return np.clip((place - start) / (end - start), 0, 1), end - start, gap, wide


def tail(brush):
    """The fat grub's tail behind the gown: soft rings that lap one another, folded, pored, flattened where it lies."""
    y = brush.points[:, 1]
    near = np.flatnonzero((y < -18) & (y > -100) & (np.abs(brush.points[:, 0]) < 30) & (brush.points[:, 2] < 42))
    if not len(near):
        return
    spots = brush.points[near]
    t, _, gap, wide = ring_place(spots)
    bulge = np.clip(1 - (2 * t ** 1.25 - 1) ** 2, 0, 1) ** .45
    ring = wide * (.86 + .155 * bulge)
    size = np.clip(wide / 14, .25, 1)
    lift = size * (.55 * soft(spots, 7, 62, 3) + .22 * hide(spots, (2.4, 1.3, 2.4), 63) + .10 * hide(spots, .8, 64)) + .03 * soft(spots, .5, 9, 2)
    first, _ = cells(spots, 4.4, 65)
    lift += .55 * size * smoothstep(.26, .06, first) * smoothstep(-.1, .4, soft(spots, 12, 66, 2))
    shape = np.maximum((gap - ring - lift) * .85, .35 - spots[:, 2] - .5 * lift)
    brush.clay.blend(near, (shape * brush.size).astype(np.float32), .8 * brush.size)


def flesh_paint(points, material):
    """(red, green, blue, gloss) of the hands and tail."""
    small, blotch = soft(points, 1.5, 42, 3, .6), soft(points, 8, 71, 4, .6)
    color = mixed(TAN, PALE, .5 + .8 * soft(points, 12, 72, 3))
    on_tail = points[:, 1] < -16
    t, long, _, _ = ring_place(points)
    fold = np.exp(-(np.minimum(t, 1 - t) * long / 1.5) ** 1.2) * on_tail
    color = mixed(color, FLUSH, np.maximum(smoothstep(-.05, .7, blotch + .35 * small), .55 * fold) * .8)
    spots, _ = cells(points, 2.6, 44)
    color = mixed(color, DEEP, np.maximum(fold * .55, .7 * smoothstep(.27, .10, spots) * smoothstep(-.1, .5, soft(points, 9, 73, 2))))
    color = mixed(color, MUD, on_tail * smoothstep(6, 0, points[:, 2] + 2.5 * blotch) * .6)
    color *= (1 + .16 * small + .12 * hide(points, (1.5, 1.5, .85), 5))[:, None]
    nail = material > .5
    color = mixed(color, NAIL * (1 + .2 * small)[:, None], nail)
    return np.column_stack([color, np.where(nail, .5, .36 + .12 * small)])


def gown_shape(points):
    """The distance from the bare gown, before its folds: a full, deep-bodied robe hunched up behind the neck."""
    x, y, z = points.T
    table = np.array(GOWN, float)
    middle, wide, ahead, behind = (np.interp(z, table[:, 0], table[:, k]) for k in range(1, 5))
    deep = np.where(y > middle, ahead, behind)
    share = (np.abs(x / wide) ** 2.2 + np.abs((y - middle) / deep) ** 2.2) ** (1 / 2.2)
    reach = np.hypot(x, y - middle) / np.maximum(share, 1e-3)
    return np.where(share > 1e-3, (share - 1) * reach, -deep) * .8


@lru_cache(None)
def pipes():
    """(angle, half width, height it starts at, depth, drift) of every hanging fold: no two alike, some of them pairs."""
    rng, out, at = np.random.default_rng(23), [], -np.pi
    while at < np.pi - .10:
        wide = rng.uniform(2.0, 4.6)
        out.append((at, wide, rng.choice((58, 74, 92, 110)) + rng.uniform(-8, 8), rng.uniform(1.1, 3.0), rng.uniform(-.10, .10)))
        at += (wide * rng.uniform(1.9, 3.6)) / 34
    return tuple(out)


def drapes(points):
    """The height of the hung cloth: round folds that start here and there and open toward the hem, none under the medallion."""
    x, y, z = points.T
    turn, reach = np.arctan2(x, y + 3), np.hypot(x, y + 3)
    turn = turn + .035 * np.sin(z / 13) + .05 * soft(points, (30, 30, 34), 81, 2)
    total = np.zeros(len(points))
    for angle, wide, start, deep, drift in pipes():
        gap = np.angle(np.exp(1j * (turn - angle - drift * (start - z) / 90))) * reach
        grown = smoothstep(start, start - 46, z)
        own = wide * (.55 + .55 * grown)
        ridge = np.exp(-np.abs(gap / own) ** 2.4) - .55 * np.exp(-((np.abs(gap) - 1.35 * own) / (.42 * own)) ** 2)
        total += deep * grown * ridge
    sag = .55 * soft(points, (13, 13, 8), 82, 3) + .16 * soft(points, (4, 4, 6), 83, 3)
    rumpled = .50 * soft(points, (9, 9, 3.2), 84, 3) * smoothstep(50, 90, z)
    return (total + sag + rumpled) * (1 - under_medallion(points)) + .07 * soft(points, (.7, .7, .9), 96, 2)


def under_medallion(points):
    """Whether places on the gown lie under the medallion, which presses the cloth flat, 0 to 1."""
    x, y, z = points.T
    return (y > 6) * smoothstep(19, 14, np.hypot(x, .82 * (z - 66)))


def sleeves(brush):
    """Very wide sleeves that hang open below the wrists, crushed at the elbow, dark inside."""
    bare(brush)
    half = brush.fold(0)
    path = np.array(ARM[:3] + ((28.4, 2.8, 74.2),))
    half.tube(((8, -5.5, 109), *path), (12.0, 10.4, 7.8, 8.0, 8.8), k=4.5, smooth=False)
    half.tube(((20, -5.5, 91), (25.2, -6.5, 80), (27.8, -7.0, 72.6)), (6.6, 7.6, 9.2), k=4.0, smooth=False)
    way = (path[-1] - path[-2]) / np.linalg.norm(path[-1] - path[-2])
    end = (half.points - path[-1]) @ way - .10 * (half.points[:, 1] - 2) - .35 * soft(half.points, 6, 85, 2)
    out = np.minimum(polyline_distance(half.points.astype(float), path[1:], np.array((7.8, 8.0, 8.8))),
                     polyline_distance(half.points.astype(float), np.array(((25.2, -6.5, 80), (27.8, -7.0, 72.6))), np.array((7.6, 9.2))))
    outside = half.points[:, 0] > 9
    near = np.flatnonzero((np.abs(out) < 5) & outside)
    lift = np.zeros(len(out))
    if len(near):
        spots = half.points[near]
        place, _ = along(spots.astype(float), path)
        crush = np.sin(place * .55 + 2.6 * soft(spots, (9, 9, 14), 86, 2)) * np.exp(-((place - 23) / 9) ** 2)
        lift[near] = .75 * crush + .8 * soft(spots, (6, 6, 15), 87, 3) + .2 * soft(spots, 3, 88, 3)
    half.swell(lift * smoothstep(-22, -12, end) + .35 * outside * np.exp(-((end + 1.3) / .7) ** 2) * (np.abs(out) < 4))
    half.cut(np.where(outside & (out < 6), end, -9.0), k=.35)
    half.cut(np.where(outside, np.minimum(-out - .95 + lift * .6, (end + 13) * .7), -9.0), k=.5)


def front_lap(spots):
    """The height of the gown's front, one side lapped over the other from the throat to the hem."""
    lap = spots[:, 0] - 5 - .10 * (86 - spots[:, 2]) + .8 * soft(spots, (9, 9, 16), 89, 2)
    return (spots[:, 1] > 6) * (1 - under_medallion(spots)) * (.75 * smoothstep(.25, -.25, lap) + .30 * np.exp(-((lap + 1.0) / .6) ** 2))


def heaped(spots):
    """The height of the cloth rucked up over the tail where it comes out."""
    _, gap, wide = tail_place(spots)
    over = gap - wide
    waves = .7 * np.sin(over * .9 + 2 * soft(spots, 8, 90, 2)) * smoothstep(13, 5, over) * smoothstep(1, 4, over)
    return (spots[:, 1] < -18) * (1.8 * np.exp(-((over - 1.6) / 1.5) ** 2) + waves)


def gown(brush):
    """The gown's body: hunched, lapped across the front, its collar rolled, its hem turned, and heaped where the tail comes out."""
    points = brush.points
    x, _, z = points.T
    shape = gown_shape(points)
    near = np.flatnonzero(np.abs(shape) < 7)
    if len(near):
        spots = points[near]
        hem = .35 * np.exp(-((spots[:, 2] - 2.0) / 1.0) ** 2) - .25 * np.exp(-((spots[:, 2] - 4.2) / .3) ** 2)
        shape[near] -= drapes(spots) + front_lap(spots) + heaped(spots) + hem
    shape = np.maximum.reduce([shape, .5 - z + .3 * np.sin(x / 5), z - 129])
    brush.clay.blend(np.arange(len(z)), (shape * brush.size).astype(np.float32), 1.6 * brush.size)
    half = brush.fold(0)
    rim = spline(np.array(COLLAR), steps=8)
    half.tube(rim, 2.5, k=2.2, smooth=False)
    beside = np.flatnonzero(polyline_distance(half.points.astype(float), rim, np.zeros(len(rim))) < 7)
    if len(beside):
        spots = half.points[beside]
        half.clay.dist[beside] -= ((.55 * soft(spots, (5, 5, 5), 91, 3) + .15 * soft(spots, 2, 92, 2)) * half.size).astype(np.float32)


def gown_paint(points, material):
    """(red, green, blue, gloss) of the gown: uneven old dye, faded on the high folds, filthy at the hem."""
    worn = soft(points, (16, 16, 28), 93, 4, .6)
    high = np.clip(drapes(points) / 1.6, -1, 1)
    color = mixed(CRIMSON, SHADE, .35 - .6 * high + .5 * worn)
    color = mixed(color, FADED, smoothstep(.1, 1.0, high + .6 * worn) * .55)
    color = mixed(color, MUD, smoothstep(17, 1, points[:, 2] + 8 * soft(points, (7, 7, 14), 94, 4, .65)) * .75)
    color *= (1 + .10 * soft(points, (.8, .8, 2.4), 95, 3))[:, None]
    return np.column_stack([color, np.full(len(points), .16) + 0 * material])


def pad_bend(a, b):
    """How the hide on the shoulder curves away from its middle."""
    return -.016 * a ** 2 - .012 * b ** 2


def shoulder(brush):
    """The dark round hide on his right shoulder that the skull lies on."""
    bare(brush)
    pad = brush.local(PAD, PAD_WAYS)
    a, b, c = pad.points.T
    near = np.flatnonzero((np.abs(c) < 8) & (np.hypot(a, b) < 20))
    if len(near):
        a, b, c, spots = a[near], b[near], c[near], pad.points[near]
        grain = .22 * soft(spots, 4, 103, 3) + .09 * hide(spots, .7, 104)
        leaf = np.maximum(np.abs(c - pad_bend(a, b)) - .6 - grain, (np.hypot(a / PAD_SIZE[0], b / PAD_SIZE[1]) - 1) * 11) * .85
        pad.clay.blend(near, (leaf * pad.size).astype(np.float32), .35 * pad.size)


def hide_paint(points, material):
    """(red, green, blue, gloss) of the blue-black hide."""
    small, wide = soft(points, .9, 105, 3, .6), soft(points, 4, 106, 4, .6)
    return np.column_stack([DARKHIDE * (1 + .35 * wide + .25 * small)[:, None], .42 + .08 * small + 0 * material])


def beast(brush):
    """The long skull of a grazing beast, seen from above with its nose toward -y: x across, z up out of the hide."""
    bare(brush)
    half, ring = brush.fold(0), np.linspace(0, 2 * np.pi, 13)[:-1]
    brush.ball((0, 5.4, 2.4), (4.0, 4.3, 3.2), k=.3)
    brush.ball((0, 2.4, 3.9), (3.5, 3.8, 1.9), k=1.2)
    half.ball((2.7, .8, 1.6), (2.2, 2.4, 1.3), k=.6)
    brush.tube(((0, .4, 3.9), (0, -3.4, 3.3), (0, -7.0, 2.4), (0, -10.0, 1.7)), (2.7, 2.15, 1.75, 1.65), k=1.2)
    half.tube(((4.3, .4, 3.0), (4.2, -1.8, 2.7), (2.6, -4.0, 2.4)), (.85, .95, .7), k=.9)
    half.tube(((4.5, 1.2, 2.9), (5.0, 3.4, 1.7), (4.2, 6.0, .9)), (.70, .62, .70), k=.5)
    half.ball((2.95, .95, 5.0), (1.62, 1.80, 2.5), k=.30, carve=True)
    half.tube([(2.85 + 1.86 * np.cos(t), .95 + 2.02 * np.sin(t), 4.45 - .55 * np.cos(t)) for t in ring], .42, k=.5, closed=True)
    half.tube(((.9, 2.3, 5.6), (2.6, 3.2, 5.55), (4.4, 3.3, 4.0)), (.55, .75, .5), k=1.7)
    half.ball((4.0, 5.7, 3.6), (.9, 2.0, 1.2), k=.9, carve=True)
    half.tube(((.45, 1.6, 5.7), (.55, -2.4, 5.2), (.45, -5.3, 4.2)), (.55, .60, .35), k=.6)
    brush.ball((0, -7.5, 4.0), (1.05, 2.25, 1.9), k=.3, carve=True)
    half.tube(((1.25, -5.2, 3.7), (1.38, -7.6, 3.1), (.95, -10.2, 2.3)), (.45, .50, .55), k=.5)
    half.tube(((.55, -10.4, 1.8), (.62, -12.4, 1.7), (.52, -14.2, 2.1)), (.60, .52, .14), k=.14, material=1.0)
    half.tube(((1.45, -9.9, 1.5), (1.60, -11.3, 1.3), (1.55, -12.2, 1.4)), (.44, .34, .10), k=.14, material=1.0)
    for k in range(5):
        out = 2.05 + .17 * k
        half.tube(((out, -6.6 + 1.2 * k, 1.3), (out + .22, -6.7 + 1.2 * k, .1)), (.52, .42), k=.12, smooth=False, material=1.0)
    for high, up in ((9.9, 1.7), (12.4, 1.2)):
        brush.ball((0, high, up), (1.5, 1.05, 1.3), k=.3)
        half.tube(((0, high, up), (2.6, high + .2, up + .2)), (.7, .38), k=.4, smooth=False)
        brush.tube(((0, high, up), (0, high + .7, up + 2.6)), (.65, .35), k=.4, smooth=False)


def weathered(brush):
    """Pits, a few cracks and the sutures of the forehead over the beast's skull."""
    near = near_surface(brush, 1.5)
    if len(near):
        spots = brush.points[near]
        seam = np.abs(spots[:, 0] + .10 * np.sin(6 * spots[:, 1])) + 9 * (spots[:, 1] < -1)
        lift = .09 * soft(spots, 1.6, 102, 4) - .10 * bone_cracks(spots) - .10 * np.exp(-(seam / .09) ** 2) * (spots[:, 2] > 3)
        brush.clay.dist[near] -= (lift * brush.size).astype(np.float32)


def bone_cracks(spots):
    """Where fine cracks run over the skull, 0 to 1."""
    return np.clip(1 - np.abs(soft(spots, (5, 9, 5), 101, 3)) / .03, 0, 1)


def bone_paint(spots, material):
    """(red, green, blue, gloss) of the old skull and its browner teeth."""
    small, wide = soft(spots, .9, 105, 3, .6), soft(spots, 4, 106, 4, .6)
    bone = mixed(mixed(BONE, CHALK, .4 + .9 * wide), STAINED, smoothstep(.1, .9, -wide + .4 * small) * .6)
    bone = mixed(bone, STAINED, np.maximum(.7 * bone_cracks(spots), .55 * smoothstep(.4, .9, material)))
    return np.column_stack([bone, .30 + .08 * small + .2 * material])


def fur(rows=3, around=44):
    """Corner rows (triangles * 3, position, normal, bottom-up uv) of the strips of fur round the hide, one above another."""
    out = []
    for row in range(rows):
        turn = np.linspace(0, 2 * np.pi, around + 1) + .05 * row
        way = np.column_stack([np.cos(turn), np.sin(turn)])
        wave = 1 + .10 * np.sin(5 * turn + 2 * row) + .06 * np.sin(11 * turn + row)
        wave[-1] = wave[0]
        lines = []
        for step in np.linspace(0, 1, 4):
            flat = way * (PAD_SIZE * (.93 - .06 * row) + (4.9 - .7 * row) * step * wave[:, None]) + np.array((0, -1.5)) * step ** 2
            high = pad_bend(*flat.T) + .25 + .30 * row + (1.0 + .3 * row) * np.sin(np.pi * step ** .7) * (1 - .35 * step)
            lines.append(np.column_stack([flat, high]))
        grid = np.stack(lines)
        up = np.column_stack([.55 * way, np.full(len(way), .85)]) @ PAD_WAYS
        uv = np.stack(np.broadcast_arrays(turn * 1.1 + .37 * row, 1 - np.linspace(0, 1, 4)[:, None]), -1)
        rows_of = np.concatenate([PAD + grid @ PAD_WAYS, np.broadcast_to(up, grid.shape), uv], -1)
        a, b, c, d = rows_of[:-1, :-1], rows_of[1:, :-1], rows_of[1:, 1:], rows_of[:-1, 1:]
        out.append(np.stack([a, b, c, a, c, d], 2).reshape(-1, 8))
    return np.concatenate(out)


def fur_page(high=256, wide=512):
    """The RGBA page of the fur, roots at the top: thousands of drawn hairs, dark below and tawny at their tips."""
    rng = np.random.default_rng(8)
    page = Image.new("RGBA", (wide, high), (*FURROOT, 0))
    pen = ImageDraw.Draw(page)
    for depth in np.linspace(0, 1, 2600):
        start, long = rng.uniform(0, wide), high * rng.uniform(.45, .97)
        lean = rng.normal() * 26 + 14 * np.sin(start / wide * 4 * np.pi)
        steps = np.linspace(0, 1, 9)
        spots = np.column_stack([start + lean * steps ** 1.6, long * steps])
        light = np.clip(.45 + .55 * depth + rng.normal() * .14, 0, 1.2)
        for k, (one, two) in enumerate(zip(spots, spots[1:])):
            tone = (np.array(FURROOT) * (1 - steps[k]) + np.array(FUR) * steps[k]) * light
            for shift in (-wide, 0, wide):
                pen.line([one[0] + shift, one[1], two[0] + shift, two[1]], fill=(*np.clip(tone, 0, 255).astype(int), 255), width=2 if k < 5 else 1)
    return page


def gown_front(across, high):
    """How far ahead the gown's chest lies at places (across, height), its folds left out."""
    table = np.array(GOWN, float)
    middle, wide, ahead = (np.interp(high, table[:, 0], table[:, k]) for k in range(1, 4))
    return middle + ahead * np.clip(1 - np.abs(across / wide) ** 2.2, .02, None) ** (1 / 2.2)


def lying(spots, out=1.5):
    """Places on the gown's chest from (across, height) `spots`, `out` ahead of it."""
    across, high = np.array(spots, float).T
    return np.column_stack([across, gown_front(across, high) + out, high])


def medallion(brush):
    """The gold openwork medallion of leaves about an upright spear, hanging from great gold beads on the gown's chest."""
    bare(brush)
    half = brush.fold(0)
    leaves = half.local((0, 0, 0), np.diag((1, FLAT, 1)))
    for line, radii in CREST:
        path = lying(line) * (1, FLAT, 1)
        leaves.tube(path, radii, k=.35)
        half.tube(lying(line, 1.5 + .75 * max(radii) / FLAT), .28, k=.3)
    brush.tube(lying(((0, 54.6), (0, 62.0), (0, 70.0), (0, 74.0), (0, 79.4)), 1.9), (1.0, .8, .9, 1.7, .12), k=.3)
    half.tube(lying(((0, 72.6), (1.6, 71.6), (2.9, 73.2)), 1.8), (.8, .6, .12), k=.3)
    brush.ball(lying(((0, 56.2),), 2.1)[0], (1.9, 1.1, 1.9), k=.3)
    for across, high, size in BEADS:
        half.ball(lying(((across, high),), .6 + .75 * size)[0], (size, .9 * size, size), k=.12)
    half.tube(lying([(8.2, 73.4)] + [bead[:2] for bead in BEADS], 1.4), .42, k=.12, smooth=False)
    near = near_surface(brush, 1.0)
    if len(near):
        spots = brush.points[near]
        brush.clay.dist[near] -= ((.07 * soft(spots, 1.4, 111, 3) - .09 * smoothstep(.22, .08, cells(spots, 1.7, 112)[0])) * brush.size).astype(np.float32)


def gold_paint(points, material):
    """(red, green, blue, gloss) of old gold, tarnished in its hollows and rubbed bright."""
    dull = smoothstep(-.2, .7, soft(points, 3, 113, 4, .6))
    return np.column_stack([mixed(GOLD, TARNISH, .7 * dull), .85 - .45 * dull + 0 * material])
