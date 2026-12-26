"""What Dram wears: a green mask, a green jerkin with throwing knives over a blue shirt, blue trousers, gauntlets and boots.

See: docs/commentary/assets_redguard_visual_overhaul.md#wardrobe
"""
import numpy as np

from cage_sculpt import smoothstep
from grain import soft, srgb
from wardrobe import cuts
from wardrobe.cuts import WRIST, armhole, neck_gap, sleeve_gap
from wardrobe.figure import HIGHER, beside, whose
from wardrobe.tailor import around_leg, belt, buckle, chosen, down_arm, down_leg, dyed, finished, folds, half, lay, leather, metal, sat_on

LINEN, JERKIN, SASH, HIDE, STEEL = 0.0, .2, .45, .75, 1.0
BLUE, FADED, NIGHT = srgb(62, 90, 116), srgb(104, 130, 148), srgb(24, 36, 52)
GREEN, MOSS, FOREST = srgb(40, 84, 40), srgb(84, 118, 66), srgb(14, 32, 16)
TEAL, SPRAY, DEEP = srgb(30, 92, 76), srgb(74, 132, 112), srgb(10, 36, 32)
GOLD, UMBER, RUSSET = srgb(178, 140, 52), srgb(66, 42, 28), srgb(112, 58, 36)
BRIGHT = srgb(178, 178, 176)
#: The slope of the strap across the breast and its height at the middle; it climbs to his right shoulder.
SLOPE, MIDDLE = .92, 102.0


def jerkin_hem(points):
    """The height of the jerkin's lower edge: level round the body, dipping in two scallops in front."""
    x, y, _ = points.T
    return 83.6 - 2.4 * np.exp(-((np.abs(x) - 4.2) / 2.3) ** 2) * (y > 0)


def jerkin_inside(points):
    """The jerkin's cloth: sleeveless, short, with a small open neck."""
    x, y, z = points.T
    notch = np.where(y > 0, .5 * (z - 104) - np.abs(x), -9)
    return np.maximum.reduce([armhole(points), jerkin_hem(points) - z, notch, neck_gap(points, 111.0, 2.4)])


def strap(points):
    """How far places lie above the middle of the strap."""
    return (points[:, 2] - MIDDLE - SLOPE * points[:, 0]) / np.hypot(1, SLOPE)


def shirt(brush):
    """A blue shirt with long sleeves that go into the gauntlets."""
    brush.clay.dist[:] = 60 * brush.size
    points = brush.points
    inside = np.maximum.reduce([68.5 - points[:, 2], sleeve_gap(points, WRIST - 2), neck_gap(points, 112.0, 2.6)])
    cuts.shirt(brush, inside, WRIST - 2, 301, full=.8, tight=22.5, under=jerkin_inside(points), low=68.5, material=LINEN)


def jerkin(brush):
    """The green jerkin, edged with braid."""
    inside = jerkin_inside(brush.points)
    cuts.coat(brush, inside, 310, ease=1.9, lift=.10 * braided(brush.points, inside), material=JERKIN)


def braided(points, inside):
    """1 on the braid along the jerkin's hem and neck, 0 elsewhere."""
    z = points[:, 2]
    return smoothstep(-1.15, -.95, inside) * ((z < 87) | ((z > 104) & (np.abs(points[:, 0]) < 9)))


def sash(brush):
    """A green sash wound about the waist, one end hanging down in front."""
    points = brush.points
    x, y, z = points.T
    rise = HIGHER * whose()
    cuts.sash(brush, 77.2 + rise, 7.0, 320, ease=3.3, material=SASH)
    wide = 2.0 + .035 * (74 - z) + .15 * soft(points, 2.5, 322, 2)
    tail = np.maximum.reduce([np.abs(x + .8) - wide, z - 75 - rise, 59 + .4 * np.sin(6 * x) - z, 3 - y])
    lay(brush, tail, 3.0 + folds(points, (1, 0, .05), 1.6, 12, .5, 323), thick=.4, soften=3.0, material=SASH)


