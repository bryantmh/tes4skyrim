"""The cuts most people's clothes share: shirts, sleeveless coats, trousers, boots and gloves, each drawn to measure.

Every cut lays one garment's cloth; colors and trimmings belong to the person's own module.
See: docs/commentary/assets_redguard_visual_overhaul.md#wardrobe
"""
from functools import partial

import numpy as np

from cage_sculpt import smoothstep
from grain import soft
from wardrobe.figure import CLING, HIGHER, TALL, beside, draped, flank, girth_at, whose
from wardrobe.tailor import HOLLOW, buckle, belt, down_arm, down_leg, edge, folds, framed, half, hemmed, lay, pits, pulled_from, sat_on, seamed, stitched

#: Where the wrist lies down the arm, measured from the shoulder.
WRIST = 38.6
#: Below this height a shirt lies flat, to go into whatever is worn below it.
GATHERED = 78.5
#: How much nearer the middle a woman's armholes are cut.
NARROWER = 1.5
#: How much farther in still her armholes begin on the shoulder: right at the joint, or a step is left above the armpit.
SEAT = 1.4
#: How far past the flank a sleeveless garment goes under the arm.
PIT = 2.1
#: How far from the middle of the arm a sleeveless garment is cut away, for a shirt's sleeve to come out.
ARM_ROOM = 6.5
#: How far off the skin a coat hangs over the hips: trousers of ours lie up to 2 units off it.
HIPS = 2.9
#: The least that wide sleeves lie off the forearm, and that breeches blousing over boots lie off the calf.
GLOVED, BLOUSED = 2.9, .65
#: How much wider than deep a skirt is.
OVAL = 1.55


def neck_gap(points, low, deep):
    """How far inside the neck's opening places are, below zero under it: a slanting ring round the neck."""
    x, y, z = points.T
    return z - (low + deep * np.clip((-y - 2) / 7, -1.4, 1)) - .10 * np.abs(x)


def side_room(z):
    """How far out to the side cloth on the trunk may lie under the arms, at the heights `z`."""
    return np.interp(z, np.arange(TALL), flank(whose())) + PIT + .3 * np.clip(90 - z, 0, 8) + .35 * np.clip(z - 94, 0, 8)


def side_wall(points, end=0, closer=0.0):
    """How far past the room under the arms, or `closer` in, places on the trunk and beyond a sleeve's `end` are."""
    z = points[:, 2]
    past = np.abs(points[:, 0]) - side_room(z) + closer
    return np.where((z > 80) & (z < 102) & (down_arm(points)[0] > end), past, -99.0)


def sleeve_gap(points, end):
    """How far beyond the end of the sleeve places on the arms are; far inside elsewhere."""
    place, gap = down_arm(points)
    z = points[:, 2]
    out = 12 + 1.8 * smoothstep(102, 98, z) + 6.2 * smoothstep(90, 72, z)
    out = np.where((z > 80) & (z < 102), np.maximum(out, side_room(z)), out)
    return np.where((gap < 13) & (np.abs(points[:, 0]) > out), place - end, -9)


def sleeve(points, start, end):
    """The outline of a sleeve alone, from `start` to `end` down either arm; under the arm it reaches just into the trunk's cloth."""
    (place, gap), z = down_arm(points), points[:, 2]
    high = smoothstep(92, 103, z)
    border = (side_room(z) - .6) * (1 - high) + 13 * high
    return np.where(gap < 13, np.maximum.reduce([place - end, start - place, border - np.abs(points[:, 0])]), 9.0)


def off_arms(points):
    """Above zero on the arms and the hands, for skirts to keep off them."""
    return np.where(beyond(points) > 0, 9.0, -9)


def beyond(points):
    """How far out past the sides of a skirt places are: close in beside the hands, free to spread below them."""
    z = points[:, 2]
    return np.abs(points[:, 0]) - 18.5 - .25 * np.clip(80 - z, 0, 18) - .6 * np.clip(62 - z, 0, 40)


