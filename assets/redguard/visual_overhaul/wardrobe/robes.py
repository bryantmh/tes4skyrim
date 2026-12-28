"""What the rich, the learned and the pious wear: Richton, Saban, Jaganvir, J'ffer, Gerrick, Nidal, Voa and Erasmo.

See: docs/commentary/assets_redguard_visual_overhaul.md#wardrobe
"""
from functools import partial

import numpy as np

from cage_sculpt import smoothstep
from grain import soft, srgb
from wardrobe import cuts
from wardrobe.cuts import WRIST, around, neck_gap, robe_pits, shirt_pits, upper_arm
from wardrobe.figure import beside, whose
from wardrobe.tailor import LINED, clothed, cornered, down_arm, folds, half, hemmed, joined, lay, pits, rounded, sat_on, stitched
from wardrobe.townsfolk import CLARET, CLOTH, GOLD, HIDE, METAL, NAVY, SACK, SECOND, SLATE, WOUND, boot_paint, brass, cloth, hide, trouser_paint

BLUE = srgb(26, 34, 96), srgb(54, 66, 128), srgb(10, 13, 40)
GREEN = srgb(32, 84, 38), srgb(74, 118, 62), srgb(12, 32, 16)
TEAL = srgb(40, 92, 88), srgb(80, 126, 118), srgb(16, 40, 40)
PALE = srgb(112, 146, 146), srgb(158, 180, 176), srgb(48, 68, 70)
WHITE = srgb(196, 192, 180), srgb(222, 219, 208), srgb(118, 112, 100)
ASH = srgb(118, 116, 112), srgb(152, 150, 146), srgb(58, 56, 54)
SEA = srgb(38, 104, 130), srgb(78, 136, 154), srgb(14, 42, 54)
VERMILION = srgb(142, 34, 20), srgb(166, 66, 44), srgb(56, 12, 8)
FOREST = srgb(26, 72, 42), srgb(58, 102, 64), srgb(10, 28, 18)
AZURE = srgb(32, 84, 122), srgb(66, 114, 146), srgb(12, 32, 50)
EMBER = srgb(126, 48, 22), srgb(150, 84, 40), srgb(46, 18, 10)
DRAB = srgb(92, 80, 58), srgb(126, 114, 88), srgb(42, 36, 26)
AMBER = srgb(158, 126, 38), srgb(184, 156, 78), srgb(72, 54, 16)
SILVER = srgb(172, 176, 172)
#: The slope of Richton's sash across the breast and its height at the middle.
SLOPE, MIDDLE = 1.5, 92.6


def gilded(rows, amount):
    """The paint `rows` with gold thread by `amount` per point."""
    amount = np.clip(amount, 0, 1)[:, None]
    return rows * (1 - amount) + np.array((*GOLD * .78, .34)) * amount


def told(material, value):
    """1 where the stuff at a point is `value`."""
    return np.abs(material - value) < .12


def stars(points, wide=6.4):
    """1 inside gold flowers of eight petals set all over a cloth, 0 between; every other row lies between."""
    run, high = around(points), points[:, 2]
    row = np.floor(high / wide)
    x, z = np.mod(run / wide + .5 * np.mod(row, 2), 1) - .5, np.mod(high / wide, 1) - .5
    far, turn = np.hypot(x, z), np.arctan2(z, x)
    petal = far - (.33 + .12 * np.cos(8 * turn))
    ring = np.abs(far - .13) - .022
    return smoothstep(.02, -.02, petal) * smoothstep(-.012, .012, ring)


def scrolls(points, wide=5.2):
    """1 on gold vines that wind over a cloth, mirrored about its middle, 0 between."""
    run, high = np.abs(around(points)), points[:, 2]
    bend = run + 1.1 * np.sin(high * 2 * np.pi / (1.7 * wide))
    stem = np.abs(np.mod(bend / wide, 1) - .5) - .05
    x, z = np.mod(bend / wide + .5, 1) - .5, np.mod(high / (.85 * wide) + .5 * np.floor(bend / wide + .5), 1) - .5
    leaf = np.hypot(x - .16 * np.sin(6 * z), .55 * z) - .15 - .09 * np.cos(3 * np.arctan2(z, x))
    return np.maximum(smoothstep(.02, -.02, stem), smoothstep(.02, -.02, leaf))