def bandolier(brush):
    """A studded strap over his right shoulder with three throwing knives in their sheaths, and a second strap round the breast."""
    points = brush.points
    apart, wall = armhole(points) - .3, cuts.side_wall(points) - .5
    belt(brush, points[:, 2] - 93.6 - .02 * points[:, 0], 1.5, 2.35, material=HIDE, apart=apart, wall=wall)
    belt(brush, strap(points), 2.0, 2.8, material=HIDE, apart=apart, wall=wall - .4)
    for x in (4.6, 0.2, -4.2):
        knife(brush, sat_on((x, MIDDLE + SLOPE * x), 3.35, soften=2.4))
    for x in (-7.4, -10.0, -12.4, 8.2):
        brush.ball(sat_on((x, MIDDLE + SLOPE * x), 3.1, soften=2.4), (.42, .36, .42), k=.08, material=STEEL)


def knife(brush, spot):
    """A throwing knife in its sheath across the strap at `spot`: steel grip and ring above, the sheath's tip below."""
    way = np.array((.66, 0, -.75))
    tip = spot + 3.9 * way - (0, .5, 0)
    brush.tube((spot - 1.2 * way, spot + 1.4 * way, tip), (.92, .86, .34), k=.12, smooth=False, material=HIDE)
    brush.tube((spot - 1.5 * way, spot - 1.1 * way), .98, k=.06, smooth=False, material=HIDE)
    brush.tube((spot - 1.4 * way, spot - 3.4 * way), (.46, .42), k=.06, smooth=False, material=STEEL)
    hub, side = spot - 4.1 * way, np.array((.75, 0, .66))
    ring = [hub + .85 * (np.cos(a) * side + np.sin(a) * way) for a in np.linspace(0, 2 * np.pi, 9)[:-1]]
    brush.tube(ring, .36, k=.05, closed=True, material=STEEL)


def top_paint(points, material):
    """(red, green, blue, gloss) of the shirt, the jerkin and its braid, the sash, the leather and the steel."""
    pits = np.clip(-1.3 * folds(points, (1, 0, .25), 3.6, 17, .50, 310), 0, 1)
    wool = dyed(points, GREEN, MOSS, FOREST, .8 * pits, 330, .15)
    braid = braided(points, jerkin_inside(points))[:, None]
    wool = wool * (1 - braid) + GOLD * (.75 + .3 * soft(points, .35, 331, 2))[:, None] * braid
    cloth = dyed(points, BLUE, FADED, NIGHT, .4 * np.clip(-1.4 * folds(half(points), (.42, 0, -.90), 2.6, 7.5, .62, 301), 0, 1), 332, .09)
    wound = dyed(points, TEAL, SPRAY, DEEP, .7 * np.clip(-2 * folds(points, (.1, 0, 1), 1.1, 9, .3, 321), 0, 1), 333, .10)
    return chosen(material, (LINEN, finished(cloth, .10)), (JERKIN, finished(wool, .08)), (SASH, finished(wound, .12)),
                  (HIDE, finished(leather(points, UMBER, 334, .4), .32)), (STEEL, finished(metal(points, BRIGHT, 335), .85)))


def trousers(brush):
    """Blue trousers, bloused into the boots."""
    brush.clay.dist[:] = 60 * brush.size
    cuts.trousers(brush, 28.4, 340)


def straps(brush):
    """A studded belt slung to his left, and a studded strap round each thigh."""
    points = brush.points
    belt(brush, points[:, 2] - 74.0 - .12 * points[:, 0], 1.35, 1.8, material=HIDE)
    buckle(brush, sat_on((-5.4, 73.4), 2.5), (2.2, 2.0), material=STEEL, bar=.36)
    place, _ = down_leg(points)
    inside = np.maximum(np.abs(place - 21.5) - .8, points[:, 2] - 60)
    lay(brush, inside, 1.55 + .08 * smoothstep(-.3, -.15, inside), thick=.42, soften=1.6, material=HIDE, k=.06)
    for turn in range(-110, 131, 40):
        spot = around_leg(21.5, turn, 1.68)
        for sign in (1, -1):
            brush.ball(spot * (sign, 1, 1), .44, k=.08, material=STEEL)


def legs_paint(points, material):
    """(red, green, blue, gloss) of the trousers, the straps and their steel."""
    z = points[:, 2]
    creases = cuts.trouser_pits(points, 340)
    cloth = dyed(points, BLUE, FADED, NIGHT, creases + .3 * smoothstep(34, 28, z), 350, .10)
    return chosen(material, (LINEN, finished(cloth, .10)), (HIDE, finished(leather(points, UMBER, 351, .4), .32)), (STEEL, finished(metal(points, BRIGHT, 352), .85)))


