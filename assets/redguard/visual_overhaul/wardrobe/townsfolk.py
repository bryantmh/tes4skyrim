"""What the people of Stros M'Kai's town wear: Yaeli, Iszara, Falicia, the women in aprons, Tobias, Crendal, Favis and Avik.

See: docs/commentary/assets_redguard_visual_overhaul.md#wardrobe
"""
from functools import partial

import numpy as np

from cage_sculpt import smoothstep
from grain import soft, srgb
from wardrobe import cuts
from wardrobe.cuts import WRIST, armhole, around, neck_gap, shirt_pits, sleeve_gap, trouser_pits
from wardrobe.figure import beside, whose
from wardrobe.tailor import LINED, ahead, clothed, down_arm, folds, half, hemmed, lay, pits, pulled_from, rounded, sat_on, seamed, stitched

CLOTH, SECOND, WOUND, HIDE, METAL = 0.0, .25, .5, .75, 1.0
LINEN = srgb(196, 192, 180), srgb(222, 219, 208), srgb(118, 112, 100)
FROST = srgb(168, 176, 188), srgb(200, 206, 212), srgb(92, 98, 112)
RUST = srgb(100, 54, 32), srgb(134, 86, 58), srgb(48, 22, 12)
POPPY = srgb(122, 26, 22), srgb(152, 64, 54), srgb(48, 8, 8)
FERN = srgb(38, 98, 40), srgb(82, 132, 70), srgb(14, 38, 16)
SLATE = srgb(84, 96, 116), srgb(120, 130, 146), srgb(34, 40, 52)
AZURE = srgb(62, 122, 146), srgb(104, 152, 168), srgb(22, 52, 66)
NAVY = srgb(30, 40, 104), srgb(64, 76, 136), srgb(12, 16, 44)
SACK = srgb(130, 104, 72), srgb(164, 142, 108), srgb(66, 50, 32)
COAT = srgb(28, 88, 58), srgb(62, 120, 86), srgb(10, 34, 22)
TAN = srgb(142, 108, 68), srgb(172, 142, 100), srgb(72, 50, 30)
CLARET = srgb(112, 20, 40), srgb(146, 54, 68), srgb(44, 6, 16)
DENIM = srgb(40, 84, 112), srgb(80, 118, 140), srgb(16, 34, 48)
STRIPE = srgb(104, 84, 52), srgb(138, 118, 82), srgb(48, 36, 20)
SEAFOAM = srgb(142, 164, 146), srgb(176, 192, 176), srgb(76, 92, 80)
BLACK, GOLD, SADDLE = srgb(34, 28, 26), srgb(194, 146, 58), srgb(102, 54, 30)


def cloth(value, colors, seed, hollow=None, gloss=.10):
    """One cloth's row for `clothed`."""
    return value, "cloth", colors, gloss, seed, hollow


def hide(color, seed, value=HIDE, gloss=.36):
    """One leather's row for `clothed`."""
    return value, "hide", color, gloss, seed, None


def brass(seed, color=GOLD, value=METAL):
    """One metal's row for `clothed`."""
    return value, "metal", color, .85, seed, None


def trouser_paint(colors, seed, *more):
    """The painter of trousers in `colors`, with other stuffs' rows."""
    return partial(clothed, looks=(cloth(CLOTH, colors, seed + 20, partial(trouser_pits, seed=seed)), *more))


def shirt_paint(colors, seed, *more):
    """The painter of a shirt in `colors`, with other stuffs' rows."""
    return partial(clothed, looks=(cloth(CLOTH, colors, seed + 20, partial(shirt_pits, seed=seed)), *more))


def boot_paint(color, seed, sole=BLACK, gloss=.45):
    """The painter of plain leather boots."""
    return partial(clothed, looks=(hide(color, seed, CLOTH, gloss), hide(sole, seed + 5, WOUND, .2)))


def buttons(brush, heights, ease, across=0.0, size=.42, material=METAL, hung=False):
    """A row of round buttons, on what is `hung` from the hips or on close cloth."""
    for high in heights:
        spot = cuts.on_robe((across, high), ease) if hung else sat_on((across, high), ease, soften=1.6)
        brush.ball(spot, (size, .7 * size, size), k=.06, material=material)