def flames(points, low, high=4.4):
    """1 on a gold border of flames that rises `high` from the hem at `low`."""
    run, z = around(points), points[:, 2] - low
    tongue = high * (.45 + .30 * np.abs(np.sin(run * np.pi / 2.6)) + .25 * np.abs(np.sin(run * np.pi / 1.3 + .8)))
    eye = np.hypot(np.mod(run / 2.6, 1) - .5, (z - 1.7) / 2.6) - .17
    return smoothstep(.12, -.12, z - tongue) * smoothstep(-.03, .03, eye)


def richton_shirt(brush):
    """The pale sleeves under Richton's coat, in bands of lace to the wrist."""
    points = brush.points
    place, _ = down_arm(points)
    arm = upper_arm(points)
    inside = cuts.sleeve(points, 23.0, WRIST + .5)
    lace = .12 * np.cos(place * 2 * np.pi / 1.9) * smoothstep(26, 28, place)
    room = .85 + arm * (lace + folds(half(points), (.42, 0, -.9), 2.4, 8, .12, 1001)) + .1 * smoothstep(WRIST - 3, WRIST, place)
    lay(brush, inside, room, thick=.4, material=SECOND)


def puffs(brush):
    """The puffed upper sleeves of the coat, gathered into bands at the elbow."""
    points = brush.points
    place, _ = down_arm(points)
    side = half(points)
    inside = cuts.sleeve(points, -3, 26.0)
    swell = np.sin(np.clip(place / 17.0, 0, 1) * np.pi) * 1.9 + .9 * np.abs(np.sin((place - 17) * np.pi / 4.5)) * (place > 17)
    gathers = folds(side, (.3, 1, .15), 1.9, 9, .6, 1002) * (.6 + .4 * (place < 17))
    lay(brush, inside, 1.8 + 1.1 * smoothstep(5, -1, place) + swell + gathers, thick=.5, soften=2.0, material=CLOTH)


def richton_coat(brush):
    """The governor's coat: brocade to the knee, buttoned under a fly, wide in the skirts."""
    points = brush.points
    x, y, _ = points.T
    fly = .22 * smoothstep(1.7, 1.5, np.abs(x)) * (y > 0) + stitched(np.abs(x) - 1.3, points[:, 2]) * (y > 0)
    cuts.robe(brush, 1010, 47.0, 22.0, neck=(112.8, 1.6), spread=.08, ease=2.3, drape=.75, lift=fly, over=True, material=CLOTH, lining=True)


def ahead_of(points, turn):
    """How far within `turn` degrees of straight ahead of the neck places are, for a collar to stand open there."""
    return .12 * (turn - np.degrees(np.arctan2(np.abs(points[:, 0]), points[:, 1] + 2.2)))


def wings(brush):
    """The stiff collar that stands about the neck, and the pointed wings over the shoulders."""
    points = brush.points
    x, y, z = points.T
    side = np.abs(x)
    out = np.hypot(x, 1.1 * (y + 2.2)) - (7.2 + .32 * (z - 110))
    top = 119.4 + .22 * side + .30 * np.clip(-y, -9, 6)
    front = ahead_of(points, 34 + 3.2 * (z - 110))
    stand = cornered(np.abs(out) - .42, np.maximum(cornered(z - top, front, .8), 108.6 - z))
    wing = z - (115.6 + .16 * (side - 12))
    slab = cornered(np.abs(wing) - .42, np.maximum.reduce([side - 21.5 + .8 * np.abs(y + 2.5), 8.0 - side, np.abs(y + 2.5) - 4.2 - 4.2 * smoothstep(9, 14, side)]))
    cuts.stiff(brush, np.minimum(stand, slab), .5, CLOTH)


def richton_sash(brush):
    """The broad green sash over his right shoulder, under the belt at his left hip."""
    points = brush.points
    x, _, z = points.T
    off = (z - MIDDLE - SLOPE * x) / np.hypot(1, SLOPE)
    inside = np.maximum.reduce([np.abs(off) - 3.3 - .12 * soft(points, 3, 1020, 1), 72.4 - z, np.abs(x) - 18.5])
    creases = folds(points, (-.7, 0, .7), 1.7, 14, .7, 1021)
    lay(brush, inside, 3.3 + .7 * smoothstep(98, 92, z) + .5 * creases + .16 * smoothstep(-.8, -.6, inside), thick=2.4, material=WOUND, skin=cuts.gowned(points, .08, 2.4))


