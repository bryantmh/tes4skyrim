"""What the poor and the captive wear: Dreekius's apron, Joto's trousers, the prisoner's rags and irons, Clavicus Vile's child's clothes.

See: docs/commentary/assets_redguard_visual_overhaul.md#wardrobe
"""
from functools import partial

import numpy as np

from cage_sculpt import smoothstep
from grain import soft, srgb
from wardrobe import cuts
from wardrobe.cuts import armhole, neck_gap, robe_pits, trouser_pits
from wardrobe.figure import beside, whose
from wardrobe.tailor import LINED, clothed, folds, half, hemmed, lay, limb, sat_on, stitched
from wardrobe.townsfolk import CLOTH, HIDE, METAL, RUST, SECOND, WOUND, brass, cloth, hide

BUTCHER = srgb(138, 104, 82), srgb(168, 138, 114), srgb(74, 48, 36)
NIGHT = srgb(40, 48, 92), srgb(78, 86, 124), srgb(14, 18, 40)
SACKING = srgb(134, 108, 78), srgb(164, 142, 110), srgb(66, 48, 32)
GRIME = srgb(104, 102, 98), srgb(138, 134, 126), srgb(46, 44, 42)
MOUSE = srgb(110, 92, 76), srgb(142, 126, 108), srgb(52, 42, 34)
BANDAGE = srgb(168, 164, 152), srgb(192, 188, 176), srgb(96, 86, 74)
IRON, BLOOD = srgb(92, 90, 88), srgb(96, 14, 10)
#: The height of the leg irons' middle.
IRONS_HIGH = 8.4


def torn(points, low, seed, deep=2.6):
    """The height of a ragged edge about `low`: threads and tears of different lengths."""
    side = half(points)
    turn = np.column_stack([side[:, 0], side[:, 1], np.zeros(len(points))])
    return low + deep * np.abs(soft(turn, 3.2, seed, 2)) - .9 * np.abs(soft(turn, .8, seed + 1, 1)) + .5 * deep * np.clip(soft(turn, 7, seed + 2, 1), 0, 1)


def hole(points, spot, size, seed):
    """How far inside a torn hole about `spot` (as half(points) are) places are."""
    off = (half(points) - spot) / size
    return size[2] * (1 - np.linalg.norm(off, axis=1)) + .5 * soft(points, 1.1, seed, 3)


def apron(brush):
    """Dreekius's hide apron over his trousers, tied behind, with a flapped pouch on his right hip."""
    points = brush.points
    x, y, z = points.T
    skin = cuts.gowned(points, .09)
    behind = np.where(y < 0, 7.4 + .02 * (76 - z) - np.abs(x), -9)
    inside = np.maximum.reduce([34.0 + .8 * soft(points, 7, 1301, 3) - z, z - 77.4, behind, cuts.off_arms(points)])
    hang = folds(points, (1, .5, .05), 5.0, 30, .8, 1302) * smoothstep(64, 46, z)
    lay(brush, inside, 1.9 + hang + hemmed(inside, .9) + .06 * soft(points, 1.0, 1303, 3), thick=.55, material=CLOTH, skin=skin, hollow=LINED)
    band = np.maximum(np.abs(z - 77.0) - .8, np.where(np.abs(x) > 18.5, 9.0, -9))
    lay(brush, band, 2.3, thick=.6, soften=2.4, material=CLOTH, k=.1)
    knot = sat_on((0, 76.8), 2.6, soften=2.4, behind=True)
    for sign in (1, -1):
        brush.tube((knot, knot + (.8 * sign, -.8, -4), knot + (1.4 * sign, -1.4, -9)), (.6, .5, .55), k=.3, material=CLOTH)
    pouch(brush, np.array((14.4, 3.2, 70.0)))


def pouch(brush, spot):
    """A flapped leather pouch hanging at `spot` on his right side."""
    brush.slab(spot, (1.7, 3.6, 4.4), rounding=1.1, k=.2, material=HIDE)
    brush.slab(spot + (.45, 0, 2.0), (1.65, 3.8, 2.6), rounding=.9, k=.05, material=HIDE)
    brush.ball(spot + (2.2, 0, -.2), (.5, .7, .7), k=.1, material=METAL)
    for side in (-2.2, 2.2):
        brush.tube((spot + (.4, side, 3.4), spot + (-1.2, side, 7.0)), .62, k=.1, material=HIDE)


def apron_paint(points, material):
    """(red, green, blue, gloss) of the apron, stained by the butcher's trade, and the pouch."""
    rows = clothed(points, material, (cloth(CLOTH, BUTCHER, 1310, None, .16), hide(srgb(82, 42, 26), 1311), brass(1312), cloth(SECOND, MOUSE, 1314, partial(trouser_pits, seed=1305))))
    return bloodied(rows, material, .45 * smoothstep(.35, .8, soft(points, (6, 6, 9), 1313, 4, .6)) * (points[:, 1] > 0))