def placket(brush, low, high, wide=1.1, ease=1.5):
    """The doubled strip down a blouse that its buttons sit on."""
    x, y, z = brush.points.T
    inside = np.maximum.reduce([np.abs(x) - wide, low - z, z - high, 2 - y])
    lay(brush, inside, ease + stitched(np.abs(x) - wide + .25, z), thick=.4, soften=1.6, material=CLOTH)


def off_shoulder(brush):
    """Iszara's short blouse: a wide neck with a turned collar, gathered short sleeves, a gathered hem under the breast."""
    points = brush.points
    x, y, z = points.T
    side = np.abs(x)
    before, wide = smoothstep(-6, 4, y), np.minimum(side, 15)
    neck = z - (105.0 + .006 * wide ** 2) * before - (107.2 - .08 * wide) * (1 - before)
    place, gap = down_arm(points)
    inside = np.maximum.reduce([86.6 - z, sleeve_gap(points, 9.5), neck + 1.2])
    arm = smoothstep(12, 17, side) * (gap < 13)
    ruffle = folds(points, (1, .3, 0), 1.3, 7, .35, 801) * np.maximum(smoothstep(90, 87, z) * (1 - arm), arm * smoothstep(6, 9, place))
    body = folds(points, (1, 0, .12), 3.0, 14, .50, 803) + folds(half(points), (.42, 0, -.9), 2.6, 7.5, .5, 800) * arm
    room = 1.2 + .8 * arm * np.sin(np.clip(place / 9.5, 0, 1) * np.pi) + .35 * np.exp(-((z - 90) / 2.5) ** 2) * (1 - arm)
    lay(brush, inside, room + .7 * body + ruffle + hemmed(inside, .6), material=CLOTH, wall=cuts.side_wall(points, 9.5))
    collar = np.abs(neck + 2.2) - 2.2
    lay(brush, collar, 1.95 + .3 * soft(points, 4, 805, 2) + stitched(collar + .5, x + z), thick=.4, soften=1.8, material=CLOTH)


def cropped(brush):
    """Falicia's green top: capped sleeves, a deep neck, gathered under the breast."""
    points = brush.points
    x, y, z = points.T
    place, gap = down_arm(points)
    inside = np.maximum.reduce([87.4 - z, sleeve_gap(points, 9.0), neck_gap(points, 111.4, 2.2), np.where(y > -1, .40 * (z - 98) * smoothstep(-1, 5, y) - np.abs(x), -9)])
    gathers = pits(points, (1, 0, .05), 1.8, 9, 811) * -.35 * smoothstep(97, 88, z) + folds(points, (1, 0, .2), 3.2, 12, .35, 812)
    band = .26 * smoothstep(90.8, 89.4, z) * (np.abs(x) < 17)
    laces = seamed(x, .14, .2) * (y > 0) * (z < 96)
    lay(brush, inside, 1.1 + gathers * smoothstep(89.4, 92.0, z) + band + laces + hemmed(inside, .6) + .03 * soft(points, .7, 813, 2), material=CLOTH, wall=cuts.side_wall(points, 9.0), hollow=LINED)


def dress(brush):
    """The women's blue bodice with a high neck and elbow sleeves, over a long gathered skirt."""
    points = brush.points
    cuts.blouse(brush, 820, 80.0, 25.0, neck=(113.0, 1.6), full=.9, ease=.9)
    x, _, z = points.T
    around = np.arctan2(x / cuts.OVAL, points[:, 1] + .6)
    pleats = .55 * np.cos(around * 26 + 1.2 * soft(points, 9, 826, 2)) * smoothstep(83, 62, z) + cuts.fallen(points, 3.4, 26, .7, 827) * smoothstep(80, 62, z)
    inside = np.maximum.reduce([30.6 + .5 * soft(points, 12, 828, 2) - z, z - 83.4, cuts.off_arms(points)])
    lay(brush, inside, 1.2 + pleats + hemmed(inside, 1.6), thick=.5, material=SECOND, skin=cuts.gowned(points, .12, top=86))