def armhole(points):
    """How far inside a sleeveless garment's armholes places are: straight down from the shoulder's point to the armpit."""
    side, z = np.abs(points[:, 0]) + NARROWER * whose(), points[:, 2]
    place, gap = down_arm(points)
    under = np.where(place > -4, smoothstep(-3, 7, place), 0)
    hole = np.maximum(ARM_ROOM * under - gap, np.minimum(9.4 * under - gap, side - 15.4))
    return np.maximum.reduce([np.where(z > 95, side + SEAT * whose() + .10 * (z - 103) - 16.0, -9), hole, beyond(points)])


def snug(points):
    """How much of its looseness a sleeveless garment keeps: little at the armholes."""
    return 1 - .7 * smoothstep(-4.0, -.3, armhole(points))


def shirt(brush, inside, end, seed, roll=0.0, full=1.0, under=None, low=70, ease=.75, tight=99.0, material=0.0, hollow=HOLLOW):
    """Loose cloth over the trunk and the arms: blousing at the waist, crushed at the elbow, rolled up over the last `roll`.

    `inside` is its outline, `end` where its sleeves end, `under` the outline of what is worn over it, `low` its hem; beyond
    `tight` down the arm the sleeves lie close, to go into gloves.
    """
    points = brush.points
    x, _, z = points.T
    place, gap = down_arm(points)
    arm, side, way = upper_arm(points), half(points), np.array((.42, 0, -.90))
    crush = np.exp(-((place - 21) / 8) ** 2) + .55 * smoothstep(8, 0, place) + .5 * smoothstep(end - 9, end - 2, place) * (roll == 0)
    sleeve = folds(side, way, 2.6, 7.5, .62, seed) * (.35 + crush) + folds(side, (.9, 0, .42), 3.4, 13, .35, seed + 1)
    if roll:
        rolled = smoothstep(end - roll - .9, end - roll + .6, place)
        sleeve = (1 - rolled) * sleeve + rolled * (.9 + .30 * np.cos((end - place) * 2 * np.pi / 2.3) + .28 * folds(side, way, 1.8, 6, 1.0, seed + 2))
    body = folds(points, (1, 0, .12), 3.0, 17, .50, seed + 3) * smoothstep(112, 90, z)
    body = body * (1 - .6 * smoothstep(94, 86, z)) if whose() else body
    body += (.3 if whose() else 1) * folds(points, (.2, 0, 1), 2.6, 8, .5, seed + 4) * smoothstep(low + 20, low + 8, z)
    fall = arm * sleeve + (1 - arm) * body
    room = ease + arm * full * (.75 + .55 * np.sin(np.clip(place / end, 0, 1) * np.pi))
    room += 0 if whose() else .25 * smoothstep(low + 22, low + 8, z) * (1 - arm)
    close = arm * smoothstep(tight, tight + 3.5, place)
    fall, room = fall * (1 - .9 * close), room * (1 - close) + .80 * close
    collar = .22 * smoothstep(-2.4, -1.2, inside) * (z > 91) * (1 - arm)
    if under is not None:
        fall *= 1 - .8 * smoothstep(.5, -1.5, under)
    flat = GATHERED + HIGHER * whose()
    gathered = np.maximum(arm, smoothstep(flat, flat + 6, z))
    fall, room = fall * gathered, .25 + (room - .25) * gathered
    lay(brush, inside, room + fall + collar + hemmed(inside, .9) * (1 - arm) + .03 * soft(points, .8, seed + 6, 2), material=material, hollow=hollow, wall=side_wall(points, end))


def blouse(brush, seed, low, end, neck=(111.0, 2.4), vee=None, **how):
    """A shirt down to `low` with sleeves to `end`, its neck a ring at `neck` or cut down to (its point's height, how fast it widens) of `vee`."""
    x, y, z = brush.points.T
    pieces = [low - z, sleeve_gap(brush.points, end), neck_gap(brush.points, *neck)]
    if vee:
        pieces.append(np.where(y > -1, vee[1] * (z - vee[0]) * smoothstep(-1, 5, y) - np.abs(x), -9))
    shirt(brush, np.maximum.reduce(pieces), end, seed, low=low, **how)


def stiff(brush, shape, k, material):
    """Join a piece that stands by itself, given by how far outside it places are."""
    near = np.flatnonzero(shape < 20)
    brush.clay.blend(near, (shape[near] * brush.size).astype(np.float32), k * brush.size, material=material)


