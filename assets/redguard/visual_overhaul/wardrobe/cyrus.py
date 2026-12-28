"""What Cyrus wears: a crimson vest with silver clasps over a white shirt, tan breeches with a black belt, and black boots.

See: docs/commentary/assets_redguard_visual_overhaul.md#wardrobe
"""
import numpy as np

from cage_sculpt import smoothstep
from grain import soft, srgb
from wardrobe import cuts
from wardrobe.cuts import armhole, neck_gap, sleeve_gap
from wardrobe.tailor import LINED, ahead, belt, buckle, chosen, dyed, finished, folds, half, leather, metal, sat_on

SHIRT, VEST, SILVER = 0.0, .5, 1.0
LINEN, BLEACHED, GRAYED = srgb(196, 190, 174), srgb(222, 218, 206), srgb(112, 106, 94)
WINE, ROSE, BLACKENED = srgb(104, 18, 34), srgb(134, 46, 56), srgb(44, 8, 16)
SILVERY = srgb(196, 196, 192)
TAN, SAND, UMBER = srgb(140, 104, 66), srgb(172, 138, 96), srgb(74, 50, 30)
JET, STEEL = srgb(30, 28, 29), srgb(168, 168, 166)
#: Where the rolled sleeve ends below the elbow, and how wide the roll is.
SLEEVE, ROLL = 24.5, 4.2
#: The heights of the three clasps, and how far from the middle the vest's edges lie at the belly.
CLASPS, GAPE = (94.5, 87.0, 79.5), 4.6
#: How much farther the vest stands out over the hips, for the belts to go under it.
FLARE = .7


def shirt_inside(points):
    """The shirt's cloth: from the hips to the neck and the rolled sleeves, open in a V down the breast."""
    x, y, z = points.T
    breast = np.where(y > 2, .23 * (z - 91.5) - np.abs(x + .3 * soft(points, 5, 201, 2)), -9)
    return np.maximum.reduce([70 - z, sleeve_gap(points, SLEEVE), breast, neck_gap(points, 111.0, 2.6)])


def shirt(brush):
    """Loose linen, its sleeves rolled up thick."""
    brush.clay.dist[:] = 60 * brush.size
    cuts.shirt(brush, shirt_inside(brush.points), SLEEVE, 203, roll=ROLL, under=vest_inside(brush.points), material=SHIRT, hollow=LINED)


def vest_inside(points):
    """The vest's cloth: no sleeves, open down the front, its corners cut away at the hem."""
    x, y, z = points.T
    gape = GAPE + .045 * np.clip(z - 92, 0, 30) + 1.6 * smoothstep(74, 68, z) + .25 * soft(points, 9, 211, 2)
    front = np.where(y > 0, gape - np.abs(x), -9)
    hem = 67.5 + .7 * soft(points, (12, 12, 40), 212, 2) - z
    return np.maximum.reduce([armhole(points), front, hem, neck_gap(points, 110.2, 2.4)])


def vest(brush):
    """Heavy wool, cut close, standing out over the belts."""
    cuts.coat(brush, vest_inside(brush.points), 213, flare=FLARE, material=VEST, hollow=LINED)


def clasps(brush):
    """On his left three silver clasps, each a crossed leaf on the cloth; on his right the studs that take them."""
    for high in CLASPS:
        for sign in (1, -1):
            x = sign * (GAPE + 1.7)
            y = ahead(x, high, .65 + float(cuts.over_hips(np.array([[x, 0, high]]), 1.7 + FLARE * smoothstep(86, 73, high))[0]), soften=2.0)
            if sign > 0:
                brush.ball((x - .3, y + .30, high), (.62, .36, .62), k=.1, material=SILVER)
                brush.ball((x - .3, y + .55, high), (.30, .26, .30), k=.1, material=SILVER)
                continue
            brush.tube(((x + 1.9, y + .35, high), (x, y + .42, high), (x - 2.3, y + .10, high)), (.20, .46, .12), k=.12, material=SILVER)
            brush.tube(((x - .2, y + .26, high - 1.75), (x - .2, y + .46, high), (x - .2, y + .26, high + 1.75)), (.14, .44, .14), k=.12, material=SILVER)
            for way in (1, -1):
                brush.ball((x - .2, y + .30, high + 1.45 * way), (.42, .26, .34), k=.12, material=SILVER)
            brush.ball((x + 1.75, y + .40, high), (.40, .32, .46), k=.12, material=SILVER)