def apron_lines(points):
    """The outlines of an apron: its bib, the straps that go over the shoulders and cross behind, and its skirt with round corners."""
    x, y, z = points.T
    bib = np.maximum.reduce([np.abs(x) - 6.6 - .05 * np.clip(100 - z, 0, 24), 82 - z, z - 100.5, 1 - y])
    before = np.maximum(np.abs(np.abs(x) - 5.6 - .29 * (z - 99.5)) / 1.04 - .95, 98 - z)
    behind = np.minimum(*(np.abs(sign * x - 9.2 + .42 * (111.6 - z)) / 1.08 - .95 for sign in (1, -1)))
    straps = np.maximum(np.where(y > -2, before, np.maximum(behind, 82 - z)), np.abs(x) - 11.5)
    out = np.abs(around(points)) - 14.5
    corner = np.hypot(np.maximum(out + 6, 0), np.maximum(46 - z, 0)) - 6
    skirt = np.maximum.reduce([out, cuts.off_arms(points), z - 83.0, np.where(z < 46, corner, -9), 39.6 + .4 * soft(points, 9, 840, 2) - z, 1 - y])
    return bib, straps, skirt


def apron(brush):
    """A sacking pinafore: a soft bib, a band tied in a bow behind, and a gathered skirt with two pockets, a spoon and a knife in them."""
    points = brush.points
    x, _, z = points.T
    bib, straps, skirt = apron_lines(points)
    hung, fallen = cuts.gowned(points, .14, top=86), cuts.gowned(points, cuts.CLING, top=98)
    gathers = folds(points, (1, 0, .03), 2.2, 26, .8, 841) * smoothstep(82, 70, z) + .3 * np.cos(around(points) * 2 * np.pi / 1.7) * smoothstep(68, 81, z)
    lay(brush, skirt, 2.2 + .8 * smoothstep(80, 62, z) + gathers + hemmed(skirt, 1.0), thick=.45, material=WOUND, skin=hung)
    lay(brush, bib, 2.5 + folds(points, (1, 0, .15), 3.4, 15, .55, 843) + hemmed(bib, .8), thick=.45, material=WOUND, skin=fallen)
    lay(brush, straps, 2.2 + stitched(straps + .3, z), thick=.4, soften=2.0, material=WOUND)
    pocket = np.maximum.reduce([np.abs(np.abs(x) - 5.2) - 3.3, 55.0 - z, z - 63.4, 1 - points[:, 1]])
    lay(brush, pocket, 3.5 + gathers + .22 * smoothstep(62.2, 62.6, z) + stitched(pocket + .4, x + z), thick=.5, material=WOUND, skin=hung)
    band = np.maximum(np.abs(z - 83.0) - 1.1, np.abs(x) - 18.5)
    lay(brush, band, 2.7 - 1.2 * smoothstep(83.0, 84.1, z) * smoothstep(0, .8, np.minimum(bib, straps)) + .06 * soft(points, 3, 842, 2) + stitched(band + .3, around(points)), thick=.6, soften=2.4, material=WOUND, k=.1)
    bow(brush, sat_on((0, 82.8), 3.2, soften=2.4, behind=True))
    for across, size in ((-5.6, 1.05), (4.8, .5)):
        spot = np.array((across, ahead(across, 64.5, 4.3, 3.0), 65.6))
        brush.tube((spot + (0, 0, -3), spot), .34, k=.06, smooth=False, material=METAL)
        brush.ball(spot + (0, 0, .5), (size, .34, 1.3), k=.12, material=METAL)


def bow(brush, knot):
    """A bow of the apron's strings at `knot`, its ends hanging against the skirt."""
    brush.ball(knot, (.85, .6, .8), k=.2, material=WOUND)
    for sign in (1, -1):
        loop = [knot + (across * sign, back, up) for across, back, up in ((.3, 0, .1), (2.2, -.3, 1.0), (3.6, 0, .1), (2.2, -.1, -.9), (.3, 0, -.1))]
        brush.tube(loop, (.38, .5, .5, .5, .38), k=.15, material=WOUND)
        end = [np.array(((.6 + .28 * drop) * sign, -ahead((.6 + .28 * drop) * sign, 82 - drop, 0, behind=True), 82.0 - drop)) for drop in (0, 4, 8, 11)]
        brush.tube([knot, *(np.array((at[0], min(knot[1], -abs(at[1]) - 2.6), at[2])) for at in end[1:])], (.45, .62, .66, .7), k=.2, material=WOUND)


DRESS_LOOKS = (cloth(CLOTH, AZURE, 850, partial(shirt_pits, seed=820)), cloth(SECOND, NAVY, 851), cloth(WOUND, SACK, 852), brass(853, srgb(150, 148, 142)))


