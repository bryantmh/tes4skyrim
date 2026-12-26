"""N'Gasta's head: the concept drawing's heavy, furrowed, almost human face on the proportions of his own model.

Everything here is in the places of his model's head (`body.HEAD` carries it to Skyrim's bones); the face looks to +y.
See: docs/commentary/assets_redguard_visual_overhaul.md#ngasta
"""
import numpy as np

from cage_sculpt import smoothstep
from grain import cells, crease, hide, mixed, soft, srgb
from remains.build import bare
from sload.body import on_head
from statue import inside

#: The middle of the mouth and the way it faces.
MOUTH, FACING = np.array((0, 50.6, 13.6)), np.array((0, .966, -.259))
UP = np.cross((1.0, 0, 0), FACING)
EYE = np.array((8.0, 46.9, 27.6))
#: The cap's edge seen from the side (y, z): over the brow, down before the ear, up over it, and round the nape.
CAP_EDGE = ((60, 37.5), (50, 35.4), (44.5, 32.4), (40.5, 27.5), (38.6, 20.0), (33.4, 19.5), (33.0, 27.4), (30.0, 30.2), (26.0, 27.0), (24.0, 18.0), (20, 14), (0, 10))
#: The strap from the cap: how far out it hangs at each height, its middle and half width front to back.
STRAP = ((-13, 19.2), (-4, 19.8), (4, 20.3), (11, 20.6), (16, 20.3), (22, 19.4), (27, 18.2))
STRAP_Y, STRAP_WIDE = 36.0, 2.7
#: Folds of the face, one side: (line, depth, width).
FOLDS = (
    (((1.2, 53, 26.4), (1.9, 52.6, 29.4), (1.5, 51.6, 32.6)), .75, .42), (((3.6, 52.4, 30.0), (3.2, 51.6, 32.4), (3.4, 50.2, 34.6)), .4, .3),
    (((0, 51.0, 33.4), (5, 50.2, 34.6), (10, 47.6, 34.9), (14.5, 43.5, 33.6)), .5, .4), (((0, 50.0, 35.2), (5, 49.2, 36.2), (9.5, 46.8, 36.4)), .35, .34),
    (((3.6, 51.4, 26.6), (6.2, 50.8, 24.6), (9.8, 49.0, 24.0), (13.4, 45.4, 25.0)), .7, .42), (((4.2, 52.2, 25.0), (7.4, 50.8, 22.8), (11.4, 47.6, 22.4), (14.6, 43.8, 23.4)), .55, .40),
    (((12.4, 45.4, 28.4), (15.2, 42.0, 29.2), (17.2, 38.2, 30.4)), .45, .3), (((12.4, 45.2, 27.4), (15.6, 41.4, 27.0), (17.8, 37.6, 26.4)), .5, .32),
    (((12.2, 45.2, 26.4), (15.4, 41.2, 24.6), (17.8, 37.2, 22.4)), .45, .3), (((3.0, 53.6, 24.6), (8.0, 51.4, 21.6), (11.6, 47.8, 16.6), (12.2, 46.0, 10.6), (10.0, 45.6, 4.8)), 1.0, .6),
    (((9.6, 49.4, 20.6), (13.6, 45.0, 16.4), (14.6, 43.0, 10.0), (12.6, 43.4, 3.6)), .75, .5), (((13.4, 45.0, 20.4), (16.6, 40.4, 15.4), (17.0, 38.8, 8.4), (14.4, 40.4, 1.6)), .7, .5),
    (((16.4, 40.4, 20.4), (18.6, 35.6, 14.2), (18.4, 34.6, 6.6), (15.6, 36.4, -.6)), .6, .5), (((18.6, 33.4, 18.4), (19.2, 30.4, 11.0), (17.8, 31.0, 3.4)), .5, .45),
    (((8.6, 48.4, 4.6), (12.4, 44.6, 7.2), (15.4, 41.0, 11.4)), .35, .3), (((14.6, 42.6, 13.6), (17.4, 38.0, 17.6), (18.8, 34.0, 19.6)), .35, .3),
    (((0, 46.6, 1.4), (6.5, 45.4, 1.8), (12, 41.6, 3.2)), .9, .6), (((0, 43.0, -2.0), (7.5, 41.4, -1.6), (13.4, 36.6, .6), (17, 31, 5)), 1.0, .65),
    (((0, 37.0, -4.0), (8, 35.4, -3.6), (14.4, 30.4, -1.0), (18, 25, 5)), 1.0, .7), (((0, 30.6, -4.6), (8.4, 29, -4.2), (15, 24, -1.0), (18.4, 19, 6)), .9, .7),
)
#: Skin: its common color, pale and flushed parts, old blood in the folds, liver spots; lips, gums, teeth, throat; leather.
TAN, PALE, FLUSH = srgb(176, 143, 116), srgb(205, 180, 148), srgb(150, 80, 66)
DEEP, SPOT, LIP, WET = srgb(84, 42, 34), srgb(92, 62, 48), srgb(146, 92, 80), srgb(98, 36, 32)
TOOTH, STAIN, THROAT = srgb(170, 146, 94), srgb(82, 58, 30), srgb(26, 8, 8)
LEATHER, WORN, SCORCHED = srgb(84, 50, 31), srgb(118, 80, 54), srgb(48, 28, 19)