def over_cloth(points, shape, soften=2.4):
    """How far places lie outside `shape(points)` as measured along the cloth, whichever way it faces there."""
    slopes = [np.column_stack([of(points + step) - of(points - step) for step in .2 * np.eye(3)]) / .4 for of in (shape, partial(beside, softness=soften))]
    way = slopes[1] / np.maximum(np.linalg.norm(slopes[1], axis=1, keepdims=True), 1e-6)
    along = slopes[0] - way * (slopes[0] * way).sum(1, keepdims=True)
    return shape(points) / np.maximum(np.linalg.norm(along, axis=1), .2)


def wound(brush, seed, material):
    """A long scarf wound twice about the neck in a loose roll, resting on the shoulders."""
    points = brush.points
    x, y, z = points.T
    turn, far = np.arctan2(x, y + 2), np.hypot(x, 1.1 * (y + 2))
    for wide, drop, lean, twist in ((8.7, 1.9, .42, 1.5), (7.5, 0, .32, -2.0)):
        middle = 113.7 - drop - .3 * whose() - lean * np.clip(y + 2, -1, 9)
        out, up = far - wide - .3 * soft(points, 6, seed, 1), .72 * (z - middle)
        roll = np.hypot(out, up) - 1.75 + .34 * np.abs(np.sin(2.5 * np.arctan2(up, out) + twist * turn + .7 * soft(points, 5, seed + 1, 2)))
        stiff(brush, .8 * roll, .04, material)


def set_in(points):
    """How far down the arm from the seam of a set-in sleeve places are; below zero on the trunk."""
    away = np.abs(points[:, 0]) - .16 * np.clip(98 - points[:, 2], 0, 40)
    return np.where(down_arm(points)[1] < 13, away - 14.5, -9.0)


def upper_arm(points):
    """1 on the arms from the shoulder's point down, 0 on the trunk."""
    return smoothstep(-2.5, 2.5, set_in(points))


def robe(brush, seed, low, end, neck=(111.6, 2.4), spread=.08, bell=0.0, gape=None, ease=1.8, drape=1.0, lift=0.0, over=False, material=0.0, lining=False, hollow=HOLLOW, thick=.5):
    """Long loose cloth to `low` with sleeves to `end` (none where it is 0) that widen by `bell`, open before by `gape(points)` if given.

    It is `over` when trousers are worn under it; its sleeves are a thin `lining` when others are laid over them. Open over
    nothing but trousers its inner side is made all the way up, `hollow`; over a robe it is `thick` enough to lie on that.
    """
    points = brush.points
    x, y, z = points.T
    (place, _), arm = down_arm(points), upper_arm(points)
    pieces = [low + .4 * soft(points, 12, seed, 2) - z, sleeve_gap(points, end) if end else armhole(points), neck_gap(points, *neck)]
    if gape is not None:
        pieces.append(np.where(y > 0, gape(points) - np.abs(x), -9))
    inside = np.maximum.reduce(pieces)
    fall = fallen(points, 4.2, 34, 1.0, seed + 1) * smoothstep(86, 58, z) + folds(points, (1, 0, .2), 3.4, 17, .5, seed + 2) * smoothstep(110, 86, z)
    fall += folds(points, (.3, 0, 1), 3.0, 11, .35, seed + 3) * np.exp(-((z - 82) / 7) ** 2)
    sleeve = folds(half(points), (.42, 0, -.9), 3.0, 9, .55, seed + 4) * (.45 + .45 * np.exp(-((place - 21) / 8) ** 2))
    room = over_gloves(ease + (1 - arm) * drape * fall + arm * (.5 + sleeve * drape + bell * smoothstep(10, max(end, 11), place)), arm, place)
    room = room * (1 - arm) + 1.0 * arm if lining else room
    lay(brush, inside, (over_hips(points, room) if over else room) + hemmed(inside, 1.0) + lift + seamed(set_in(points), .08) + .04 * soft(points, .7, seed + 5, 2), thick=thick, material=material, skin=gowned(points, spread), wall=side_wall(points, end),
        hollow=hollow)


def over_gloves(room, arm, place):
    """The `room` of cloth whose sleeves lie over gloves: on the `arm`, never lower than GLOVED from the elbow down."""
    return room + np.maximum(GLOVED - room, 0) * arm * smoothstep(13, 23, place)