def discs(brush):
    """A belt of great silver discs, small ones between them."""
    points = brush.points
    ring = np.maximum(np.abs(points[:, 2] - 73.0) - .75, cuts.off_arms(points))
    lay(brush, ring, 3.1, thick=.5, material=HIDE, skin=cuts.gowned(points, .08))
    for k, across in enumerate(np.linspace(-13.0, 13.0, 9)):
        size = 2.0 if k % 2 == 0 else 1.05
        for behind in (False, True):
            spot = cuts.on_robe((across, 73.0), 3.5, behind)
            brush.ball(spot, (size, .62, size), k=.1, material=METAL)
            brush.ball(spot + (0, -.2 if behind else .2, 0), (.45 * size, .72, .45 * size), k=.12, material=METAL)


def richton_paint(points, material):
    """(red, green, blue, gloss) of the brocade and its woven commas, the sleeves, the sash and the silver."""
    rows = clothed(points, material, (cloth(CLOTH, BLUE, 1030, partial(robe_pits, seed=1010), .22), cloth(SECOND, PALE, 1031), cloth(WOUND, GREEN, 1032),
                                      hide(srgb(40, 34, 34), 1033), brass(1034, SILVER)))
    figure = smoothstep(.25, .40, soft(points + .5 * np.column_stack([soft(points, 2, 1035 + k, 1) for k in range(3)]), (1.1, 1.1, 1.5), 1036, 1))
    lit = (told(material, CLOTH) * figure * .55)[:, None]
    rows[:, :3] = rows[:, :3] * (1 - lit) + BLUE[1] * 1.15 * lit
    return rows


def white_gloves(brush):
    """Thin white gloves."""
    cuts.gloves(brush, WRIST - 4.5, 1040, flare=.25, material=CLOTH)


def bodice(brush):
    """Saban's white blouse without sleeves, buttoned."""
    points = brush.points
    x, y, z = points.T
    inside = np.maximum.reduce([cuts.armhole(points), 71 - z, neck_gap(points, 110.6, 2.2), np.where(y > -1, .45 * (z - 101) * smoothstep(-1, 5, y) - np.abs(x), -9)])
    body = folds(points, (1, 0, .12), 3.0, 17, .45, 1050) 
    lay(brush, inside, (.25 + .7 * smoothstep(80, 92, z) + body * smoothstep(78, 84, z)) * cuts.snug(points) + hemmed(inside, .8) + stitched(np.abs(x) - 1.0, z) * (y > 0), material=CLOTH,
        wall=cuts.side_wall(points, closer=.9 * whose()), hollow=LINED)


def shawl(brush):
    """A blue shawl over the shoulders: a point down the back, its ends drawn together on the breast by a silver brooch."""
    points = brush.points
    x, y, z = points.T
    side = np.abs(x)
    before = smoothstep(-5, 4, y)
    low = (87.0 + 1.45 * side) * (1 - before) + (97.5 + .95 * side) * before + .2 * soft(points, 5, 1060, 2)
    opening = np.where(y > 0, z - 101.0 - 1.5 * side, -9)
    inside = np.maximum.reduce([low - z, neck_gap(points, 112.2, 1.8), side - 17.5, opening])
    hang = folds(points, (.8, 0, .6), 3.0, 14, .7, 1061)
    lay(brush, inside, 2.5 + hang + .12 * smoothstep(-.8, -.6, inside), thick=.5, soften=2.4, material=SECOND, hollow=LINED)
    knot = sat_on((0, 99.6), 3.4, soften=2.4)
    for tip in ((-.9, -.2, -6.4), (1.2, -.1, -4.6)):
        brush.tube((knot, knot + np.multiply(tip, (.8, 1, .5)) + (0, .2, 0), knot + tip), (.9, 1.35, .5), k=.5, material=SECOND)
    brush.ball(knot + (0, .9, 0), (1.25, .5, 1.25), k=.1, material=METAL)
    brush.ball(knot + (0, 1.2, 0), (.6, .5, .6), k=.1, material=METAL)


