"""What the pirates and the island's men wear: Vandar's vest and trousers, the islanders' jerkin, Coyle's shirt and breeches, Basil's tunic.

See: docs/commentary/assets_redguard_visual_overhaul.md#wardrobe
"""
from functools import partial

import numpy as np

from cage_sculpt import smoothstep
from grain import soft, srgb
from wardrobe import cuts
from wardrobe.cuts import WRIST, armhole, neck_gap, sleeve_gap
from wardrobe.figure import whose
from wardrobe.tailor import LINED, belt, buckle, chosen, down_arm, dyed, edge, finished, folds, half, hemmed, lay, leather, metal, pits, sat_on, seamed, stitched

CLOTH, SECOND, WOUND, HIDE, METAL = 0.0, .25, .5, .75, 1.0
OLIVE, STRAW, BARK = srgb(92, 74, 48), srgb(136, 114, 78), srgb(42, 32, 20)
CRIMSON, ROSE, PORT = srgb(92, 20, 38), srgb(126, 52, 66), srgb(36, 7, 16)
ROYAL, SKY, INK = srgb(34, 48, 128), srgb(76, 92, 158), srgb(12, 16, 46)
SLATE, DOVE, COAL = srgb(66, 76, 92), srgb(104, 114, 126), srgb(26, 30, 38)
KNIT, PALE, DUSK = srgb(56, 82, 108), srgb(96, 120, 138), srgb(22, 34, 48)
LINEN, CHALK, GRAY = srgb(196, 192, 180), srgb(222, 219, 208), srgb(118, 112, 100)
GRASS, LEAF, SHADE = srgb(38, 98, 46), srgb(84, 134, 74), srgb(14, 38, 18)
SCARLET, CORAL, BLOOD = srgb(150, 28, 24), srgb(180, 72, 58), srgb(58, 8, 8)
SADDLE, GOLD, COCOA = srgb(112, 56, 28), srgb(196, 146, 58), srgb(58, 38, 26)


def vest(brush):
    """Vandar's open vest of worn suede."""
    points = brush.points
    x, y, z = points.T
    gape = np.where(y > 0, 5.6 - .035 * np.clip(z - 88, 0, 20) - np.abs(x) + .3 * soft(points, 8, 501, 2), -9)
    inside = np.maximum.reduce([armhole(points), gape, 72.0 + .4 * soft(points, 9, 502, 2) - z, neck_gap(points, 110.4, 2.4)])
    cuts.coat(brush, inside, 503, ease=1.5, material=CLOTH, hollow=LINED)


def vest_paint(points, _material):
    """(red, green, blue, gloss) of the suede, rubbed pale in patches."""
    out = leather(dyed_place(points), OLIVE, 510, .9 * np.clip(.2 + soft(points, 4.5, 511, 4, .65), 0, 1))
    return finished(out * (1 - .5 * pits(points, (1, 0, .25), 3.6, 17, 503))[:, None], .14)


def dyed_place(points):
    """`points` a little warped, for a hide's mottling to run unevenly."""
    return points + .8 * np.column_stack([soft(points, 5, 512 + k, 2) for k in range(3)])


def legs(brush, low, seed, blouse, tuck=0.0):
    """Trousers down to `low`."""
    cuts.trousers(brush, low, seed, blouse=blouse, tuck=tuck, material=CLOTH)


def wound(brush, seed):
    """A sash on the trousers' waist."""
    cuts.sash(brush, 76.0, 5.6, seed + 10, ease=1.7, material=WOUND)


def legs_paint(points, material, colors, seed, sash=None):
    """(red, green, blue, gloss) of trousers in `colors` (dye, faded, in its folds) and of the `sash` in its own."""
    cloth = dyed(points, *colors, cuts.trouser_pits(points, seed) + .2 * smoothstep(38, 28, points[:, 2]), seed + 20, .10)
    rows = [(CLOTH, finished(cloth, .10))]
    if sash:
        rows.append((WOUND, finished(dyed(points, *sash, pits(points, (.1, 0, 1), 1.1, 9, seed + 11, 1.6), seed + 25, .10), .14)))
    return chosen(material, *rows)