def over_hips(points, room, least=HIPS):
    """The `room` of cloth that hangs over whatever is worn below, its folds never lower than `least` there."""
    z, floor = points[:, 2], least + .5 * np.clip(room - least + 1, 0, 1) ** 2
    share = smoothstep(94, 82, z - HIGHER * whose())
    return room + np.maximum(floor - room, 0) * share


def fallen(points, across, lengthwise, deep, seed):
    """The height of the folds of cloth that hangs round the body, the same however far out it hangs: none ends in a ledge."""
    turn = np.arctan2(points[:, 0] / OVAL, points[:, 1] + .6)
    ring = np.column_stack([17 * np.sin(turn), 13 * np.cos(turn), points[:, 2]])
    beside_him = smoothstep(.6, .85, np.abs(np.sin(turn)))
    return folds(ring, (1, 0, .05), across, lengthwise, deep, seed) * (1 - beside_him) + folds(ring, (0, 1, .05), across, lengthwise, deep, seed + 7) * beside_him


def robe_pits(points, seed):
    """0 to 1 in the hollows of a robe's folds."""
    return np.clip(-2.6 * fallen(points, 4.2, 34, .5, seed + 1), 0, 1) * smoothstep(90, 70, points[:, 2]) * .8 + .5 * pits(half(points), (.42, 0, -.9), 3.0, 9, seed + 4)


def around(points):
    """How far round the body from the middle of the front places are, in units at the waist."""
    return 15.0 * np.arctan2(points[:, 0] / OVAL, points[:, 1] + .6)


def shirt_pits(points, seed):
    """0 to 1 in the hollows of a shirt's folds."""
    return pits(points, (1, 0, .12), 3.0, 17, seed + 3) * .6 + .5 * pits(half(points), (.42, 0, -.90), 2.6, 7.5, seed)


def trouser_pits(points, seed):
    """0 to 1 in the creases of trousers."""
    return pits(half(points), (.28, .15, 1), 2.7, 9, seed + 3, .8) * smoothstep(68, 56, points[:, 2])


def coat(brush, inside, seed, ease=1.7, flare=0.0, waist=73, lift=0.0, material=.5, hollow=HOLLOW):
    """Heavy cloth cut close: a middle seam and two darts behind, faced edges, soft drag folds, standing out by `flare` below the waist."""
    points = brush.points
    x, y, z = points.T
    back = y < -2
    seams = seamed(x, .10) * back + seamed(np.abs(x) - 8.6 - .05 * (z - 90), .08) * back + seamed(y + 1.5 + .06 * (z - 90)) * (np.abs(x) > 11) * (z < 95)
    cloth = folds(points, (1, 0, .25), 3.6, 17, .50, seed) * smoothstep(106, 84, z)
    cloth += folds(points, (.35, 0, 1), 3.0, 11, .34, seed + 1) * np.exp(-((z - 82) / 9) ** 2)
    facing = .16 * smoothstep(-1.6, -1.4, inside) + stitched(inside + 1.15, x + z) + edge(inside, 1.55, .10, -.08)
    room = ease + flare * smoothstep(waist + 13, waist, z)
    lay(brush, inside, over_hips(points, room + cloth) + seams + facing + lift + .035 * soft(points, .5, seed + 2, 2), thick=.45, material=material, skin=gowned(points, CLING, top=100), hollow=hollow, wall=side_wall(points))