def coat_inside(points):
    """The outline of Tobias's long coat: open before, wider apart below, split behind."""
    x, y, z = points.T
    gape = np.where(y > 0, 4.4 + .10 * np.clip(76 - z, 0, 40) + .10 * np.clip(z - 92, 0, 30) - np.abs(x), -9)
    split = np.where((y < 0) & (z < 62), .3 + .03 * (62 - z) - np.abs(x), -9)
    return np.maximum.reduce([40.5 + .5 * soft(points, 12, 860, 2) - z, gape, split, sleeve_gap(points, WRIST), neck_gap(points, 112.4, 2.4)])


def coat_shirt(brush):
    """The pale shirt under the coat."""
    cuts.blouse(brush, 865, 73.0, 8.0, neck=(111.6, 2.4), vee=(103.0, .35), under=np.full(len(brush.points), -.5), material=SECOND)


def lapel_edge(points):
    """How far places lie outside the outer edge of the coat's lapels."""
    x, _, z = points.T
    return np.abs(x) - 4.4 - .10 * np.clip(z - 92, 0, 30) - 5.8 * smoothstep(82, 106, z)


def long_coat(brush):
    """Tobias's long green coat, lined and heavy, with a turned collar and lapels edged in gold."""
    points = brush.points
    x, y, z = points.T
    inside, (place, _), skin = coat_inside(points), down_arm(points), cuts.gowned(points, .08)
    arm = cuts.upper_arm(points)
    drape = cuts.fallen(points, 4.4, 30, .9, 861) * smoothstep(84, 58, z) + folds(points, (1, 0, .25), 3.6, 17, .45, 862) * smoothstep(110, 88, z)
    sleeve = folds(half(points), (.42, 0, -.9), 2.8, 8, .45, 863) * (.4 + np.exp(-((place - 21) / 8) ** 2))
    back = seamed(x, .10) * (y < 0) + seamed(np.abs(x) - 8.6 - .05 * (z - 90), .08) * (y < 0)
    room = cuts.over_gloves(cuts.over_hips(points, 2.3 + (1 - arm) * drape + arm * (.6 + sleeve), 2.9 + .5 * whose()), arm, place) + .5 * smoothstep(66, 54, z) + back + .10 * braid(points, inside, place, arm)
    lay(brush, inside, room + .04 * soft(points, .6, 864, 2), thick=.55, material=CLOTH, skin=skin, hollow=LINED)
    across, outer = np.abs(x) - (4.4 + .10 * np.clip(z - 92, 0, 30)), cuts.over_cloth(points, lapel_edge)
    lapel = np.maximum.reduce([outer, -across, 84 - z, z - 111, 1 - y, armhole(points) + 1.4])
    lay(brush, lapel, 3.05 + .12 * smoothstep(-.7, -.6, outer), thick=.5, soften=2.4, material=WOUND)


def coat_pits(points):
    """0 to 1 in the hollows of the coat's folds."""
    return np.clip(-2.6 * cuts.fallen(points, 4.4, 30, .5, 861), 0, 1)


def braid(points, inside, place, arm):
    """1 on the gold braid round the coat's cuffs, 0 elsewhere."""
    return arm * smoothstep(-1.25, -1.1, inside) * (place > WRIST - 3)


def coat_paint(points, material):
    """(red, green, blue, gloss) of the coat, its gold braid and the shirt."""
    x, y, z = points.T
    rows = clothed(points, material, (cloth(CLOTH, COAT, 870, coat_pits),
                                      cloth(SECOND, FROST, 871, partial(shirt_pits, seed=865)), cloth(WOUND, COAT, 872), brass(873)))
    place, gap = down_arm(points)
    arm = cuts.upper_arm(points)
    on_lapel = (np.abs(material - WOUND) < .12) * smoothstep(-.7, -.6, cuts.over_cloth(points, lapel_edge))
    gold = np.maximum(on_lapel, braid(points, coat_inside(points), place, arm) * (material < .12))[:, None]
    return rows * (1 - gold) + np.array((*GOLD * .8, .35)) * gold


#: (height, how far off his skin, off hers) of the laces of Crendal's shirt: any farther out they float and are lost.
LACES = (103.0, 1.40, 1.30), (96.6, 1.32, .84), (90.2, 1.32, .95), (83.8, 1.06, .70)