def jerkin_sleeves(brush):
    """The knitted shirt under the islanders' jerkin: long sleeves with turned linen cuffs."""
    points = brush.points
    inside = np.maximum.reduce([np.where(np.abs(points[:, 0]) < 18.5, 74 - points[:, 2], -9), sleeve_gap(points, WRIST + .5), neck_gap(points, 111.6, 2.4)])
    cuts.shirt(brush, inside, WRIST + .5, 520, full=.7, tight=23.0, under=np.full(len(points), -3.0), low=74, material=SECOND)


def jerkin(brush):
    """The islanders' long leather jerkin, belted, quilted by wear, split at the sides."""
    points = brush.points
    x, y, z = points.T
    split = np.where((z < 66) & (np.abs(x) > 8), .35 + .02 * (66 - z) - np.abs(y + .8), -9)
    inside = np.maximum.reduce([armhole(points), 58.6 + .5 * soft(points, 11, 530, 2) - z, split, neck_gap(points, 110.8, 2.2)])
    drawn = np.exp(-((z - 75.8) / 3.4) ** 2)
    creases = folds(points, (1, 0, .1), 2.6, 9, .55, 531) * (.25 + 1.2 * np.exp(-((z - 75) / 7) ** 2)) + folds(points, (.3, 0, 1), 3.2, 12, .40, 532)
    seams = seamed(np.abs(x) - 7.5 - .03 * (z - 90), .10) + seamed(y + .8, .12) * (np.abs(x) > 10)
    rim = .20 * smoothstep(-1.2, -1.0, inside) + stitched(inside + .85, x + z)
    skin = cuts.gowned(points, .03, 2.4)
    lay(brush, inside, cuts.over_hips(points, 2.3 - .35 * drawn + creases) + seams + rim + .04 * soft(points, .6, 533, 2), thick=.55, material=CLOTH, skin=skin,
        wall=cuts.side_wall(points))


def broad_belt(brush):
    """A broad belt with a square brass buckle."""
    points = brush.points
    belt(brush, points[:, 2] - 75.8, 2.9, 3.7, material=HIDE, skin=cuts.hung(points, .03))
    buckle(brush, cuts.on_robe((0, 75.8), 4.1, spread=.03, laid=cuts.hung), (4.0, 3.7), material=METAL, bar=.42)


def jerkin_paint(points, material):
    """(red, green, blue, gloss) of the jerkin, the knitted sleeves, their cuffs, the belt and its brass."""
    hide = leather(dyed_place(points), OLIVE, 540, .8 * np.clip(.15 + soft(points, 6, 541, 4, .6), 0, 1)) * (1 - .55 * pits(points, (.3, 0, 1), 3.2, 12, 532))[:, None]
    knit = dyed(points, KNIT, PALE, DUSK, .5 * pits(half(points), (.42, 0, -.90), 2.6, 7.5, 520), 542, .22)
    cuff = smoothstep(WRIST - 1.4, WRIST - 1.2, down_arm(points)[0])[:, None]
    knit = knit * (1 - cuff) + dyed(points, LINEN, CHALK, GRAY, 0, 543) * cuff
    return chosen(material, (CLOTH, finished(hide, .18)), (SECOND, finished(knit, .06)),
                  (HIDE, finished(leather(points, SADDLE, 544, .4), .36)), (METAL, finished(metal(points, GOLD, 545), .85)))


def island_trousers(brush):
    """The islanders' dark trousers, turned up in tan cuffs over the boots."""
    cuts.trousers(brush, 29.0, 550, material=CLOTH)
    points = brush.points
    z = points[:, 2]
    cuff = np.maximum(z - 33.8 - .3 * soft(points, 4, 551, 2), 28.6 - z)
    lay(brush, cuff, 2.45 + .15 * smoothstep(29, 33, z) + folds(half(points), (1, 0, .2), 2.4, 6, .15, 552), thick=.5, soften=2.0, material=SECOND)


def island_paint(points, material):
    """(red, green, blue, gloss) of the trousers and their cuffs."""
    rows = legs_paint(points, np.zeros(len(points)), (SLATE, DOVE, COAL), 550)
    return chosen(material, (CLOTH, rows), (SECOND, finished(dyed(points, OLIVE, STRAW, BARK, .2, 560, .12), .10)))


