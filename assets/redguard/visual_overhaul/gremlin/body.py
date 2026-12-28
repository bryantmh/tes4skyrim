"""The gremlin below the neck: a pot belly and heavy rump on thin legs, tiny arms, huge clawed feet, and the short crimson vest.

It is drawn where his skeleton holds it at a person's height, looking to +y with the ground at 0.
See: docs/commentary/assets_redguard_visual_overhaul.md#gremlin
"""
import numpy as np

from cage_sculpt import smoothstep
from grain import cells, crease, hide, mixed, soft, srgb
from gremlin.head import DEEP, FLUSH, PALE, SPOT, TAN
from remains.build import bare

#: The trunk by height: (z, middle y, half width, reach ahead of the middle, reach behind it).
TRUNK = ((60, -4, 9, 5, 7), (65, -4, 17, 9, 13), (70, -4, 22.5, 13, 17.5), (76, -4, 25, 17, 18.5), (84, -3, 23.6, 18.4, 16), (92, -2.5, 19.8, 15.4, 12.6), (100, -2.4, 16.0, 11.4, 10.4),
         (108, -2.6, 13.0, 8.8, 9.2), (116, -2.9, 11.0, 7.6, 8.4), (123, -3.2, 9.4, 6.8, 7.6), (129, -3.4, 7.0, 5.8, 6.6), (134, -3.6, 4.6, 4.6, 5.0), (138, -3.6, 1, 1, 1))
#: What stands out of the trunk under the vest, one side: shoulder, breast and shoulder blade, as (middle, radii).
BUMPS = (((9.0, -.6, 124.2), (3.4, 3.4, 3.6)), ((5.0, 3.2, 115.6), (4.6, 1.9, 4.4)), ((5.6, -11.2, 113), (2.6, 1.6, 7.0)))
#: One arm: shoulder, elbow, wrist; and its fingers, thumb first, from knuckle to tip.
ARM = ((9.0, .2, 124.6), (13.4, .4, 117.6), (16.2, .8, 110.9), (18.8, 3.6, 105.6), (20.4, 5.4, 101.8))
FINGERS = (((20.0, 7.0, 100.6), (19.4, 8.9, 99.2), (19.0, 10.2, 97.6)), ((21.6, 7.6, 98.8), (21.8, 8.8, 96.6), (21.3, 9.7, 94.6)),
           ((22.2, 6.3, 98.4), (22.6, 7.2, 95.9), (22.0, 8.0, 93.7)), ((22.2, 4.8, 98.6), (22.6, 5.4, 96.4), (22.0, 6.2, 94.6)))
#: The middle line of a foot's three toes, from the ball of the foot to the root of the claw, and the claws' tips.
TOES = (((26.5, 13.5, 5.2), (32.0, 21.5, 5.6), (36.4, 28.0, 3.7)), ((30.5, 10.5, 5.2), (38.0, 17.6, 5.8), (43.8, 23.6, 3.7)), ((32.0, 5.6, 4.8), (40.0, 10.6, 5.0), (46.4, 15.2, 3.4)))
CLAWS = ((39.6, 33.4, .8), (48.4, 28.4, .8), (51.6, 18.6, .8))
#: Folds of the skin, one side: (line, depth, width).
FOLDS = (
    (((0, -20.6, 82), (.2, -22.0, 74), (.4, -17.4, 65.6)), 1.5, 1.0), (((2.4, -17.2, 65.0), (9, -18.0, 63.4), (16, -13.0, 64.8), (20, -6.5, 67.4)), 1.0, .8),
    (((0, 12.0, 67.6), (8, 11.0, 66.8), (16, 6.8, 67.2), (21, -.5, 69.4)), .9, .8), (((13, 9.4, 95.4), (17.4, 3.6, 94.4), (19.4, -4, 94.6)), .6, .6), (((0, 15.4, 90.6), (6, 14.4, 90.2), (12, 10.6, 91.2)), .45, .6),
    (((8, 4.4, 38.2), (12.4, 3.6, 38.0), (15, 0, 38.6)), .4, .4), (((8.4, 4.8, 31.0), (12.0, 4.2, 30.8), (14, 1.4, 31.4)), .4, .4), (((9, -4.6, 33.2), (12.0, -5.2, 33), (14.6, -3.4, 33.4)), .5, .4),
    (((10.6, .6, 9.6), (14.0, .8, 9.8), (16.6, -2.2, 9.4)), .45, .4), (((12.4, 3.4, 8.6), (16.4, 3.0, 8.8), (18.8, -.6, 7.6)), .4, .4),
)
#: Horn: its root and its worn tip; the soles' dirt.
HORN, TIP, MUD = srgb(116, 92, 58), srgb(40, 30, 22), srgb(58, 42, 30)
#: The vest: its crimson, faded, in the shade, and where it is dirty.
CRIMSON, FADED, SHADE, GRIME = srgb(136, 14, 40), srgb(160, 52, 62), srgb(54, 5, 18), srgb(66, 30, 26)