def laced(brush):
    """Three crossed laces of cord down Crendal's shirt."""
    for high, *eases in LACES:
        for sign in (1, -1):
            ends = [sat_on((turn * sign, high + 1.1 * turn), eases[whose()], soften=1.6) for turn in (-1, 1)]
            brush.tube((ends[0], (ends[0] + ends[1]) / 2 + (0, .16, 0), ends[1]), .26, k=.06, smooth=False, material=SECOND)


def knitted(brush):
    """Favis's jerkin: thick knitting in bands, with a deep neck, over a claret shirt with elbow sleeves."""
    points = brush.points
    x, y, z = points.T
    inside = np.maximum.reduce([armhole(points), 71.6 - z, neck_gap(points, 110.6, 2.4), np.where(y > -1, .34 * (z - 93.5) * smoothstep(-1, 5, y) - np.abs(x), -9)])
    bands = .16 * np.cos(z * 2 * np.pi / 3.2 + .5 * soft(points, 7, 880, 2)) + .05 * np.cos(x * 2 * np.pi / .62) * np.cos(z * 2 * np.pi / .55)
    creases = folds(points, (.35, 0, 1), 3.2, 12, .4, 881) * smoothstep(92, 78, z)
    lay(brush, inside, cuts.over_hips(points, 1.9 + .8 * np.exp(-((z - 85) / 8) ** 2) + bands + creases, 2.85) + hemmed(inside, .9), thick=.5, material=SECOND, skin=cuts.gowned(points, 0, 1.8), wall=cuts.side_wall(points))


def knitted_paint(points, material):
    """(red, green, blue, gloss) of the claret shirt and the banded jerkin."""
    rows = clothed(points, material, (cloth(CLOTH, CLARET, 885, partial(shirt_pits, seed=875)), cloth(SECOND, STRIPE, 886)))
    dark = (np.abs(material - SECOND) < .12) * smoothstep(-.1, .6, -np.cos(points[:, 2] * 2 * np.pi / 3.2 + .5 * soft(points, 7, 880, 2)))
    rows[:, :3] *= 1 - .38 * dark[:, None]
    return rows


def rolled_legs(brush):
    """Favis's blue trousers, rolled up over the ankle."""
    cuts.trousers(brush, 13.5, 890, blouse=0, ease=1.0, band=0, tuck=36, material=CLOTH)
    z = brush.points[:, 2]
    roll = np.maximum(z - 17.0, 13.0 - z)
    lay(brush, roll, .72 + .12 * np.cos((z - 15) * 2.4) + folds(half(brush.points), (0, .3, 1), 1.6, 6, .12, 895), thick=.6, soften=1.8, material=CLOTH)


def shoes(brush):
    """Low plain shoes with a tongue."""
    points = brush.points
    y, z = points[:, 1], points[:, 2]
    cuts.boots(brush, z - 6.6 + .10 * np.clip(y - 2, 0, 9), 900, ease=.75, slack=0.0, high=10)


def head_cloth(brush):
    """A claret cloth tied tight over the head, knotted behind."""
    points = brush.points
    x, y, z = points.T
    rim = 125.4 + .24 * np.clip(y, 0, 9) + 1.0 * np.clip(y + .5, -5, 0)
    inside = np.maximum(rim - z, np.where(z < 114, 9.0, -9))
    creases = folds(points, (.3, 1, .3), 1.8, 9, .30, 911) * smoothstep(-9, -3, -np.abs(y + 6)) + folds(points, (.2, .5, 1), 1.7, 11, .28, 912)
    gathers = pulled_from(points, (0, -7, 120.6), 9, 9, .3, 913) * (y < 0)
    lay(brush, inside, .8 + creases + gathers + .12 * smoothstep(-.8, -.6, inside), thick=.4, soften=1.6, material=CLOTH)
    knot = sat_on((0, 120.6), 1.1, soften=1.6, behind=True)
    brush.ball(knot, (1.25, .75, 1.0), k=.5, material=CLOTH)
    for lean, start, end in ((.16, .55, 113.8), (-.24, -.5, 115.3)):
        drop = np.clip(120.6 - z, 0, 9)
        off = np.abs(x - start - lean * drop - .25 * np.sin(.8 * drop)) - .55 - .75 * smoothstep(0, 5, drop)
        tail = np.maximum.reduce([off, z - 120.6, end + .5 * (x - start - lean * drop) - z, y])
        lay(brush, tail, 1.15 + 1.3 * smoothstep(118, 114.5, z) + .22 * np.cos(2.6 * (x - lean * drop)) + folds(points, (1, 0, .1), 1.1, 8, .25, 914), thick=.4, soften=2.2, material=CLOTH)