def skirt(brush):
    """Saban's gray gathered skirt."""
    points = brush.points
    x, _, z = points.T
    pleats = .5 * np.cos(around(points) * 2 + 1.4 * soft(points, 9, 1070, 2)) * smoothstep(77, 58, z) + cuts.fallen(points, 3.6, 28, .7, 1071) * smoothstep(77, 60, z)
    inside = np.maximum.reduce([28.5 + .5 * soft(points, 12, 1072, 2) - z, z - 82.0, cuts.off_arms(points)])
    lay(brush, inside, .9 + 2.6 * np.clip((58 - z) / 28, 0, 1) + pleats + hemmed(inside, 1.4) + .2 * smoothstep(79.6, 80.0, z), thick=.5, material=CLOTH, skin=cuts.gowned(points, .06, top=81))


def panel_gape(points, wide=5.4):
    """How far from the middle the front edges of an over-robe lie."""
    return wide + .02 * np.clip(80 - points[:, 2], 0, 60) + .25 * soft(points, 10, 1080, 2)


def outer_robe(brush, seed, low, wide=5.4, spread=.08):
    """A long sleeveless robe worn open over another."""
    cuts.robe(brush, seed, low, 0, neck=(111.4, 2.4), spread=spread, gape=partial(panel_gape, wide=wide), ease=3.0, drape=.8, material=WOUND, thick=1.9)


def sleeved(points, material, looks, under=0.0):
    """`clothed`, but a robe's sleeves are of the second cloth from their seam down, or from `under` a vest."""
    share = (told(material, CLOTH) * smoothstep(-.12, .12, cuts.set_in(points) + under))[:, None]
    return clothed(points, material, looks) * (1 - share) + clothed(points, np.full(len(points), SECOND), looks) * share


def jaganvir_paint(points, material):
    """(red, green, blue, gloss) of the claret robe, the blue sleeves with pale cuffs, the flowered over-robe and the green sash."""
    rows = sleeved(points, material, (cloth(CLOTH, CLARET, 1110, partial(robe_pits, seed=1100)), cloth(SECOND, NAVY, 1111), cloth(WOUND, VERMILION, 1112), cloth(HIDE, GREEN, 1113)), under=2.6)
    place, _ = down_arm(points)
    cuff = (told(material, CLOTH) * upper_arm(points) * smoothstep(WRIST - 4.0, WRIST - 3.7, place))[:, None]
    rows[:, :3] = rows[:, :3] * (1 - cuff) + SEA[1] * cuff
    rim = np.maximum(smoothstep(21.6, 21.2, points[:, 2]), (points[:, 1] > 0) * smoothstep(1.5, 1.3, np.abs(points[:, 0]) - panel_gape(points)))
    return gilded(rows, told(material, WOUND) * np.maximum(stars(points), rim))


def slippers(brush):
    """Slippers of claret felt whose long toes turn up."""
    points = brush.points
    y, z = points[:, 1], points[:, 2]
    cuts.boots(brush, z - 5.4 + .16 * np.clip(y - 1, 0, 8), 1120, ease=.7, slack=0.0, high=9)
    for sign in (1, -1):
        toe = [(across * sign, ahead, up) for across, ahead, up in ((14.4, 6.0, 2.2), (14.6, 9.6, 1.9), (14.8, 11.8, 2.5), (14.9, 12.7, 3.9), (14.9, 12.0, 5.0))]
        brush.tube(toe, (2.2, 1.7, 1.0, .65, .45), k=.6, material=CLOTH)


def jffer_paint(points, material):
    """(red, green, blue, gloss) of the claret robe with its gold hem, and the green over-robe with gold vines."""
    rows = clothed(points, material, (cloth(CLOTH, CLARET, 1140, partial(robe_pits, seed=1130)), cloth(WOUND, FOREST, 1141), brass(1142)))
    place, _ = down_arm(points)
    under = told(material, CLOTH) * np.maximum(flames(points, 7.6) * (1 - upper_arm(points)), upper_arm(points) * smoothstep(WRIST - 3.6, WRIST - 3.4, place))
    return gilded(rows, np.maximum(under, told(material, WOUND) * scrolls(points)))