def mouth_places(points):
    """(distance from the mouth's axis, angle round it, height out of the face) of places of the head."""
    off = points - MOUTH
    across, high = off[:, 0], off @ UP
    return np.hypot(across, high), np.arctan2(high, across), off @ FACING


def at_mouth(across, high, out):
    """The place `across` and `high` from the mouth's axis, `out` ahead of the face."""
    return MOUTH + across * np.array((1.0, 0, 0)) + high * UP + out * FACING


def cap_depth(points):
    """How far inside the cap's outline each place lies, seen from the side."""
    return inside(points[:, 1:], (((-20, 10), (-20, 70), (60, 70), *CAP_EDGE),))


def skull(brush):
    """The bulk of the head: a broad brow over sunken eyes, hanging cheeks, no chin, and a neck of thick rolls."""
    bare(brush)
    head = on_head(brush)
    half = head.fold(0)
    head.ball((0, 29, 21.5), (18.4, 21.8, 18.6), k=1)
    head.ball((0, 41, 27), (13.6, 10.2, 9.0), k=5)
    head.ball((0, 40, 13.4), (14.2, 10.6, 12.6), k=5)
    head.ball((0, 12, 15), (17.5, 18, 17), k=8)
    half.ball((11.6, 40.6, 18.4), (6.6, 7.4, 6.6), k=3.5)
    half.ball((12.4, 37.4, 7.4), (6.2, 8.6, 7.4), k=4)
    for y, z, wide in ((41.5, .4, 11.5), (35.0, -2.2, 13.5), (27.5, -3.0, 14.5)):
        head.tube(((-.8 * wide, y - 13, z + 10), (-wide, y - 6, z + 5), (-.6 * wide, y - 1.4, z + .8), (0, y, z), (.6 * wide, y - 1.4, z + .8), (wide, y - 6, z + 5), (.8 * wide, y - 13, z + 10)), (2.0, 2.8, 3.5, 3.8, 3.5, 2.8, 2.0), k=2.6)


def eyes(brush):
    """Small deep eyes in slack, heavy lids, bagged below, under a brow drawn down in a scowl."""
    half = on_head(brush).fold(0)
    half.ball(EYE + (.6, 3.4, .1), (4.7, 3.6, 2.7), k=2.4, carve=True)
    half.tube(((.8, 51.4, 30.6), (3.4, 51.8, 30.0), (7.4, 50.8, 31.2), (12.0, 47.0, 31.8), (16.0, 41.0, 30.2)), (1.4, 1.9, 2.2, 2.1, 1.3), k=2.0)
    half.ball(EYE, (2.75, 2.5, 2.5), k=.12, material=1.0)
    half.tube(((3.9, 48.9, 27.3), (6.0, 49.6, 29.1), (8.6, 49.3, 29.5), (11.4, 46.9, 28.6), (13.4, 44.0, 27.2)), (.55, .95, 1.1, .95, .5), k=.5, material=0.0)
    half.tube(((3.9, 48.8, 27.0), (6.2, 49.2, 26.0), (8.8, 48.7, 25.8), (11.6, 46.4, 26.2), (13.4, 43.9, 26.9)), (.5, .75, .85, .75, .45), k=.5, material=0.0)
    half.tube(((4.6, 50.8, 25.6), (7.4, 50.0, 24.0), (10.8, 47.2, 23.9), (13.6, 43.8, 25.0)), (.8, 1.35, 1.4, .8), k=1.2, material=0.0)
    half.ball((1.7, 53.0, 24.4), (.5, 1.2, .75), k=.5, carve=True)
    half.ball((2.0, 51.6, 25.2), (1.9, 1.9, 1.6), k=1.6)