def trousers(brush, low, seed, ease=.85, blouse=1.5, high=79.0, band=.3, fly=True, tuck=0.0, material=0.0):
    """Trousers from the waist to `low`: drawn at the crotch, creased at the knee, blousing by `blouse` over what holds them below.

    Under the height `tuck` they lie close, to go into boots.
    """
    points = brush.points
    x, y, z = points.T
    inside, side, (place, _) = trousers_inside(points, low, high), half(points), down_leg(points)
    crotch = pulled_from(side, (1.0, 5.5, 60), 8, 17, .14, seed + 1) * (y > 0) + pulled_from(side, (2.5, -7.5, 58), 8, 18, .10, seed + 2) * (y < 0)
    creases = folds(side, (.28, .15, 1), 2.7, 9, .60, seed + 3) * (.25 + np.exp(-((z - 36) / 6.5) ** 2) + .2 * np.exp(-((z - 57) / 7) ** 2))
    creases += folds(side, (1, .3, .1), 4.0, 20, .32, seed + 4)
    fork = np.exp(-((z - 60) / 6) ** 2) * smoothstep(5, 1, side[:, 0])
    seat = 2.0 * np.exp(-((z - 60) / 6) ** 2) * smoothstep(0, -4, y)
    creases, crotch = creases * (1 - fork) * (1 - .3 * seat), crotch * (1 - .9 * fork) * (1 - .3 * seat)
    puffed = blouse * smoothstep(low + 14.6, low + 5.6, z)
    puffed, creases = puffed * (BLOUSED + (1 - BLOUSED) * smoothstep(low - .4, low + 3.1, z)), creases * (1 - .5 * np.clip(puffed, 0, 1.5))
    seams = seamed(y + .4, .10) * (side[:, 0] > 8 + .06 * (68 - z)) + seamed(x, .10) * (z > 58)
    front = stitched(x - 1.5 - .045 * (z - 66) ** 2 * (z < 66), z) * (y > 4) * (z > 62) * (z < 75) * fly
    hem = band * smoothstep(low + 2.2, low + 1.8, z) + stitched(z - low - 1.6, place + 5 * np.arctan2(y, side[:, 0] - leg_middle(z)), .09, .05)
    room = (ease + puffed + creases + crotch) * smoothstep(tuck - 1.5, tuck + 3, z) + .95 * smoothstep(tuck + 3, tuck - 1.5, z)
    lay(brush, inside, room + seams + front + hem * (tuck == 0) + .03 * soft(points, .6, seed + 5, 2), thick=.4, soften=1.6 + np.maximum(2.2 * fork, seat), material=material)


def trousers_inside(points, low, high=79.0):
    """The outline of trousers from `high` down to `low`."""
    z = points[:, 2]
    return np.maximum.reduce([z - high, low - z, np.where((np.abs(points[:, 0]) > 17.5) & (z > 60), 1.0, -9)])


def girt(brush, wide=1.5, middle=76.0, ease=1.45, clasp=None, material=.75, clasp_material=1.0):
    """A belt about the waist, `clasp` (how wide and how high) its buckle."""
    points = brush.points
    belt(brush, points[:, 2] - middle, wide, ease, material=material)
    if clasp:
        buckle(brush, sat_on((0, middle), ease + .5, soften=2.4), clasp, material=clasp_material)


def tall_boots(brush, high, seed, cuff=0.0, **how):
    """Plain boots up to `high`, the top `cuff` units of them turned down."""
    z = brush.points[:, 2]
    turned = .35 * smoothstep(high - cuff - .3, high - cuff + .2, z) if cuff else 0.0
    boots(brush, z - high - .12 * brush.points[:, 1], seed, high=high, lift=turned, **how)


def hung(points, spread=.05, female=None, top=80):
    """How far outside what hangs from the height `top` places are: it rests on the hips and falls from there."""
    wide, far = girth_at(draped(whose(female), 0, top, spread), points)
    return .94 * (far - wide)


def gowned(points, spread=.05, soften=2.0, female=None, top=80):
    """The distance long clothes are laid by: the body's own down to the waist, passing below it into what hangs."""
    share = smoothstep(top + 1, top - 5, points[:, 2])
    return beside(points, female, soften) * (1 - share) + np.minimum(hung(points, spread, female, top), beside(points, female, soften)) * share


def on_robe(spot, ease, behind=False, spread=.08, laid=None):
    """The place `ease` off the body at `spot`, (across, height), on a robe or belt `laid` with that `spread`."""
    way = np.linspace(2, 24, 300) * (-1 if behind else 1)
    line = np.column_stack([np.full(300, spot[0]), way, np.full(300, spot[1])])
    return line[np.argmax((laid or gowned)(line, spread) > ease)]