def gerrick_panel(brush):
    """The green panel down the front of Gerrick's robe, and his high green collar."""
    points = brush.points
    x, y, z = points.T
    inside = np.maximum.reduce([np.abs(x) - 3.4 - .012 * (90 - z), 8.6 - z, z - 107, 1 - y])
    lay(brush, inside, 2.75 + .5 * folds(points, (1, 0, .06), 3.4, 30, .8, 1161) + .1 * smoothstep(-.5, -.35, inside), thick=1.9, material=SECOND, skin=cuts.gowned(points, .08))
    out = np.hypot(x, 1.1 * (y + 2.2)) - (7.4 + .36 * (z - 110))
    front = ahead_of(points, 16 + 5.0 * (z - 109))
    outline = np.maximum(cornered(z - 118.6 - .25 * np.clip(-y, -8, 5), front, 1.2), 108.0 - z)
    cuts.stiff(brush, cornered(np.abs(out) - .42, outline), .4, SECOND)


def plate_belt(brush):
    """A belt of silver plates with a round clasp."""
    points = brush.points
    ridges = .16 * np.abs(np.sin(around(points) * np.pi / 3.0)) ** .4
    inside = np.maximum(np.abs(points[:, 2] - 76.0) - 1.7, np.where(np.abs(points[:, 0]) > 19.5, 9.0, -9))
    lay(brush, inside, 3.0 + ridges, thick=.5, soften=2.4, material=METAL)
    brush.ball(sat_on((0, 76.0), 3.7, soften=2.4), (1.9, .6, 1.9), k=.1, material=METAL)
    brush.ball(sat_on((0, 76.0), 4.0, soften=2.4), (1.1, .6, 1.1), k=.1, material=HIDE)


def gerrick_paint(points, material):
    """(red, green, blue, gloss) of the blue robe, green sleeves and panel with its gold vine, and the silver."""
    rows = sleeved(points, material, (cloth(CLOTH, AZURE, 1170, partial(robe_pits, seed=1150)), cloth(SECOND, FOREST, 1171), brass(1172, SILVER), hide(srgb(108, 78, 48), 1173)))
    x, y, z = points.T
    stem = np.abs(x - 1.0 * np.sin(z * 2 * np.pi / 7.0)) - .17
    leaves = np.hypot(np.abs(x) - 1.5 - .3 * np.sin(z * 2 * np.pi / 7.0), (np.mod(z / 3.5, 1) - .5) * 2.2) - .42
    vine = smoothstep(.06, -.06, np.minimum(stem, leaves)) * (z > 13) * (z < 46) * (y > 0)
    return gilded(rows, told(material, SECOND) * vine)


def rope(brush):
    """A rope wound about the waist, its end hanging down in front."""
    points = brush.points
    twist = .16 * np.sin((around(points) + 1.4 * points[:, 2]) * 2 * np.pi / 1.7)
    for high, ease in ((75.4, 3.0), (77.0, 2.9)):
        ring = np.maximum(np.abs(points[:, 2] - high - .3 * soft(points, 9, 1190, 1)) - .8, np.where(np.abs(points[:, 0]) > 19.5, 9.0, -9))
        lay(brush, ring, ease + .5 * np.sqrt(np.clip(1 - (ring / .8 + 1) ** 2, 0, 1)) + twist, thick=.8, soften=2.4, material=WOUND)
    top = sat_on((.8, 76.0), 4.0, soften=2.4)
    brush.ball(top, 1.3, k=.3, material=WOUND)
    brush.tube([top + (0, .2, 0), top + (.3, .2, -4), top + (.2, .3, -8.4), top + (.3, .4, -10.0)], (.75, .7, .72, 1.05), k=.2, material=WOUND)