def mouth(brush):
    """Swollen puckered lips drawn round over the hollow that his teeth stand in."""
    head = on_head(brush)
    turn = np.linspace(0, 2 * np.pi, 19)[:-1]
    swell = 1 + .16 * np.sin(2 * turn + .9) + .10 * np.sin(5 * turn) + .07 * np.sin(7 * turn + 2)
    head.tube([at_mouth((7.7 + .5 * np.sin(3 * a)) * np.cos(a), (7.2 + .4 * np.sin(2 * a + 1)) * np.sin(a) - .3, .2 + .5 * np.sin(3 * a + 1)) for a in turn], 2.2 * swell, k=2.6, closed=True, material=0.0)
    head.tube([at_mouth(6.3 * np.cos(a), 5.6 * np.sin(a), 1.7 + .3 * np.sin(4 * a)) for a in turn], 1.35 * swell[::-1], k=1.3, closed=True, material=0.0)
    out, _, high = mouth_places(head.points)
    across, up = head.points[:, 0], (head.points - MOUTH) @ UP
    hole = 1 - np.sqrt((across / 5.5) ** 2 + (up / 4.7) ** 2)
    head.cut(np.minimum(hole * 5, high + 9.0), k=.5)
    pucker = np.arctan2(up, across)
    bent = pucker + .10 * np.sin(1.1 * out + 3 * pucker) + .05 * np.sin(2.3 * out)
    ring = smoothstep(4.8, 6.4, out) * smoothstep(14.5, 9.0, out) * (high > -3)
    for count, deep, start in ((8.5, .55, .7), (15.5, .30, 2.1), (28.5, .15, .2)):
        pleats = np.abs(np.sin(count * bent + 1.7 * np.sin(2 * pucker + start) + 1.1 * np.sin(5 * pucker + 2 * start)))
        head.swell(ring * deep * (pleats ** .5 - .75) * (.6 + .4 * np.sin(3 * pucker + 3 * start)))


def teeth(brush):
    """His gums and two rows of long, worn teeth, each its own shape, a little apart and none quite straight."""
    bare(brush)
    half = on_head(brush).fold(0)
    for side in (1, -1):
        half.tube([at_mouth(5.8 * t, side * (4.7 - .9 * t * t), -1.7 - 2.6 * t * t) for t in np.linspace(0, 1, 7)], 1.7, k=.4, material=0.0)
        for k, wide in enumerate((1.02, .96, .90, .84)):
            t = (.55 + 1.12 * k) / 4.6
            long = 3.5 - .28 * k + .22 * np.sin(4.1 * k + 2 * side)
            across, root, out = 4.9 * t, side * (4.1 - .9 * t * t), -.75 - 2.5 * t * t
            lean = .12 * np.sin(3.3 * k + side)
            for shift in (-.27 * wide, 0, .27 * wide):
                half.tube((at_mouth(across + 1.05 * shift, root + side * .6, out - .35), at_mouth(across + shift, root - side * .45 * long, out + .12), at_mouth(across + .95 * shift + lean, root - side * long, out - .02)),
                          (.40 * wide, .37 * wide, .27 * wide), k=.10, smooth=False, material=1.0)