#: The middle of the head a turban is wound about, and its half axes.
CROWN, DOME = (0, 1.7, 125.0), (5.6, 7.5, 6.9)
#: The turns of a turban from the lowest layer up: (height before the brow, rise to the side, half its width).
TURNS = (126.4, -.06, 1.8), (132.0, .10, 1.9), (130.6, -.32, 1.7), (130.0, .36, 1.7), (128.3, -.42, 1.7), (127.8, .46, 1.7)


def wraps(points):
    """(how far off the head a turban's cloth lies, 1 in the creases between its turns to 0 on top of them)."""
    x, y, _ = points.T
    pleat = np.abs(np.sin((x + .12 * y + .5 * soft(points, 6, 921, 2)) * np.pi / 2.6))
    room, crease = 1.15 + .3 * pleat, 1 - pleat
    for level, (high, lean, wide) in enumerate(TURNS):
        across = (points[:, 2] - high - lean * x + .10 * (8 - y) - .3 * soft(points, 7, 930 + level, 2)) / wide
        swell = np.sqrt(np.clip(1 - across ** 2, 0, 1))
        turn = 1.1 + .1 * level + 1.0 * swell
        above = (np.abs(across) < 1) & (turn > room)
        room, crease = np.where(above, turn, room), np.where(above, smoothstep(.75, .1, swell), crease)
    crown = smoothstep(4.5, 1.8, np.hypot(x, y - CROWN[1])) * (points[:, 2] > CROWN[2])
    return room * (1 - crown) + 1.6 * crown, crease * (1 - crown)


def creased(points):
    """0 to 1 in the creases between a turban's turns."""
    return wraps(points)[1]


def turban(brush):
    """Avik's turban: a long cloth laid in pleats over the crown and wound about the head, its turns crossing over the brow under a red stone."""
    points = brush.points
    x, y, z = points.T
    inside = np.maximum(125.0 + .26 * np.clip(y, -9, 0) + .05 * np.abs(x) - z, np.where(z < 114, 9.0, -9))
    rim = smoothstep(-3.2, -.4, inside)
    skin = rounded(points, CROWN, DOME) * (1 - rim) + beside(points, softness=1.6) * rim
    lay(brush, inside, wraps(points)[0] * (1 - .7 * rim) + folds(points, (.1, .1, 1), .9, 10, .16, 922), thick=1.6, material=CLOTH, skin=skin)
    way = np.linspace(4, 16, 240)
    front = np.column_stack([np.zeros(240), way, np.full(240, 128.6)])
    spot = front[np.argmax(rounded(front, CROWN, DOME) > 2.4)]
    brush.ball(spot, (1.15, .5, 1.5), k=.1, material=METAL)
    brush.ball(spot + (0, .35, 0), (.72, .45, 1.0), k=.05, material=HIDE)


def loincloth(brush):
    """Avik's short linen breeches, wound and tucked about the hips."""
    points = brush.points
    x, y, z = points.T
    cuts.trousers(brush, 48.0, 930, high=79.0, ease=1.25, blouse=0, band=.1, fly=False, material=CLOTH)
    cuts.sash(brush, 75.9, 5.6, 935, ease=1.2, material=CLOTH)
    drape = np.maximum.reduce([np.abs(x - 1.0) - 4.2 + .10 * (74 - z), z - 73.3, 57.5 - z, 1 - y])
    tucked = .9 * smoothstep(62, 68, z) - .9 * smoothstep(70.8, 73.3, z)
    lay(brush, drape, 1.7 + tucked + folds(points, (1, 0, .15), 1.7, 11, .30, 936), thick=2.6, soften=3.0, material=CLOTH)