def top_paint(points, material):
    """(red, green, blue, gloss) of the shirt, the vest and its silver."""
    z = points[:, 2]
    pits = np.clip(-1.3 * folds(points, (1, 0, .12), 3.0, 17, .50, 206), 0, 1)
    linen = dyed(points, LINEN, BLEACHED, GRAYED, .5 * pits, 220, .07)
    drag = np.clip(-1.5 * folds(points, (1, 0, .25), 3.6, 17, .50, 213), 0, 1)
    rubbed = np.clip(1 - np.abs(vest_inside(points)) / .35, 0, 1)
    wool = dyed(points, WINE, ROSE, BLACKENED, .8 * drag - .5 * rubbed, 230, .16) * (1 - .15 * smoothstep(80, 68, z))[:, None]
    return chosen(material, (SHIRT, finished(linen, .10)), (VEST, finished(wool, .08)), (SILVER, finished(metal(points, SILVERY, 240), .9)))


TOP = (shirt, vest, clasps)


def breeches(brush):
    """Soft buckskin breeches, blousing over their bands under the knee."""
    cuts.trousers(brush, 28.4, 250, blouse=1.9)


def girdle(brush):
    """A black belt with a steel buckle, and a second, studded one slung from his right waist to the left hip for the sword."""
    points = brush.points
    x, _, z = points.T
    belt(brush, z - 76.0, 1.45, 1.75, material=.5)
    buckle(brush, sat_on((0, 76.0), 2.35), (2.3, 1.75), material=1.0)
    slung = (z - 72.6 - .20 * x) / 1.02
    belt(brush, slung, 1.35, 2.05, material=.5)
    for turn in np.arange(-13, 14, 2.6):
        for behind in (False, True):
            if abs(turn) < 12.5:
                spot = sat_on((turn, 72.6 + .20 * turn), 2.55, behind=behind)
                brush.slab(spot, (.62, .28, .62), rounding=.16, k=.08, material=1.0)


def legs_paint(points, material):
    """(red, green, blue, gloss) of the breeches, the belts and their steel."""
    z = points[:, 2]
    creases = cuts.trouser_pits(points, 250)
    hide = dyed(points, TAN, SAND, UMBER, creases + .35 * smoothstep(34, 28, z), 260, .05)
    hide *= (1 - .22 * np.exp(-((z - 41) / 5) ** 2) * (points[:, 1] > 0))[:, None]
    black = leather(points, JET, 261, .25 * (np.abs(soft(points, 2, 262, 2)) > .5))
    return chosen(material, (0.0, finished(hide, .14)), (.5, finished(black, .45)), (1.0, finished(metal(points, STEEL, 263), .85)))


def boots(brush):
    """Tall black boots up to a slanting top under the knee."""
    y, z = brush.points[:, 1], brush.points[:, 2]
    cuts.boots(brush, z - 32.5 - .12 * y, 271)


def boots_paint(points, material):
    """(red, green, blue, gloss) of the boots and their soles."""
    side, z = half(points), points[:, 2]
    rubbed = np.clip(1.3 * folds(side, (0, .35, 1), 2.1, 9, .62, 271), 0, 1) * np.exp(-((z - 9.5) / 5) ** 2) + .5 * smoothstep(4, 1, z)
    upper = leather(points, JET * 1.15, 280, .35 * rubbed)
    dust = (.35 * smoothstep(8, 0, z + 3 * soft(points, 3, 281, 3)))[:, None]
    upper = upper * (1 - dust) + srgb(108, 90, 68) * dust
    return chosen(material, (0.0, finished(upper, .55 - .25 * dust[:, 0])), (.5, finished(leather(points, srgb(52, 38, 28), 282, .3), .2)))


BOTTOM = (breeches, girdle)
BOOTS = (boots,)