def trunk(points):
    """The distance from the bare trunk, before belly, rump and folds."""
    x, y, z = points.T
    table = np.array(TRUNK, float)
    middle, wide, ahead, behind = (np.interp(z, table[:, 0], table[:, k]) for k in range(1, 5))
    deep = np.where(y > middle, ahead, behind)
    share = (np.abs(x / wide) ** 2.2 + np.abs((y - middle) / deep) ** 2.2) ** (1 / 2.2)
    reach = np.hypot(x, y - middle) / np.maximum(share, 1e-3)
    flat = np.where(share > 1e-3, (share - 1) * reach, -deep)
    return np.maximum(flat, np.maximum(60 - z, z - 138)) * .8


def torso(brush):
    """The trunk with its hanging belly, navel, collarbones, shoulder blades and heavy rump."""
    bare(brush)
    half = brush.fold(0)
    near = np.flatnonzero((brush.points[:, 2] > 40) & (brush.points[:, 2] < 152))
    if len(near):
        brush.clay.blend(near, (trunk(brush.points[near].astype(float)) * brush.size).astype(np.float32), 1.0 * brush.size)
    brush.ball((0, 5.4, 80.6), (17.4, 12.6, 12.6), k=5)
    half.ball((9.8, -13.2, 74.0), (10.8, 10.2, 11.0), k=3.0)
    brush.ball((0, 18.8, 78.8), (1.5, 2.2, 1.0), k=1.5, carve=True)
    half.tube(((1.4, 4.2, 126.2), (5.0, 3.0, 127.2), (9.0, .4, 127.0)), (.7, .8, .7), k=1.4)
    for middle, radii in BUMPS[1:]:
        half.ball(middle, radii, k=3.0)


def arms(brush):
    """Arms no thicker than sticks, with knobby elbows and hands too small for a man's tools."""
    half = brush.fold(0)
    half.ball(*BUMPS[0], k=2.6)
    half.tube(ARM, (2.9, 2.5, 2.2, 2.2, 1.55), k=1.6)
    half.ball((16.6, .2, 110.8), (2.3, 2.5, 2.3), k=1.2)
    half.ball((21.2, 6.3, 99.8), (1.7, 2.5, 2.4), k=1.2)
    for line in FINGERS:
        path = np.array(line)
        half.tube(path, (.92, .82, .58), k=.45)
        for joint in path[:2]:
            half.ball(joint, (.98, .98, .92), k=.35)
        way = (path[2] - path[1]) / np.linalg.norm(path[2] - path[1])
        half.tube((path[2] - .1 * way + (.2, .25, 0), path[2] + .9 * way + (.15, .2, 0), path[2] + 1.9 * way), (.48, .40, .10), k=.10, smooth=False, material=1.0)


def legs(brush):
    """Thighs that taper fast to knobbed knees, and shins that are all bone and sinew."""
    half = brush.fold(0)
    half.tube(((13.4, -2.6, 72), (13.0, -1.2, 60), (11.8, -.4, 47), (10.8, -.6, 36.5)), (11.2, 8.8, 6.0, 4.4), k=4.0)
    half.ball((10.9, 1.4, 34.2), (4.3, 4.0, 4.6), k=2.4)
    half.tube(((10.6, -2.0, 33), (11.6, -4.6, 24), (12.4, -5.8, 15), (12.7, -6.0, 7.5)), (4.0, 3.9, 2.8, 2.9), k=2.0)
    half.ball((11.6, -6.4, 24.6), (2.9, 2.6, 5.4), k=2.0)
    half.tube(((12.6, -8.4, 17), (12.4, -10.0, 11), (11.8, -11.6, 5.6)), (.9, 1.1, 1.7), k=1.4)
    half.ball((9.7, -5.2, 9.0), (1.3, 1.5, 1.5), k=1.0)
    half.ball((15.6, -5.6, 8.2), (1.3, 1.5, 1.5), k=1.0)