STONE = srgb(150, 20, 18)
YAELI_TOP = partial(cuts.blouse, seed=700, low=70, end=24.0, vee=(102.5, .36), roll=3.6), partial(placket, low=83.5, high=102, ease=1.15), partial(buttons, heights=np.arange(85.6, 102.0, 4.4), ease=1.6)
YAELI_LEGS = partial(cuts.trousers, low=28.4, seed=720, blouse=0, tuck=36, high=82.0), partial(cuts.girt, wide=1.4, middle=79.6, ease=1.3)
ISZARA_LEGS = partial(cuts.trousers, low=28.4, seed=740, blouse=0, tuck=36, high=79.6), partial(cuts.sash, middle=79.4, wide=4.8, seed=745, ease=1.25)
FALICIA_LEGS = (partial(cuts.trousers, low=28.4, seed=760, blouse=0, tuck=36, high=82.0),)
TOBIAS_LEGS = partial(cuts.trousers, low=28.4, seed=770, blouse=0, tuck=38), partial(cuts.girt, wide=1.9, clasp=(2.4, 2.4))
CRENDAL_TOP = partial(cuts.blouse, seed=780, low=70, end=24.5, neck=(111.0, 2.4), vee=(105.5, .5), roll=3.6), laced
CRENDAL_LEGS = partial(cuts.trousers, low=28.4, seed=790, blouse=0, tuck=36), partial(cuts.girt, wide=2.8, clasp=(2.6, 2.6))
FAVIS_TOP = partial(cuts.blouse, seed=875, low=73, end=19.0, roll=2.4), knitted
FAVIS_LEGS = rolled_legs, partial(cuts.girt, wide=1.6, clasp=(1.8, 1.7))
RIDING_BOOTS = (partial(cuts.tall_boots, high=33.0, seed=940, cuff=6.0, ease=1.0, slack=.2),)
PLAIN_BOOTS = (partial(cuts.tall_boots, high=32.5, seed=950, cuff=2.2),)
GRAY_BOOTS = (partial(cuts.tall_boots, high=33.0, seed=960, cuff=5.0, ease=1.0, slack=.2),)
ISZARA_TOP, FALICIA_TOP, WOMAN_DRESS, TOBIAS_COAT = (off_shoulder,), (cropped,), (dress, apron), (coat_shirt, long_coat, partial(buttons, heights=(75.0, 70.0, 65.0), ease=4.05, across=-6.6, size=.62, hung=True))
SHOES, HEAD_CLOTH, TURBAN, LOINCLOTH = (shoes,), (head_cloth,), (turban,), (loincloth,)

PAINTS = {
    "yaeli_top": shirt_paint(FROST, 700, brass(702, srgb(170, 168, 160))),
    "yaeli_legs": trouser_paint(RUST, 720, hide(BLACK, 722)),
    "iszara_top": shirt_paint(LINEN, 800),
    "iszara_legs": trouser_paint(POPPY, 740, cloth(WOUND, SEAFOAM, 742)),
    "falicia_top": shirt_paint(FERN, 810),
    "falicia_legs": trouser_paint(SLATE, 760),
    "dress": partial(clothed, looks=DRESS_LOOKS),
    "tobias_coat": coat_paint,
    "tobias_legs": trouser_paint(TAN, 770, hide(SADDLE, 772), brass(773)),
    "crendal_top": shirt_paint(CLARET, 780, cloth(SECOND, SACK, 782)),
    "crendal_legs": trouser_paint(DENIM, 790, hide(srgb(84, 66, 38), 792), brass(793)),
    "favis_top": knitted_paint,
    "favis_legs": trouser_paint(DENIM, 890, hide(srgb(44, 50, 70), 892), brass(893, srgb(170, 170, 168))),
    "shoes": boot_paint(srgb(44, 46, 58), 905),
    "head_cloth": shirt_paint(CLARET, 915),
    "turban": partial(clothed, looks=(cloth(CLOTH, SACK, 925, creased), brass(926), (HIDE, "metal", STONE, .95, 927, None))),
    "loincloth": trouser_paint(SACK, 930),
    "riding_boots": boot_paint(srgb(92, 42, 26), 945),
    "olive_boots": boot_paint(srgb(78, 62, 34), 947),
    "crimson_boots": boot_paint(srgb(98, 20, 42), 955),
    "red_boots": boot_paint(srgb(140, 24, 20), 957),
    "tan_boots": boot_paint(srgb(122, 66, 30), 959),
    "gray_boots": boot_paint(srgb(112, 114, 118), 965),
}