def bloodied(rows, material, amount):
    """The paint `rows` with old blood by `amount` on the first cloth."""
    share = (np.abs(material - CLOTH) < .12) * amount
    rows[:, :3] = rows[:, :3] * (1 - share[:, None]) + BLOOD * .7 * share[:, None]
    return rows


def ragged_legs(brush, seed, low, holes=()):
    """Worn trousers torn off about `low`, with holes in them."""
    points = brush.points
    side, z = half(points), points[:, 2]
    pieces = [torn(points, low, seed) - z, z - 79.0, np.where((np.abs(points[:, 0]) > 17.5) & (z > 60), 1.0, -9)]
    pieces += [hole(points, np.array(spot), np.array(size), seed + 6) for spot, size in holes]
    inside = np.maximum.reduce(pieces)
    creases = folds(side, (.28, .15, 1), 2.7, 9, .60, seed + 3) * (.3 + np.exp(-((z - 36) / 6.5) ** 2) + .2 * np.exp(-((z - 57) / 7) ** 2)) + folds(side, (1, .3, .1), 4.0, 20, .4, seed + 4)
    fly = stitched(points[:, 0] - 1.5, z) * (points[:, 1] > 4) * (z > 62) * (z < 75)
    loose, seat = smoothstep(46, 34, z), 2.0 * np.exp(-((z - 60) / 6) ** 2) * smoothstep(0, -4, points[:, 1])
    fork = np.exp(-((z - 60) / 6) ** 2) * smoothstep(5, 1, side[:, 0])
    lay(brush, inside, 1.05 + 1.45 * loose + creases * (1 - .5 * loose) * (1 - .3 * seat) * (1 - fork) + fly + .05 * soft(points, .6, seed + 5, 2), thick=.35, soften=1.6 + np.maximum(2.2 * fork, seat), material=CLOTH)


def cord(brush, middle=76.4):
    """A cord for a belt, knotted in front with its ends hanging."""
    cuts.girt(brush, wide=1.0, middle=middle, ease=1.7, material=WOUND)
    knot = sat_on((0, middle), 2.5, soften=2.4)
    brush.ball(knot, .85, k=.2, material=WOUND)
    for sign in (1, -1):
        brush.tube((knot, knot + (.5 * sign, .3, -2.6), knot + (1.0 * sign, .1, -6.2 + .6 * sign)), (.4, .36, .44), k=.2, material=WOUND)


def ragged_vest(brush, seed, low, gape, material=CLOTH, least=2.85):
    """An open sleeveless vest of sacking, its edges torn, at `least` so far off the hips."""
    points = brush.points
    x, y, z = points.T
    front = np.where(y > 0, gape + .02 * np.clip(z - 88, 0, 20) - np.abs(x) + .7 * soft(points, 3.0, seed, 3), -9)
    ragged = .18 * soft(points, 2.4, seed + 1, 2)
    inside = np.maximum.reduce([armhole(points) + ragged, front, torn(points, low, seed + 2, 1.8) - z, neck_gap(points, 110.4, 2.4) + ragged])
    creases = folds(points, (1, 0, .15), 3.0, 15, .6, seed + 5) + folds(points, (.3, 0, 1), 3.0, 10, .4, seed + 6) * smoothstep(92, 76, z)
    room = cuts.over_hips(points, (1.6 + .6 * np.exp(-((z - 85) / 8) ** 2) + creases) * (.45 + .55 * cuts.snug(points)), least)
    lay(brush, inside, room + .06 * soft(points, .5, seed + 7, 2), thick=.4, skin=cuts.gowned(points, 0, 1.8), material=material, hollow=LINED, wall=cuts.side_wall(points))


def bandage(brush):
    """A stained cloth bound over the prisoner's wound under the vest."""
    points = brush.points
    x, _, z = points.T
    slant = z - 85.2 - 2.6 * whose() - .10 * x
    lay(brush, np.maximum(np.abs(slant) - 6.2, np.abs(x) - cuts.side_room(z) + .8), .30 + .25 * smoothstep(-6.2, -4.0, slant) + .20 * np.abs(np.sin(slant * np.pi / 2.6)) + folds(points, (.1, 0, 1), 1.0, 8, .25, 1360), thick=.4, material=SECOND)


def prisoner_paint(points, material):
    """(red, green, blue, gloss) of the filthy vest and the bandage with its blood."""
    rows = clothed(points, material, (cloth(CLOTH, SACKING, 1370, partial(robe_pits, seed=1350)), cloth(SECOND, BANDAGE, 1371)))
    x, y, z = points.T
    gap = np.hypot((x + 1.5) / 3.4, (z - 87.8 - 2.6 * whose()) / 3.0) + .45 * soft(points, 1.6, 1372, 3)
    wound = (np.abs(material - SECOND) < .12) * (y > 0) * smoothstep(1.05, .45, gap)
    rows[:, :3] = rows[:, :3] * (1 - .85 * wound[:, None]) + BLOOD * .85 * wound[:, None]
    rows[:, :3] *= np.clip(.95 + .5 * soft(points, 8, 1373, 4, .6), .35, 1.1)[:, None]
    return rows