def feet(brush):
    """Long flat splayed feet with three thick toes, each with a blunt horn claw, standing on flat soles."""
    half = brush.fold(0)
    half.ball((12.0, -9.0, 4.4), (5.6, 6.2, 5.2), k=2.0)
    half.tube(((12.8, -6.0, 4.8), (18.0, 1.4, 5.0), (24.4, 7.4, 4.8), (29.4, 11.4, 4.4)), (5.2, 5.8, 6.6, 6.4), k=2.6)
    for toe, claw in zip(TOES, CLAWS):
        line = np.array(toe)
        half.tube(line, (3.8, 4.1, 3.2), k=1.5)
        half.ball(line[1] + (0, 0, .8), (3.9, 3.9, 3.5), k=1.3)
        half.ball(line[2], (3.3, 3.3, 2.9), k=1.0)
        way = np.array(claw) - line[2]
        half.tube((line[2] + (0, 0, 1.0), line[2] + .55 * way + (0, 0, 1.5), claw), (2.0, 1.55, .35), k=.25, material=1.0)
        half.tube(((14.5, -3.6, 10.2), (20, 4.4, 9.8), line[0] + (0, 0, 3.4)), (.7, .75, .6), k=1.2)
    brush.cut(.1 - brush.points[:, 2], k=.8)


def bending(spots):
    """Places with their sides folded together and a little unevenness, for lines drawn on one side."""
    half = np.column_stack([np.abs(spots[:, 0]), spots[:, 1:]]).astype(float)
    return half + .35 * np.column_stack([soft(spots, 6, 61 + k, 2) for k in range(3)])


def skin(brush):
    """Folds, leathery plates that widen on the trunk and feet, warts and wrinkled toes."""
    near = np.flatnonzero(np.abs(brush.clay.dist) < 2.6 * brush.size)
    if not len(near):
        return
    spots = brush.points[near].astype(float)
    high = spots[:, 2]
    lift = sum(crease(bending(spots), line, deep, wide) for line, deep, wide in FOLDS)
    big = smoothstep(45, 70, high) * smoothstep(118, 100, high) + smoothstep(14, 6, high)
    lift += .20 * big * hide(spots, 2.3, 64) + .12 * hide(spots, 1.2, 65) + .04 * soft(spots, .45, 66, 2) + .30 * soft(spots, 5, 67, 3) * big
    warts, _ = cells(spots, 5.2, 68)
    lift += .7 * smoothstep(.20, .05, warts) * smoothstep(.2, .55, soft(spots, 15, 69, 2))
    wrinkle = np.abs(np.sin(spots[:, 0] * .9 + spots[:, 1] * 1.1 + 1.2 * soft(spots, 4, 70, 2)))
    lift -= .25 * smoothstep(12, 7, high) * smoothstep(.25, .05, wrinkle) * (high > 3)
    brush.clay.dist[near] -= (lift * (brush.clay.material[near] < .5) * brush.size).astype(np.float32)


def paint(points, material):
    """(red, green, blue, gloss) of his skin, paler on the belly, and the horn of his nails and claws."""
    small, wide = soft(points, 1.5, 71, 3, .6), soft(points, 9, 72, 4, .6)
    x, y, z = np.abs(points[:, 0]), points[:, 1], points[:, 2]
    belly = smoothstep(2, 14, y) * smoothstep(64, 74, z) * smoothstep(120, 96, z)
    color = mixed(TAN, PALE, .22 + .7 * soft(points, 14, 73, 3) + .65 * belly)
    knee = smoothstep(5.5, 3.0, np.linalg.norm(np.column_stack([x - 10.9, y - 3.6, z - 34.4]), axis=1))
    color = mixed(color, FLUSH, .7 * np.maximum.reduce([smoothstep(.05, .8, wide), .8 * knee, .75 * smoothstep(12, 3, z)]))
    folds = sum(np.clip(-crease(bending(points), line, deep, line_wide) / deep, 0, 1) for line, deep, line_wide in FOLDS)
    navel = smoothstep(2.6, .8, np.linalg.norm(np.column_stack([x, .5 * (y - 17.6), z - 78.8]), axis=1))
    color = mixed(color, DEEP, np.clip(np.maximum(folds, navel), 0, 1) * .75)
    spots, _ = cells(points, 3.4, 74)
    color = mixed(color, SPOT, .65 * smoothstep(.30, .12, spots) * smoothstep(0, .5, soft(points, 12, 75, 2)))
    color = mixed(color, MUD, .8 * smoothstep(4.5, .6, z + 1.6 * wide))
    color = color * (1 + .17 * small + .10 * hide(points, 1.2, 65))[:, None]
    along = np.where(z < 20, smoothstep(4.4, 1.2, z + .6 * small), smoothstep(95.2, 92.6, z))
    horn = mixed(HORN, TIP, along + .25 * wide) * (1 + .25 * small)[:, None]
    nail = smoothstep(.45, .6, material)
    return np.column_stack([mixed(color, horn, nail), .32 + .10 * small + .18 * nail])