def singlet(brush):
    """Coyle's white shirt without sleeves, open at the breast in a V, tucked in."""
    points = brush.points
    x, y, z = points.T
    breast = np.where(y > 2, .42 * (z - 98) - np.abs(x + .2 * soft(points, 5, 570, 2)), -9)
    inside = np.maximum.reduce([armhole(points), 73.2 - z, breast, neck_gap(points, 110.0, 2.2)])
    body = folds(points, (1, 0, .12), 3.0, 17, .50, 571) * smoothstep(112, 90, z) + folds(points, (.2, 0, 1), 2.6, 8, .5, 572) * (.4 * smoothstep(92, 80, z))
    room = .25 + .75 * smoothstep(78.5, 86, z)
    lay(brush, inside, (room + body * smoothstep(78, 84, z)) * cuts.snug(points) + hemmed(inside, .8) + .03 * soft(points, .8, 573, 2), material=CLOTH,
        wall=cuts.side_wall(points, closer=.9 * whose()))


def singlet_paint(points, _material):
    """(red, green, blue, gloss) of the white shirt."""
    return finished(dyed(points, LINEN, CHALK, GRAY, .5 * pits(points, (1, 0, .12), 3.0, 17, 571), 580, .07), .10)


def tunic(brush):
    """Basil's tunic: short sleeves, laced down the front, belted, its skirt split before."""
    points = brush.points
    x, y, z = points.T
    place, gap = down_arm(points)
    arm = cuts.upper_arm(points)
    split = np.where((z < 72) & (y > 0), .25 + .075 * (72 - z) - np.abs(x), -9)
    inside = np.maximum.reduce([sleeve_gap(points, 10.5), 56.0 + .5 * soft(points, 11, 600, 2) - z, split, neck_gap(points, 111.0, 2.4)])
    creases = folds(points, (1, 0, .12), 2.8, 13, .55, 601) * (.35 + smoothstep(80, 66, z)) + folds(half(points), (.42, 0, -.9), 2.6, 9, .45, 602) * arm
    creases += folds(points, (.3, 0, 1), 3.0, 10, .45, 603) * np.exp(-((z - 82) / 6) ** 2)
    front = seamed(x, .16, .22) * (y > 0) + seamed(np.abs(x) - 9 - .04 * (z - 90), .08) * (y < 0)
    rim = .18 * smoothstep(-1.2, -1.0, inside) + stitched(inside + .9, x + z + place)
    skin = cuts.gowned(points)
    lay(brush, inside, cuts.over_hips(points, 1.7 + .5 * arm + creases) + front + rim + .04 * soft(points, .7, 604, 2), thick=.5, material=CLOTH, skin=skin,
        wall=cuts.side_wall(points, 10.5))


def lacing(brush):
    """The cord that closes the tunic's breast."""
    for high in np.arange(82.0, 103.0, 3.0):
        ends = [sat_on((sign * 1.5, at), 2.15, soften=2.0) for sign, at in ((-1, high), (1, high + 1.6), (1, high), (-1, high + 1.6))]
        for start, end in (ends[:2], ends[2:]):
            brush.tube((start, (start + end) / 2 + (0, .14, 0), end), .20, k=.06, smooth=False, material=HIDE)


def scarf(brush):
    """A red scarf round the neck and the shoulders, its two ends drawn through brass rings, on his right breast and behind."""
    points = brush.points
    x, y, z = points.T
    drop = 104.6 - 3.4 * np.clip(1 - np.abs(x - np.where(y > 0, 4.6, -3.0)) / 9, 0, 1) + .55 * np.clip(np.abs(x) - 5, 0, 12)
    inside = np.maximum.reduce([drop - z, neck_gap(points, 111.9, 2.8), np.abs(x) - 17.0])
    ring = np.hypot(x, y + 2) + 1.3 * (112 - z)
    turns = .35 * np.cos(ring * 2 * np.pi / 5.2 + 2.2 * soft(points, 7, 610, 2)) + folds(points, (.4, .4, 1), 2.8, 12, .5, 611)
    lay(brush, inside, 3.35 + turns + .2 * smoothstep(-.9, -.5, inside), thick=.7, soften=2.4, material=WOUND)
    for across, high, behind in ((4.6, 101.4, False), (-3.0, 101.4, True)):
        spot = sat_on((across, high), 3.9, soften=2.4, behind=behind)
        tip = sat_on((across + .5, high - 6.6), 2.9, soften=2.4, behind=behind)
        brush.tube((spot, (spot + tip) / 2, tip), (.95, 1.5, .9), k=.35, material=WOUND)
        brush.tube((spot + (0, 0, -.2), spot + (0, 0, -1.3)), 1.25, k=.06, smooth=False, material=METAL)