def prisoner_legs_paint(points, material):
    """(red, green, blue, gloss) of the gray rags, smeared with rust and dirt."""
    rows = clothed(points, material, (cloth(CLOTH, GRIME, 1380, partial(trouser_pits, seed=1330)), cloth(WOUND, SACKING, 1381)))
    smear = .55 * smoothstep(.25, .75, soft(points, (5, 5, 9), 1382, 4, .6))[:, None] * (np.abs(material - CLOTH) < .12)[:, None]
    rows[:, :3] = rows[:, :3] * (1 - smear) + srgb(108, 74, 44) * smear
    return rows


def irons(brush):
    """Leg irons: a hinged band round each ankle with its lock, and a short broken chain."""
    points = brush.points
    z = points[:, 2]
    band = np.maximum(np.abs(z - IRONS_HIGH) - 1.35, np.where(np.abs(points[:, 0]) > 24, 9.0, -9))
    lay(brush, band, 1.8 + .14 * smoothstep(-.5, -.3, band), thick=.7, soften=2.0, material=METAL)
    for sign in (1, -1):
        side = np.array((sign, 1, 1))
        brush.slab(on_ankle(270, 2.3) * side, (1.0, .7, 1.5), rounding=.25, k=.1, material=METAL)
        hinge = on_ankle(90, 1.95) * side
        brush.tube((hinge + (0, .1, 1.3), hinge + (0, .1, -1.3)), .42, k=.08, smooth=False, material=METAL)
        staple = on_ankle(180, 2.3) * side
        for link in range(3 if sign > 0 else 2):
            across = np.array((0, 1.0, 0)) if link % 2 else np.array((1.0, 0, 0))
            middle = staple + (-.25 * sign, 0, -.4 - 1.5 * link)
            ring = [middle + 1.05 * np.cos(a) * np.array((0, 0, 1)) + .60 * np.sin(a) * across for a in np.linspace(0, 2 * np.pi, 11)[:-1]]
            brush.tube(ring, .25, k=.03, closed=True, material=METAL)


def on_ankle(turn, ease):
    """The spot on his right ankle at the irons' height, `turn` degrees from his right to his front, `ease` clear of the skin."""
    knee, ankle = limb("leg")[1:]
    middle = ankle + (knee - ankle) * (IRONS_HIGH - ankle[2]) / (knee[2] - ankle[2])
    out = np.linspace(0, 9, 200)[:, None] * (np.cos(np.radians(turn)), np.sin(np.radians(turn)), 0) + middle
    return out[np.argmax(beside(out, None, 2.0) > ease)]


KNEES = (((10.6, 4.6, 38.5), (2.2, 5.0, 2.6)),)
APRON = partial(cuts.trousers, low=28.4, seed=1305, ease=.7, blouse=0, tuck=36, fly=False, material=SECOND), apron
JOTO_LEGS = partial(ragged_legs, seed=1320, low=29.0, holes=(((10.4, 4.6, 36.0), (2.4, 5.0, 2.2)),)), partial(cuts.girt, wide=1.5, clasp=(1.9, 1.6))
PRISONER_TOP = bandage, partial(ragged_vest, seed=1350, low=74.0, gape=4.4)
PRISONER_LEGS = partial(ragged_legs, seed=1330, low=27.0, holes=KNEES), cord
IRONS = (irons,)
VILE_CLOTHES = (partial(cuts.trousers, low=28.4, seed=1390, ease=1.5, blouse=0, tuck=30.5), partial(cord, middle=73.6), partial(ragged_vest, seed=1395, low=63.0, gape=3.8, material=SECOND, least=1.9))

PAINTS = {
    "apron": apron_paint,
    "joto_legs": partial(clothed, looks=(cloth(CLOTH, NIGHT, 1325, partial(trouser_pits, seed=1320)), hide(srgb(36, 30, 28), 1326), brass(1327, srgb(168, 168, 166)))),
    "prisoner_top": prisoner_paint,
    "prisoner_legs": prisoner_legs_paint,
    "irons": partial(clothed, looks=((METAL, "metal", IRON, .5, 1385, None),)),
    "vile": partial(clothed, looks=(cloth(CLOTH, RUST, 1391, partial(trouser_pits, seed=1390)), cloth(WOUND, SACKING, 1392), cloth(SECOND, MOUSE, 1396, partial(robe_pits, seed=1395)))),
}