def hood(brush):
    """A monk's hood: loose about the head, its rolled edge an oval round the face, falling into a cowl on the shoulders."""
    points = brush.points
    x, y, z = points.T
    neck = np.maximum(np.hypot(x, y + 1.0) - 7.0 - .30 * np.clip(114 - z, 0, 8) + .5 * np.clip(z - 119, 0, 30), z - 124)
    skin = joined(joined(rounded(points, (0, 1.6, 121.6), (8.2, 11.0, 12.2)), neck, 4.0), beside(points, None, 2.4) - 3.0, 3.0)
    face = y - 8.2 - .16 * (z - 121) - 2.2 * np.clip(114.5 - z, 0, 9) - 30 * (z < 105)
    low = 98.0 + 3.5 * smoothstep(-8, 4, y) + .020 * x ** 2
    inside = np.maximum.reduce([low + .3 * soft(points, 5, 1203, 2) - z, np.abs(x) - 18.0, face])
    creases = folds(points, (.15, 1, .25), 3.4, 15, .55, 1201) * smoothstep(112, 119, z) + folds(points, (.2, .2, 1), 2.4, 13, .8, 1202) * smoothstep(118, 111, z)
    rolled = .45 * np.exp(-((face + .8) / .7) ** 2)
    lay(brush, inside, .3 + creases * smoothstep(0, -3, face) + rolled + hemmed(inside, .8) * (z < 108), thick=.6, material=CLOTH, skin=skin)


def poncho(brush):
    """Voa's wide cape, its hem dipping before and behind and hanging low over the arms."""
    points = brush.points
    x, y, z = points.T
    side = np.abs(x)
    low = 79.0 + .085 * np.clip(side - 14, 0, 12) ** 2 + .35 * np.sin(x * .7) + .5 * soft(points, 5, 1210, 2)
    place, _ = down_arm(points)
    inside = np.maximum.reduce([low - z, neck_gap(points, 111.6, 2.2), place - 25.0])
    down = np.clip(113 - z, 0, 60)
    wide, deep = (6.5 + 17.5 * (1 - np.exp(-down / 13))) * (.93 if whose() else 1), 5.5 + 4.8 * (1 - np.exp(-down / 6))
    bell = (np.hypot(x / wide, (y + 1.8) / deep) - 1) * deep
    skin = joined(beside(points, None, 3.4), np.maximum(bell, z - 113), 5.0)
    waves = cuts.fallen(points, 4.6, 34, .9, 1211) * smoothstep(106, 90, z) + folds(points, (.8, 0, .6), 4.2, 20, .45, 1212)
    lay(brush, inside, 2.2 + waves + hemmed(inside, 1.1), thick=.6, material=SECOND, skin=skin)


def voa_paint(points, material):
    """(red, green, blue, gloss) of the dark claret robe and the cape woven in rust, orange and moss, all stained."""
    rows = clothed(points, material, (cloth(CLOTH, CLARET, 1220, partial(robe_pits, seed=1205)), cloth(SECOND, EMBER, 1221)))
    far = np.hypot(points[:, 0], points[:, 2] - 113) + .8 * soft(points, 5, 1222, 2)
    moss = told(material, SECOND) * smoothstep(.1, .7, np.sin(far * 2 * np.pi / 8.5)) * .75
    wine = told(material, SECOND) * smoothstep(.2, .7, np.cos(far * 2 * np.pi / 17)) * .7
    for share, color in ((moss, srgb(70, 68, 26)), (wine, CLARET[0])):
        rows[:, :3] = rows[:, :3] * (1 - share[:, None]) + color * share[:, None]
    rows[:, :3] *= np.clip(.95 + .45 * soft(points, 9, 1223, 3), .4, 1.1)[:, None]
    return rows


def erasmo_vest(brush):
    """A quilted yellow vest under the coat, its hem in the trousers."""
    points = brush.points
    x, _, z = points.T
    inside = np.maximum.reduce([cuts.armhole(points), 73 - z, neck_gap(points, 111.4, 1.8)])
    quilt = -.22 * np.exp(-((np.abs(np.mod(x / 2.6, 1) - .5) - .5) / .07) ** 2) - .22 * np.exp(-((np.abs(np.mod(z / 3.0, 1) - .5) - .5) / .06) ** 2)
    tucked = smoothstep(78.5 + cuts.HIGHER * whose(), 85 + cuts.HIGHER * whose(), z)
    lay(brush, inside, .25 + (1.15 + quilt + .2 * soft(points, 4, 1230, 2)) * tucked, thick=.5, soften=2.0, material=SECOND, wall=cuts.side_wall(points))


def erasmo_coat(brush):
    """Erasmo's drab coat, worn open, with yellow cuffs."""
    cuts.robe(brush, 1240, 58.0, WRIST - 1, neck=(112.4, 1.8), spread=.07, gape=partial(panel_gape, wide=4.6), ease=2.4, drape=.7, over=True, material=CLOTH, hollow=LINED)