def vest_edges(points):
    """How far inside the vest's edges each place lies: its open front, its hem of worn scallops, armholes and neck."""
    x, y, z = np.abs(points[:, 0]), points[:, 1], points[:, 2]
    turn = np.arctan2(points[:, 0], -(y + 3))
    hem = 95.4 + 1.5 * np.abs(np.sin(3.5 * turn + .4)) + .9 * soft(points, 5, 81, 2)
    opening = np.interp(z, (92, 100, 112, 124, 130), (9.2, 8.0, 6.2, 5.0, 4.6)) + .35 * soft(points, 7, 82, 2)
    front = np.where(y > -1, x - opening, 9.0)
    hole = (np.linalg.norm((np.column_stack([x, y, z]) - (14.8, .2, 120.6)) / (6.4, 5.0, 7.2), axis=1) - 1) * 5.2
    neck = np.where(y > -3, 129.5, 131.6) - z
    return np.minimum.reduce([z - hem, front, hole, neck])


def under_vest(points):
    """The distance from what the vest lies on: the trunk with its shoulders, breast and shoulder blades."""
    half, out = np.column_stack([np.abs(points[:, 0]), points[:, 1:]]), trunk(points) / .8
    for middle, radii in BUMPS:
        gap = (np.linalg.norm((half - middle) / radii, axis=1) - 1) * min(radii)
        near = np.clip(.5 + (out - gap) / 6, 0, 1)
        out = out * (1 - near) + gap * near - 3 * near * (1 - near)
    return out


def vest_lift(points):
    """The hang of the cloth over the skin: folds from the shoulders, loose toward the hem."""
    turn = np.arctan2(points[:, 0], points[:, 1] + 3)
    low = smoothstep(122, 98, points[:, 2])
    pleat = np.sin(8.5 * turn + 1.1 * soft(points, 14, 83, 2) + .05 * points[:, 2])
    return 1.0 + low * (.85 + .75 * np.clip(pleat, -.4, 1)) + .30 * soft(points, 5, 84, 3)


def vest(brush):
    """A short sleeveless vest of heavy cloth, open down the front, frayed where it has worn."""
    bare(brush)
    near = np.flatnonzero((brush.points[:, 2] > 88) & (brush.points[:, 2] < 136) & (np.abs(brush.points[:, 0]) < 30))
    if not len(near):
        return
    spots = brush.points[near].astype(float)
    out, edge = under_vest(spots) - vest_lift(spots), vest_edges(spots)
    thick = .42 + .18 * np.exp(-((edge - .7) / .5) ** 2)
    shape = np.hypot(np.maximum(.42 - edge, 0), out) - thick
    turn = np.arctan2(spots[:, 0], spots[:, 1] + 3)
    shape -= .05 * np.sin(spots[:, 2] * 7.2) * np.sin(turn * 62) + .05 * soft(spots, .5, 85, 2)
    brush.clay.blend(near, (shape * .85 * brush.size).astype(np.float32), .1 * brush.size)


def vest_paint(points, _material):
    """(red, green, blue, gloss) of the crimson cloth: faded on its folds, dark and dirty toward its edges."""
    small, wide = soft(points, 1.2, 86, 3, .6), soft(points, 7, 87, 4, .6)
    lift, edge = vest_lift(points), vest_edges(points)
    color = mixed(CRIMSON, FADED, .22 + .35 * np.clip(lift - 1.7, 0, 1) + .5 * np.clip(wide, 0, 1))
    color = mixed(color, SHADE, np.maximum(.65 * smoothstep(1.5, .2, edge + .3 * small), .5 * smoothstep(1.5, .9, lift)))
    color = mixed(color, SHADE, .55 * (under_vest(points) < lift - .2))
    color = mixed(color, GRIME, .6 * smoothstep(.15, .8, -wide + .5 * smoothstep(104, 96, points[:, 2])))
    thread = 1 + .10 * np.sin(points[:, 2] * 7.2) + .16 * small
    return np.column_stack([color * thread[:, None], .16 + .05 * small])