def sash(brush, middle, wide, seed, ease=2.0, female=None, material=.5):
    """A long cloth wound several times about the waist, its turns lying unevenly on each other."""
    points = brush.points
    slant = points[:, 2] + .02 * points[:, 0] + .12 * soft(points, 9, seed, 2) - middle
    turns = .34 * np.abs(np.cos(slant * np.pi / 1.9 - 1.2)) + folds(points, (.1, 0, 1), 1.1, 9, .3, seed + 1)
    turns -= .9 * smoothstep(-1.6, 0, slant - wide / 2)
    lay(brush, np.maximum(np.abs(slant) - wide / 2, np.abs(points[:, 0]) - 18.5 + 3 * smoothstep(78, 82, points[:, 2])), ease + turns, thick=.6, soften=2.4, female=female, material=material)


def leg_middle(z):
    """How far out the middle of the leg stands at the height `z`."""
    return np.interp(z, (0, 33.5, 69), (13.4, 10.1, 6.6))


def boots(brush, inside, seed, ease=1.3, slack=.25, high=32.5, lift=0.0, material=0.0, sole_material=.5, wall=None):
    """Boots of supple leather up to the outline `inside` and to a `wall`, creased at the ankle, `lift` higher in places, on a stitched sole."""
    points = brush.points
    side = half(points)
    y, z = points[:, 1], points[:, 2]
    ankle = np.exp(-((z - 9.5) / 4.2) ** 2)
    creases = folds(side, (0, .35, 1), 2.1, 9, .62, seed) * (.12 + ankle) + folds(side, (0, -.4, 1), 4, 14, .25, seed + 1) * smoothstep(12, 22, z)
    behind = seamed(side[:, 0] - leg_middle(z) - .3, .11) * (y < -2) * (z > 5)
    vamp = seamed(z - 7.6 - .55 * np.abs(y - 1), .10) * (y > -4)
    top = .22 * smoothstep(-1.7, -1.5, inside) + stitched(inside + 1.3, y + side[:, 0])
    toe = .35 * smoothstep(9, 14, y) * smoothstep(6, 3, z)
    room = np.maximum(ease + slack * smoothstep(10, high - 2.5, z) + creases, 1.2)
    lay(brush, np.maximum(inside, 1.0 - z), room + behind + vamp + top + toe + lift, thick=.45, soften=1.2, material=material, wall=wall)
    sole(brush, side, sole_material)


def sole(brush, side, material=.5):
    """The boots' soles: one flat piece of thick leather a little wider than the foot, on a stacked heel, hollowed under the arch."""
    y, z = side[:, 1], side[:, 2]
    rim = np.minimum(*(beside(np.column_stack([side[:, 0], y, np.full(len(z), at)]), None, 1.6) for at in (1.2, 2.6))) - 1.35
    under = .55 * smoothstep(-3.0, -1.8, y) * smoothstep(4.2, 1.6, y)
    welt = .12 * np.exp(-((z - 1.0) / .14) ** 2) + 1.4 * smoothstep(1.25, 1.65, z)
    stiff(brush, np.maximum.reduce([rim + welt, z - 1.75 - .35 * smoothstep(-1.6, -2.4, y), under - z]), .10, material)


def gloves(brush, top, seed, flare=.7, lift=0.0, material=0.0):
    """Leather gloves up the forearm to `top` (units down the arm), snug on the hand, their cuffs standing out by `flare`."""
    points = brush.points
    side, (place, gap) = half(points), down_arm(points)
    inside = np.where((gap < 13) & (np.abs(points[:, 0]) > 18), top - place, 9.0)
    way = np.array((.42, 0, -.90))
    hand = smoothstep(WRIST + .4, WRIST + 3.4, place)
    creases = folds(side, way, 1.5, 5, .34, seed) * (.25 + np.exp(-((place - WRIST) / 2.6) ** 2)) * (1 - .75 * hand)
    grain = .04 * soft(points, .6, seed + 1, 3) + .05 * framed(side, way, .7, 2.2, seed + 2) * hand
    cuff = flare * smoothstep(WRIST - 1.5, top + 1, place)
    rim = .20 * smoothstep(-1.2, -1.0, inside) + stitched(inside + .9, 5 * np.arctan2(points[:, 1] + 1, side[:, 0]))
    lay(brush, inside, .42 + .90 * (1 - hand) + cuff + creases + grain + rim + lift, thick=.3, soften=.4, material=material)