def round_belt(brush):
    """Basil's belt with its round, worked brass buckle and brass rivets."""
    points = brush.points
    belt(brush, points[:, 2] - 75.8, 2.4, 3.7, material=HIDE, skin=cuts.hung(points))
    spot = cuts.on_robe((0, 75.8), 3.85, spread=.05, laid=cuts.hung)
    brush.ball(spot, (1.9, .45, 1.9), k=.1, material=METAL)
    rim = [spot + (1.7 * np.cos(a), .25, 1.7 * np.sin(a)) for a in np.linspace(0, 2 * np.pi, 17)[:-1]]
    brush.tube(rim, .26, k=.06, closed=True, material=METAL)
    for turn in np.arange(0, 2 * np.pi, np.pi / 3):
        brush.ball(spot + (.85 * np.cos(turn), .42, .85 * np.sin(turn)), .36, k=.06, material=METAL)
    for across in (-11, -7.4, -4, 4, 7.4, 11):
        for behind in (False, True):
            brush.ball(cuts.on_robe((across, 75.8), 3.95, behind, .05, cuts.hung), (.45, .35, .45), k=.06, material=METAL)


def tunic_paint(points, material):
    """(red, green, blue, gloss) of the tunic, the scarf, the leather and the brass."""
    wool = dyed(points, SLATE, DOVE, COAL, .7 * pits(points, (1, 0, .12), 2.8, 13, 601), 620, .14)
    silk = dyed(points, SCARLET, CORAL, BLOOD, .7 * pits(points, (.4, .4, 1), 1.8, 10, 611), 621, .08)
    return chosen(material, (CLOTH, finished(wool, .08)), (WOUND, finished(silk, .18)), (HIDE, finished(leather(points, SADDLE, 622, .4), .36)),
                  (METAL, finished(metal(points, GOLD, 623), .85)))


def thigh_boots(brush):
    """Boots of soft leather to the middle of the thigh, wide at the top and creased at the knee."""
    points = brush.points
    z = points[:, 2]
    inside = np.maximum(z - 51.0 - .10 * points[:, 1], np.where(z > 60, 9.0, -99))
    knee = folds(half(points), (.2, .2, 1), 2.4, 14, .32, 630) * np.exp(-((z - 34) / 6) ** 2)
    top = 1.75 * smoothstep(9, 27, z) + edge(inside, 4.6, .16, -.12)
    cuts.boots(brush, inside, 631, ease=1.3, slack=0, high=49, lift=knee + top, material=HIDE, sole_material=CLOTH, wall=1.0 - np.abs(points[:, 0]))


def boots_paint(points, material):
    """(red, green, blue, gloss) of the thigh boots and their soles."""
    z = points[:, 2]
    worn = np.clip(.25 + .5 * soft(points, 4, 640, 3) + .5 * np.exp(-((z - 34) / 5) ** 2), 0, 1)
    dust = (.4 * smoothstep(9, 0, z + 3 * soft(points, 3, 641, 3)))[:, None]
    hide = leather(points, SADDLE, 642, .7 * worn) * (1 - dust) + srgb(108, 90, 68) * dust
    return chosen(material, (HIDE, finished(hide, .34)), (CLOTH, finished(leather(points, COCOA, 643, .3), .2)))


ISLAND_JERKIN = (jerkin_sleeves, jerkin, broad_belt)
TUNIC = (tunic, lacing, round_belt, scarf)
VEST, SINGLET, ISLAND_LEGS, THIGH_BOOTS = (vest,), (singlet,), (island_trousers,), (thigh_boots,)
VANDAR_LEGS = partial(legs, low=28.4, seed=650, blouse=0, tuck=36), partial(wound, seed=650)
COYLE_LEGS = partial(legs, low=30.0, seed=680, blouse=0, tuck=35), partial(wound, seed=680)
BASIL_LEGS = (partial(legs, low=30.0, seed=710, blouse=0, tuck=50),)
vandar_paint = partial(legs_paint, colors=(CRIMSON, ROSE, PORT), seed=650, sash=(ROYAL, SKY, INK))
coyle_paint = partial(legs_paint, colors=(OLIVE, STRAW, BARK), seed=680, sash=(GRASS, LEAF, SHADE))
basil_paint = partial(legs_paint, colors=(CRIMSON, ROSE, PORT), seed=710)