def neckerchief(brush):
    """A long green scarf, wound twice round the neck in a loose roll, one end hanging down the breast."""
    points = brush.points
    x, y, z = points.T
    tail = np.maximum.reduce([np.abs(x + 2.2) - 2.0, z - 110.5, 81 + .5 * np.sin(5 * x) - z, 1 - y])
    lay(brush, tail, 2.1 - .8 * smoothstep(107, 110, z) + folds(points, (1, 0, .05), 1.8, 14, .35, 1252), thick=.7, soften=2.6, material=WOUND)
    cuts.wound(brush, 1250, WOUND)


def erasmo_paint(points, material):
    """(red, green, blue, gloss) of the coat and its cuffs, the vest and the scarf."""
    rows = clothed(points, material, (cloth(CLOTH, DRAB, 1260, partial(robe_pits, seed=1240)), cloth(SECOND, AMBER, 1261), cloth(WOUND, GREEN, 1262)))
    place, _ = down_arm(points)
    cuff = (told(material, CLOTH) * upper_arm(points) * smoothstep(WRIST - 5.6, WRIST - 5.3, place))[:, None]
    rows[:, :3] = rows[:, :3] * (1 - cuff) + AMBER[0] * cuff
    return rows


RICHTON_COAT = richton_shirt, puffs, richton_coat, richton_sash, discs, wings
RICHTON_LEGS = (partial(cuts.trousers, low=28.4, seed=1045, ease=.7, blouse=0, tuck=36, fly=False),)
SABAN_TOP, SABAN_SKIRT, WHITE_GLOVES, SLIPPERS = (bodice, shawl), (skirt,), (white_gloves,), (slippers,)
JAGANVIR_ROBES = (partial(cuts.robe, seed=1100, low=7.5, end=WRIST - 1, neck=(112.8, 1.6), bell=2.6, ease=1.6),
                  partial(cuts.sash, middle=77.0, wide=6.0, seed=1107, ease=2.6, material=HIDE), partial(outer_robe, seed=1108, low=19.5))
JFFER_ROBES = (partial(cuts.robe, seed=1130, low=7.5, end=WRIST, neck=(112.8, 1.6), bell=1.2, ease=1.6),
               partial(cuts.girt, wide=1.3, middle=81.0, ease=2.9, material=METAL), partial(outer_robe, seed=1135, low=33.0, wide=3.6))
GERRICK_ROBE = partial(cuts.robe, seed=1150, low=7.5, end=WRIST - 1, neck=(112.8, 1.8), bell=.8, ease=2.0), gerrick_panel, plate_belt
NIDAL_ROBE = partial(cuts.robe, seed=1180, low=6.8, end=WRIST + 1, bell=1.6, ease=2.0), hood, rope
VOA_ROBE = partial(cuts.robe, seed=1205, low=17.0, end=20.0, neck=(112.8, 1.6), spread=.07, ease=1.6), poncho
ERASMO_COAT = erasmo_vest, erasmo_coat, neckerchief

PAINTS = {
    "richton_coat": richton_paint,
    "richton_legs": trouser_paint(TEAL, 1045),
    "white_gloves": partial(clothed, looks=(cloth(CLOTH, WHITE, 1042),)),
    "saban_top": partial(clothed, looks=(cloth(CLOTH, WHITE, 1055, partial(shirt_pits, seed=1047)),
                                         cloth(SECOND, SEA, 1062, partial(pits, way=(.8, 0, .6), across=3.0, lengthwise=14, seed=1061)), brass(1063, SILVER))),
    "saban_skirt": partial(clothed, looks=(cloth(CLOTH, ASH, 1075),)),
    "jaganvir": jaganvir_paint,
    "slippers": boot_paint(CLARET[0], 1125, GOLD * .5),
    "jffer": jffer_paint,
    "gerrick": gerrick_paint,
    "nidal": partial(clothed, looks=(cloth(CLOTH, DRAB, 1195, partial(robe_pits, seed=1180)), cloth(WOUND, SACK, 1196))),
    "voa": voa_paint,
    "erasmo": erasmo_paint,
    "erasmo_legs": trouser_paint(SLATE, 1265),
}