def teeth_paint(points, material):
    """(red, green, blue, gloss) of the teeth, browner toward the gums, and the wet gums."""
    small, wide = soft(points, 1.0, 52, 3, .6), soft(points, 3.0, 53, 3, .6)
    up = np.abs((points - MOUTH) @ UP)
    ivory = mixed(TOOTH, STAIN, smoothstep(1.2, 4.2, up + .6 * small) * .75 + .25 * np.clip(wide, 0, 1)) * (1 + .12 * small)[:, None]
    gums = mixed(WET, DEEP, .4 + .6 * wide) * (1 + .25 * small)[:, None]
    tooth = smoothstep(.45, .6, material)
    return np.column_stack([mixed(gums, ivory, tooth), .72 - .12 * tooth + .1 * small])


def bending(spots):
    """Places of the head with their sides folded together and a little unevenness, for lines drawn on one side."""
    half = np.column_stack([np.abs(spots[:, 0]), spots[:, 1:]])
    return half + .35 * np.column_stack([soft(spots, 5, 21 + k, 2) for k in range(3)])


def folded(brush):
    """The folds drawn for his face."""
    head = on_head(brush)
    near = np.flatnonzero(np.abs(brush.clay.dist) < 4.0 * brush.size)
    if len(near):
        spots = head.points[near]
        half, out = bending(spots), mouth_places(spots)[0]
        lift = sum(crease(half, line, 1.15 * deep, wide) for line, deep, wide in FOLDS) * smoothstep(8, 11, out)
        brush.clay.dist[near] -= (lift * uncovered(spots) * (brush.clay.material[near] < .3) * brush.size).astype(np.float32)


def uncovered(spots):
    """Where the head is bare of its cap, 0 to 1."""
    return smoothstep(.3, -.5, cap_depth(spots)) * (np.linalg.norm(spots - (0, 28, 18), axis=1) < 34)


def skin(brush):
    """Lumps, leathery plates, warts and pores over everything that is bare."""
    head = on_head(brush)
    near = np.flatnonzero(np.abs(brush.clay.dist) < 4.0 * brush.size)
    spots = head.points[near]
    if not len(near):
        return
    half = bending(spots)
    out, _, _ = mouth_places(spots)
    face = smoothstep(9.5, 12.5, out)
    lift = face * .32 * soft(spots, (7, 7, 5), 3, 3)
    lift += (.35 + .65 * face) * (.05 + .10 * smoothstep(-.3, .6, soft(spots, 8, 7, 2))) * (hide(spots, (1.7, 1.7, .8), 5) + .5 * hide(spots, .55, 6))
    lift += .035 * soft(spots, .5, 9, 2)
    first, _ = cells(spots, 3.1, 12)
    temple = np.exp(-(np.linalg.norm(half - (16.2, 40.0, 27.4), axis=1) / 4.6) ** 2)
    lift += face * (.9 * temple + .16) * smoothstep(.34, .10, first) * smoothstep(.1, .5, soft(spots, 6, 14, 2) + temple)
    brush.clay.dist[near] -= (lift * uncovered(spots) * (brush.clay.material[near] < .3) * brush.size).astype(np.float32)


def ears(brush):
    """His thick, crumpled ears, behind the straps: flesh that swells out of the head, with a rolled rim and folds inside it."""
    half = on_head(brush).fold(0)
    half.ball((16.6, 28.4, 23.0), (3.6, 5.4, 6.6), k=3.2)
    half.tube(((17.6, 32.2, 19.4), (19.0, 32.6, 23.6), (19.4, 30.4, 27.8), (19.6, 26.8, 28.4), (19.8, 24.0, 25.2), (19.4, 24.2, 20.8), (18.6, 27.0, 17.2), (17.6, 30.0, 16.8)),
              (.7, 1.05, 1.3, 1.35, 1.3, 1.2, 1.25, .9), k=1.5)
    half.ball((20.6, 28.4, 23.4), (1.9, 2.5, 3.4), k=1.5, carve=True)
    half.tube(((18.6, 30.4, 26.0), (19.2, 27.6, 25.6), (19.3, 26.6, 22.6), (18.7, 28.0, 19.6)), (.45, .8, .85, .5), k=1.0)
    half.tube(((18.2, 31.6, 22.4), (19.0, 30.4, 21.6), (18.8, 29.4, 20.0)), (.8, .9, .5), k=1.0)