def gauntlets(brush):
    """Russet leather gauntlets to the middle of the forearm, bound with two bands of steel."""
    brush.clay.dist[:] = 60 * brush.size
    place, gap = down_arm(brush.points)
    cuts.gloves(brush, 25.0, 360, flare=.75, material=HIDE)
    for at in (28.6, 34.4):
        inside = np.where((gap < 13) & (np.abs(brush.points[:, 0]) > 18), np.abs(place - at) - .62, 9.0)
        flare = .75 * smoothstep(WRIST - 1.5, 26.0, place)
        lay(brush, inside, 1.75 + flare + .06 * smoothstep(-.3, -.15, inside), thick=.4, soften=1.2, material=STEEL, k=.05)


def boots(brush):
    """Russet boots wrapped in straps, bound with steel under the calf and at the ankle, with steel toes."""
    brush.clay.dist[:] = 60 * brush.size
    side = half(brush.points)
    y, z = side[:, 1], side[:, 2]
    slanted = z + .30 * y * smoothstep(5, 12, z)
    wraps = .16 * np.abs(np.sin(slanted * np.pi / 3.1)) ** .5 * smoothstep(29, 28, z) * smoothstep(7, 9, z)
    cuts.boots(brush, z - 31.6 - .10 * y, 370, slack=.3, high=31.6, lift=wraps, material=HIDE, sole_material=SASH)
    for at in (25.0, 17.0):
        inside = np.abs(z - at) - .75
        lay(brush, inside, 2.0 + .06 * smoothstep(-.3, -.15, inside), thick=.4, soften=1.8, material=STEEL, k=.05)
    toe = np.maximum.reduce([10.6 + .08 * (side[:, 0] - 10) ** 2 - y, z - 6, .8 - z])
    lay(brush, toe, 1.65, thick=.4, soften=1.2, material=STEEL, k=.05)


def hide_paint(points, material):
    """(red, green, blue, gloss) of gauntlets and boots: russet leather, darker soles and steel."""
    z = points[:, 2]
    dust = (.4 * smoothstep(8, 0, z + 3 * soft(points, 3, 381, 3)))[:, None]
    hide = leather(points, RUSSET, 380, .35 + .4 * soft(points, 2.5, 382, 2))
    hide = hide * (1 - dust) + srgb(108, 90, 68) * dust
    return chosen(material, (HIDE, finished(hide, .30)), (SASH, finished(leather(points, srgb(44, 32, 25), 383, .3), .2)), (STEEL, finished(metal(points, BRIGHT, 384), .85)))


def mask(brush):
    """A green cloth drawn over the nose and the mouth, its length wound about the neck."""
    brush.clay.dist[:] = 60 * brush.size
    points = brush.points
    x, y, z = points.T
    top = 122.4 + .06 * np.clip(y, -8, 8) - .16 * np.abs(x) + .25 * soft(points, 4, 390, 2)
    inside = np.maximum.reduce([z - top, 110.8 - .3 * np.clip(y, -4, 8) - z, np.hypot(x, .56 * (y + 3)) - 10.2])
    skin = np.minimum(beside(points, None, .5) + .3, beside(points, None, 2.2))
    creases = folds(points, (.12, 0, 1), 1.7, 14, .45, 391) * smoothstep(122, 117, z)
    lay(brush, inside, 1.15 + creases + .12 * smoothstep(-.9, -.6, inside), thick=.4, skin=skin, material=LINEN)
    cuts.wound(brush, 392, LINEN)


def mask_paint(points, _material):
    """(red, green, blue, gloss) of the mask."""
    pits = np.clip(-1.6 * folds(points, (.12, 0, 1), 1.7, 14, .62, 391), 0, 1)
    return finished(dyed(points, TEAL, SPRAY, DEEP, .7 * pits, 395, .12), .10)


TOP, BOTTOM, GLOVES, BOOTS, MASK = (shirt, jerkin, sash, bandolier), (trousers, straps), (gauntlets,), (boots,), (mask,)