def cap(brush):
    """The close leather cap: sewn from panels, hemmed, creased and scuffed, drawn down before the ears into long straps."""
    head = on_head(brush)
    near = np.flatnonzero(np.abs(brush.clay.dist) < 3.0 * brush.size)
    if len(near):
        spots = head.points[near]
        deep = cap_depth(spots) + .12 * soft(spots, 2.5, 31, 2)
        over = smoothstep(-.10, .16, deep) * smoothstep(1, 5, spots[:, 1]) * (np.linalg.norm(spots - (0, 28, 20), axis=1) < 34)
        seam = np.minimum(np.abs(spots[:, 0] + .15 * soft(spots, 4, 32, 2)), np.abs(np.abs(spots[:, 0]) - 11.0 - .10 * (spots[:, 1] - 30)))
        hem = np.minimum(seam, np.abs(deep - 1.35))
        lift = .55 + .20 * np.exp(-((seam - .5) / .4) ** 2) - .5 * np.exp(-(seam / .16) ** 2) + .15 * smoothstep(1.5, 1.1, deep) - .22 * np.exp(-((deep - 1.35) / .14) ** 2)
        thread = np.exp(-((hem - .42) / .12) ** 2) * smoothstep(-.3, .3, np.sin(5.2 * (spots[:, 1] + spots[:, 2])))
        lift += .10 * thread + .30 * soft(spots, (8, 5, 5), 33, 3) + .05 * hide(spots, .8, 34) + .03 * hide(spots, .33, 35)
        worn = np.clip(soft(spots, 5, 38, 2), 0, 1)
        lift -= .20 * worn * np.exp(-(soft(spots, (9, 5, 6), 36, 2) / .10) ** 2) * smoothstep(1.6, 3, deep)
        brush.clay.dist[near] -= (over * lift * brush.size).astype(np.float32)
    straps(head.fold(0))


def straps(half):
    """The hanging strap on each side, its end cut to a swallow's tail."""
    x, y, z = half.points.T
    table = np.array(STRAP, float)
    ahead = y - STRAP_Y - .25 * np.sin(z / 6)
    out = np.interp(z, table[:, 0], table[:, 1]) + .35 * np.sin(z / 4.6 + 1) * smoothstep(2, -8, z)
    low = -13.2 + 4.2 * np.clip(1 - np.abs(ahead) / STRAP_WIDE, 0, 1)
    leaf = np.maximum.reduce([np.abs(x - out) - .42 * smoothstep(27, 19, z), np.abs(ahead) - STRAP_WIDE, low - z, z - 26])
    near = np.flatnonzero(leaf < 4)
    if len(near):
        spots, edge = half.points[near], STRAP_WIDE - np.abs(ahead[near])
        detail = .05 * hide(spots, .8, 34) + .12 * soft(spots, 4, 37, 3) - .10 * np.exp(-((edge - .6) / .12) ** 2)
        half.clay.blend(near, ((leaf[near] - detail) * half.size * .9).astype(np.float32), .15 * half.size)


def on_leather(points):
    """Whether places of the head belong to the cap or a strap, 0 to 1."""
    x, y, z = points.T
    table = np.array(STRAP, float)
    out = np.interp(z, table[:, 0], table[:, 1])
    near = np.linalg.norm(points - (0, 28, 20), axis=1) < 34
    strap = (np.abs(np.abs(x) - out) < 1.0) * (np.abs(y - STRAP_Y) < STRAP_WIDE + .5) * (z < 24) * (z > -14.5)
    return np.maximum(near * smoothstep(-.10, .08, cap_depth(points)) * (y > 1), strap)


def whiskers():
    """[(places from root to tip, half widths)] of the long barbel that hangs from either corner of his mouth."""
    line = np.array(((7.6, 50.6, 18.4), (9.0, 53.0, 17.6), (9.9, 53.6, 12), (9.6, 52.8, 3), (10.4, 52.4, -8), (10.0, 52.8, -17)))
    return [(line * (side, 1, 1), np.linspace(.42, .07, len(line))) for side in (1, -1)]


def paint(points, material):
    """(red, green, blue, gloss) of the head at `points`, its places; `material` tells eyes, teeth and wet flesh apart."""
    half = np.column_stack([np.abs(points[:, 0]), points[:, 1:]])
    out, _, high = mouth_places(points)
    blotch, small = soft(points, 7, 41, 4, .6), soft(points, 1.6, 42, 3, .6)
    color = mixed(TAN, PALE, .5 + .8 * soft(points, 11, 43, 3))
    color = mixed(color, FLUSH, smoothstep(.05, .75, blotch + .3 * small) * .75)
    folds = sum(np.clip(-crease(half, line, deep, 1.5 * wide), 0, 1) for line, deep, wide in FOLDS)
    color = mixed(color, DEEP, np.clip(folds, 0, 1) * .62)
    spots, _ = cells(points, 2.3, 44)
    color = mixed(color, SPOT, smoothstep(.26, .12, spots) * smoothstep(-.1, .4, soft(points, 8, 45, 2)) * .6)
    ear = np.exp(-(np.linalg.norm((half - (18.4, 28.2, 22.8)) / (4.5, 7.2, 8.0), axis=1)) ** 4)
    color = mixed(color, FLUSH * (1 + .30 * small)[:, None], ear * (.78 + .25 * blotch))
    lids = np.exp(-(np.linalg.norm((half - EYE - (.6, 1.8, 0)) / (4.6, 3, 2.3), axis=1)) ** 4)
    color = mixed(color, WET, lids * .6)
    color *= (1 + .16 * small + .10 * hide(points, (1.5, 1.5, .85), 5))[:, None]
    lips = smoothstep(10.6, 6.6, out + 1.5 * small + 1.2 * blotch) * (high > -2.5)
    color = mixed(color, mixed(LIP, WET, smoothstep(6.8, 4.8, out + .8 * small)) * (1 + .30 * small)[:, None], lips * .8)
    gloss = .34 + .10 * small + .34 * lips
    flesh = smoothstep(.2, .4, material)
    raw = WET * (1 + .35 * small)[:, None]
    color, gloss = mixed(color, raw, flesh), gloss + .3 * flesh
    color = mixed(color, THROAT, smoothstep(-2.6, -4.6, high) * (out < 5.6))
    color, gloss = eye_paint(points, material, color, gloss)
    hides = on_leather(points) * (material < .3)
    rubbed = np.maximum(np.exp(-(cap_depth(points) / .8) ** 2), .5 * smoothstep(1.2, .3, np.abs(points[:, 0])))
    scuff = np.clip(smoothstep(.15, .9, soft(points, (2.2, 1.6, 3), 46, 5, .7)) + .7 * rubbed * smoothstep(-.4, .5, small), 0, 1)
    brown = mixed(mixed(LEATHER, SCORCHED, .45 - .6 * soft(points, 14, 47, 4, .65)), WORN, .5 * scuff)
    brown = brown * (1 + .14 * small + .18 * hide(points, .8, 34))[:, None]
    return np.column_stack([mixed(color, brown, hides), gloss * (1 - hides) + hides * (.30 + .16 * scuff)])


def eye_paint(points, material, color, gloss):
    """The eyeballs: bloodshot yellow, a dull red iris and a black pupil, wet."""
    half = np.column_stack([np.abs(points[:, 0]), points[:, 1:]])
    ball = (material > .8) * (np.linalg.norm(half - EYE, axis=1) < 3.4)
    off = np.hypot(half[:, 0] - EYE[0] - .1, half[:, 2] - EYE[2] + .1)
    white = mixed(srgb(150, 122, 86), srgb(112, 44, 34), .5 + .8 * soft(points, .9, 51, 3))
    iris = mixed(srgb(82, 28, 18), srgb(34, 10, 8), smoothstep(.7, 1.25, off))
    white = mixed(mixed(white, iris, smoothstep(1.35, 1.2, off)), srgb(8, 4, 4), smoothstep(.55, .42, off))
    return mixed(color, white, ball), np.where(ball, .95, gloss)
