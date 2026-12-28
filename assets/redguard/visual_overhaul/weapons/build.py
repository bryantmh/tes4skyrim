"""Build the weapons: Cyrus's saber and the fire saber, the guards' and Dram's sabers, the goblins' cleaver, the Soul Sword and the Ogre's Axe.

Each has the whole grip its source leaves out under the hand. The blade runs along +y and the grip lies at the origin.
"""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from joinery import Joiner, loft, rivet, turned_about
from parts import circle, lathe, resampled, runs, sheet, sweep
from remodel import Family, Look, run
from weapons.cyrus import golden_hilt
from weapons.forging import UP, backward, drawn_on, framed, plate, rounded, saber, spiral, strap, turned
from weapons.pages import SKINS

CUBES = "textures" + chr(92) + "cubemaps" + chr(92)
#: The Soul Sword's guard as (across, half height, half depth) from its middle to its flared end.
FLARE = ((0, .8, .82), (1.4, .82, .84), (1.7, .72, .78), (4.2, .7, .75), (4.7, .74, .78), (5.2, .95, .98), (5.75, 1.12, 1.12), (5.95, 1.05, 1.05), (6.0, .8, .8))
#: The axe blade's upper and lower sides from the socket to the horns, as (out along the head, up the shaft).
UPPER, LOWER = ((-.8, 97.9), (-5, 98.7), (-8.5, 100.2), (-14, 104.2), (-21, 110.9)), ((-.8, 85.6), (-5, 85.0), (-8.5, 84.0), (-15, 80.3), (-22.3, 75.6))
#: The axe's edge, from its lower horn to its upper one.
EDGE = ((-22.3, 75.6), (-24.0, 81), (-25.0, 88), (-25.2, 95), (-24.4, 102), (-21.0, 110.9))
#: A square with its corners cut, as (across, out).
EIGHT = np.array(((1, -.7), (1, .7), (.7, 1), (-.7, 1), (-1, .7), (-1, -.7), (-.7, -1), (.7, -1)))


def cyrus(source, blade="cyrus_blade"):
    """Cyrus's saber, and with another blade the fire saber."""
    model = Joiner(seed=1, vary=.03)
    golden_hilt(model)
    saber(model, blade, 7.6, 66.6, -1.2, 1.18, .24)
    return model


def lying(source):
    """The same saber as the catacombs have it: its blade along z, its flat side along x."""
    model = cyrus(source)
    for parts in model.rows.values():
        for rows in parts:
            for at in (0, 3):
                x, y, z = rows[:, at:at + 3].T.copy()
                rows[:, at:at + 3] = np.column_stack([-z, -x, y])
    return model


def stacked(levels, middle=0.0, deep=1.0):
    """Loops of the cut square along y from (height, half width) `levels`, `deep` times as deep about z `middle`."""
    return np.array([[(x * s, y, middle + deep * z * s) for x, z in EIGHT] for y, s in levels])


def guard_bar(model):
    """The guards' crossguard: a forged bar with framed panels and studs on both sides of a red inlay."""
    bar = [[(x, y, z) for x, z in ((s, -1.0), (s, 1.0), (s - .14, 1.14), (-s + .14, 1.14), (-s, 1.0), (-s, -1.0), (-s + .14, -1.14), (s - .14, -1.14))]
           for y, s in ((3.05, 4.3), (3.15, 4.5), (4.5, 5.75), (4.65, 5.7))]
    model.add("iron", loft(np.array(bar), 1, crease=30.0, tile=10.0))
    for sign in (-1, 1):
        face, way = sign * 1.15, (0, 0, sign)
        for side in (-1, 1):
            framed(model, "iron", [(side * a, b) for a, b in ((1.45, 3.35), (4.1, 3.35), (4.95, 4.35), (1.45, 4.35))], face, .16, .15)
            model.rivets("iron", [(side * 3.1, 3.85, face)], way, .36, 1.3)
            model.rivets("iron", [(side * 1.9, 3.85, face), (side * 4.2, 3.95, face)], way, .16, 1.2)
        model.box("enamel", (-1.1, 3.25, min(face, face + .1 * sign)), (1.1, 4.45, max(face, face + .1 * sign)), 0, bevel=.08, tile=6.0)
        framed(model, "iron", ((-1.15, 3.2), (1.15, 3.2), (1.15, 4.5), (-1.15, 4.5)), face, .22, .15)
        model.rivets("iron", [(0, 3.85, face + .1 * sign)], way, .3, 1.3)


def guard(source):
    """The guards' saber: the forged bar, a corded leather grip and a square pommel."""
    model = Joiner(seed=2, vary=.04)
    guard_bar(model)
    grip = partial(np.interp, xp=(-3.2, -2, 0, 1.8, 3.2), fp=(.92, 1.08, 1.2, 1.12, .98))
    turned(model, "leather", [(y, grip(y)) for y in (-3.3, -2.4, -1.2, 0, 1.2, 2.2, 3.2)], 16, (.6, 8.0), flat=.85)
    spiral(model, "leather", -2.9, 2.8, lambda y: grip(y) + .02, 6, .13, .85, .8)
    for y in (-3.05, 2.95):
        turned(model, "iron", ((y - .22, .9), (y - .18, 1.22), (y + .18, 1.24), (y + .22, .9)), 16)
    model.add("iron", loft(stacked(((-5.15, .75), (-4.95, 1.42), (-4.75, 1.52), (-3.35, 1.16), (-3.15, .95)), -.15), 2, crease=30.0, tile=10.0))
    for sign in (-1, 1):
        framed(model, "iron", ((-.95, -4.6), (.95, -4.6), (.75, -3.55), (-.75, -3.55)), -.15 + sign * 1.36, .22, .17)
        model.rivets("iron", [(0, -4.05, -.15 + sign * 1.3)], (0, 0, sign), .26, 1.25)
    model.rivets("iron", [(0, -5.12, -.15)], (0, -1, 0), .45, 1.2)
    saber(model, "guard_blade", 4.6, 65.1, -1.1, 1.24, .24, clip=7.5, groove=.7, stop=.7)
    return model


def squared(turn, power=.62):
    """(cosine, sine) of `turn` drawn toward a square."""
    wave = np.array((np.cos(turn), np.sin(turn)))
    return np.sign(wave) * np.abs(wave) ** power


def bound(model, grip):
    """Dram's grip: flat cords crossing over rayskin, one length of them red, and four silver studs a side."""
    ring = squared(np.linspace(0, 2 * np.pi, 17)[:-1]).T
    model.add("rayskin", loft(np.array([[(x * grip(y), y, .1 + .92 * z * grip(y)) for x, z in ring] for y in np.linspace(-13.6, 3.0, 9)]), 1, crease=60.0, tile=5.0))
    for low, high, skin, turns in ((-13.0, -7.9, "cord", 3), (-7.9, -5.4, "redcord", 1.5), (-5.4, 2.6, "cord", 4.75)):
        for hand in (-1, 1):
            count = int(turns * 16) + 1
            y, (x, z) = np.linspace(low, high, count), squared(np.linspace(0, 2 * np.pi * turns, count) + np.pi * (hand < 0))
            path = np.column_stack([x * (grip(y) + .03), y, .1 + hand * z * (.92 * grip(y) + .03)])
            strap(model, skin, path, np.column_stack([x, 0 * y, hand * z]), .78, .10 + .03 * (hand > 0), 4.0)
    for y in (-11.4, -9.2, -4.2, -.2):
        for sign in (-1, 1):
            model.add("silver", rivet((0, y, .1 + sign * .98), (0, 0, sign), .24, 10))
    for places in (((-14.4, .6), (-14.3, .95), (-14.1, 1.1), (-13.0, 1.12), (-12.85, 1.02)), ((2.5, 1.02), (2.6, 1.14), (3.4, 1.18), (3.55, 1.05))):
        model.add("blued", loft(np.array([[(x * s, y, .1 + .95 * z * s) for x, z in ring] for y, s in places]), 2, crease=40.0, tile=8.0))


def dram(source):
    """Dram's saber: a long bound grip, an iron disc guard with two rimmed hollows, and a tempered edge."""
    model = Joiner(seed=3, vary=.04)
    bound(model, partial(np.interp, xp=(-14.2, -10, -5, 0, 3.4), fp=(1.0, .95, .92, .96, 1.02)))
    quarter = ((3.9, 1.3), (3.75, 1.9), (3.1, 2.6), (2.4, 2.8))
    disc = rounded([(s * a, t * b) for s, t, order in ((1, 1, 1), (-1, 1, -1), (-1, -1, 1), (1, -1, -1)) for a, b in quarter[::order]], 48, .15)
    plate(model, "tsuba", disc, 3.52, 4.0, .05)
    model.add("tsuba", sweep(np.column_stack([disc[:, 0] * .97, np.full(48, 3.76), disc[:, 1] * .97])[np.r_[:48, 0]], .3, 6, (.2, 8.0)), 1.1)
    turn = np.linspace(0, 2 * np.pi, 17)
    for y, way in ((3.5, -1), (4.0, 1)):
        for sign in (-1, 1):
            hollow = np.column_stack([sign * 2.25 + .62 * np.cos(turn), np.full(17, y), 1.05 * np.sin(turn)])
            model.add("tsuba", sweep(hollow, .11, 6, (.1, 6.0)), 1.15)
            for wide in (0, .3):
                model.add("dark", lathe((sign * 2.25, y, (wide - .15) * 2), (0, way, 0), ((0, .55), (.02, .3), (.02, .01)), 12))
    plate(model, "copper", ((1.15, -.36), (1.15, .36), (-1.12, .42), (-1.12, -.42)), 3.9, 5.1, .06, 8.0)
    saber(model, "dram_blade", 4.6, 67.2, -1.0, 1.0, .25, clip=5.5, groove=0, stop=.7)
    return model


def hacked(model, rng):
    """The cleaver's blade: a slab whose back wanders and whose edge has chips broken out of it."""
    places = np.r_[7.4, np.linspace(8.6, 54.4, 34), 55.7]
    edge = np.interp(places, (7.4, 12.7, 44.7, 55.9), (2.7, 6.9, 7.0, -3.0)) + rng.uniform(-.13, .13, 36)
    for spot, deep in ((9, .55), (16, 1.0), (17, .45), (23, .7), (28, .5)):
        edge[spot] -= deep
    back, loops = -3.25 + np.convolve(rng.uniform(-.25, .25, 40), np.ones(5) / 5, "valid") * .8, []
    side = np.array([(0, .42), (.03, .52), (.3, .5), (.62, .42), (.86, .28), (1, .03)])
    for y, x, b, wave in zip(places, edge, back, rng.uniform(-.05, .05, (36, 6))):
        spots = np.column_stack([b + side[:, 0] * max(x - b, .25), side[:, 1] + wave * (side[:, 1] > .1)])
        loops.append([(p, y, q - .1) for p, q in spots] + [(p, y, -q - .1) for p, q in spots[::-1]])
    model.add("goblin_blade", drawn_on(loft(np.array(loops), 1, crease=20.0), 7.4, 55.9, -3.4, 7.1))


def wound(model, low, high, turns, half, wide, thick, seed, middle=0.0, tile=8.0):
    """A strap of hide wound unevenly round a grip of the `half` sizes (across, out)."""
    count = int(turns * 14) + 1
    uneven = np.convolve(np.random.default_rng(seed).uniform(-.3, .3, count + 6), np.ones(7) / 7, "valid")
    x, z = squared(np.linspace(0, 2 * np.pi * turns, count), .8)
    path = np.column_stack([half[0] * x, np.linspace(low, high, count) + uneven, middle + half[1] * z])
    strap(model, "hide", path, np.column_stack([x, 0 * x, z]), wide, thick, tile)


def cleaver(source):
    """The goblins' cleaver: badly forged iron between two riveted slats of wood wound with hide."""
    model = Joiner(seed=4, vary=.08)
    hacked(model, np.random.default_rng(8))
    slat = ((-1.35, -.66), (1.35, -.66), (1.45, -.2), (1.2, .5), (.5, .72), (-.5, .72), (-1.2, .5), (-1.45, -.2))
    for sign in (-1, 1):
        middle = -.1 + sign * .82
        loops = [[(x * s, y, middle + sign * z * s) for x, z in slat] for y, s in ((-11.2, .66), (-10.9, .78), (-6, .92), (0, 1.0), (4.5, .96), (6.6, 1.02), (6.95, .9))]
        model.lay("wood", loft, loops, crease=35.0, tile=12.0)
        for y in (-9.6, 6.0):
            model.rivets("rough", [(0, y, middle + sign * .62)], (0, 0, sign), .4)
    model.box("rough", (-.75, -10.6, -.5), (.75, 8.6, .3), 1, tile=12.0)
    wound(model, -8.4, -1.6, 5.2, (1.42, 1.5), 1.45, .16, 1, -.1)
    wound(model, -1.4, 4.9, 5, (1.5, 1.6), 1.45, .16, 2, -.1)
    tail = resampled(np.array([(1.5, -8.2, .4), (1.9, -9.0, .6), (1.95, -10.4, .5), (1.7, -11.8, .7)]), 7)
    model.add("hide", sweep(tail, np.linspace(1, .4, 7), circle(6) * (.32, .09), (.2, 8.0), turned=True))
    return model


def soul_guard(model):
    """The Soul Sword's golden guard: a paneled bar with flared ends, a ring to either side, and a langet over the blade's root."""
    half = [(x + .1, h, d) for x, h, d in FLARE]
    loops = [[(x, 4.65 + h * a, d * b) for a, b in EIGHT] for x, h, d in [(.2 - x, h, d) for x, h, d in half[:0:-1]] + half]
    model.add("gold", loft(np.array(loops), 1, crease=30.0, tile=10.0))
    beads = ((-.5, .36), (-.38, .5), (-.15, .42), (0, .56), (.15, .42), (.38, .5), (.5, .36))
    boss = ((-.1, 1.0), (.14, .98), (.2, .8), (.12, .7), (.3, .5), (.42, .25), (.46, .02))
    for sign in (-1, 1):
        for way in (-1, 1):
            line = np.array([(.1 + way * a, 4.65 + b, sign * .8) for a, b in ((1.5, .34), (4.1, .34), (4.1, -.34), (1.5, -.34), (1.5, .34))])
            model.add("gold", sweep(line, .08, 6, (.1, 6.0)), 1.15)
            model.add("gold", rivet((.1 + way * 5.45, 4.65, sign * 1.08), (0, 0, sign), .34, 12), 1.1)
        model.add("gold", lathe((.1, 4.65, sign * .8), (0, 0, sign), boss, 18, (.4, 6.0)), 1.1)
        ring = np.array([(.1 + x, 4.65, sign * z) for x, z in ((-3.65, .75), (-3.1, 2.1), (-1.95, 3.3), (0, 3.65), (1.95, 3.3), (3.1, 2.1), (3.65, .75))])
        model.add("gold", sweep(resampled(ring, 21), 1.0, circle(8) * (.26, .36), (.3, 8.0), up=UP), 1.05)
        model.add("gold", lathe((.1, 4.65, sign * 3.65), (1, 0, 0), beads, 12, (.3, 6.0)))
        langet = [[(.1 + a * s, y, sign * z) for a, z in ((-1.65, .32), (-1.5, .62), (0, .82), (1.5, .62), (1.65, .32))] for y, s in ((5.2, 1.0), (5.9, .86), (6.8, .5), (7.6, .16), (8.0, .03))]
        model.add("gold", loft(np.array(langet), 2, crease=30.0, tile=10.0), 1.06)


def soul_sword(source):
    """The Soul Sword: the golden guard, a tapered red-brown grip with gilt wire, a flared pommel, and a long bright double edge."""
    model = Joiner(seed=5, vary=.03)
    soul_guard(model)
    grip = partial(np.interp, xp=(-5.2, -3, 0, 2.5, 4), fp=(.80, .92, 1.02, .98, .88))
    turned(model, "redleather", [(y, grip(y)) for y in (-5.2, -4, -2.5, -1, .5, 2, 3.2, 4)], 16, (.6, 8.0), flat=.88)
    spiral(model, "gold", -4.7, 3.5, lambda y: grip(y) + .01, 5, .06, .88)
    spiral(model, "redleather", -4.7, 3.5, grip, 5, .1, .88, .75, hand=-1)
    pommel = ((-7.35, .3), (-7.2, .95), (-7.0, 1.2), (-6.7, 1.2), (-5.75, .86), (-5.6, .98), (-5.3, 1.0), (-5.1, .86), (-4.9, .95), (-4.75, .8))
    model.add("gold", loft(stacked(pommel), 3, crease=30.0, tile=10.0))
    loops = []
    for y in np.r_[np.linspace(5.3, 60, 8), 64, 68, 70.5, 72.5, 74, 74.8, 75.1]:
        wide, t = np.interp(y, (5.3, 60, 68, 72.5, 75.1), (1.66, 1.5, 1.32, .85, .02)), np.interp(y, (5.3, 60, 72.5, 75.1), (.42, .34, .22, .02))
        low = 1 - .5 * np.clip((58 - y) / 4, 0, 1)
        side = [(-1, .03), (-.9, .22), (-.34, .95), (-.24, 1), (-.12, low), (.12, low), (.24, 1), (.34, .95), (.9, .22), (1, .03)]
        loops.append([(.05 + a * wide, y, b * t) for a, b in side] + [(.05 + a * wide, y, -b * t) for a, b in side[::-1]])
    model.add("soul_blade", drawn_on(loft(np.array(loops), 1, crease=16.0), 5.3, 75.1, -1.61, 1.71))
    return model


def even(line, share):
    """Places at the shares `share` of the way along a flat line."""
    line = np.array(line, float)
    along = runs(line) / runs(line)[-1]
    return np.column_stack([np.interp(share, along, line[:, i]) for i in (0, 1)])


def bit(model):
    """The axe's blade: a thick cheek at the socket, a ground bevel, and an edge with two deep notches."""
    share, high, rng = np.array((0, .12, .3, .5, .68, .80, .92, 1.0)), np.linspace(0, 1, 27), np.random.default_rng(3)
    low, top, keen = even(LOWER, share), even(UPPER, share), even(EDGE, high)
    flat = low[:, None] * (1 - high[None, :, None]) + top[:, None] * high[None, :, None]
    flat += (share ** 2.5)[:, None, None] * (keen - flat[-1])[None]
    chips = np.zeros(27)
    chips[8:11], chips[17:20] = (.3, 2.6, .5), (.4, 1.9, .3)
    flat[-1, :, 0] += chips + rng.uniform(-.12, .12, 27)
    flat[-2, :, 0] += .55 * chips
    thick = np.array((1.75, 1.35, 1.0, .85, .8, .72, .32, .03))[:, None] * (1 - .35 * np.abs(2 * high - 1) ** 3) * (1 + rng.uniform(-.05, .05, (8, 27)))
    uv = np.dstack([(-flat[..., 0] - 2) / 24, (111 - flat[..., 1]) / 36])
    sides = {sign: np.dstack([sign * thick, flat[..., 1], flat[..., 0]]) for sign in (-1, 1)}
    for sign, points in sides.items():
        rows = sheet(points, uv)
        model.add("ogre_iron", rows if rows[:, 3].mean() * sign > 0 else backward(rows))
    for column, sign in ((0, -1), (-1, 1)):
        rows = sheet(np.array([points[:, column] for points in sides.values()]), np.array([uv[:, column], uv[:, column] + (0, .05)]))
        model.add("ogre_iron", rows if rows[:, 4].mean() * sign > 0 else backward(rows), .9)


def axe_head(model):
    """The axe's head: a collared socket drawn out to the top spike, the back spike, and the blade."""
    socket = ((84.6, 1.85), (85, 2.15), (86.2, 2.2), (86.8, 1.95), (96, 1.9), (96.6, 2.15), (97.8, 2.1), (98.3, 1.5), (102.5, .85), (106.5, .4), (108.7, .03))
    model.add("ogre_plain", loft(stacked(socket, deep=1.16), 3, crease=30.0, tile=20.0))
    beak = ((1.6, 91.8, 1.6, 6.0), (4, 91.8, 1.35, 4.0), (7.5, 91.6, 1.05, 2.7), (11.5, 91.0, .7, 1.7), (15, 90.1, .36, .85), (17.2, 89.4, .03, .03))
    six = ((1, -.5), (1, .5), (0, 1), (-1, .5), (-1, -.5), (0, -1))
    model.add("ogre_plain", loft(np.array([[(a * wide, y + b * tall, z) for a, b in six] for z, y, wide, tall in beak]), 4, crease=24.0, tile=20.0))
    bit(model)


def ogre_axe(source):
    """The Ogre's Axe: a hewn square haft with iron bands and rawhide under a crude forged head, leaning as the source's does, its edge at -x."""
    model, rng = Joiner(seed=6, vary=.07), np.random.default_rng(6)
    haft = stacked([(y, 1.72 * (1 - .06 * (y > 0)) * (.8 if y < -20 else 1)) for y in np.linspace(-20.2, 86, 13)], deep=1.16)
    haft[..., [0, 2]] += rng.uniform(-.08, .08, (13, 8, 2))
    model.add("haft", loft(haft, 1, crease=32.0, tile=26.0))
    for low, high in ((-20.6, -17.2), (66, 69), (80.5, 84.8)):
        model.add("ogre_plain", loft(stacked(((low, 1.7), (low + .15, 1.95), (high - .15, 1.92), (high, 1.66)), deep=1.16), 2, crease=30.0, tile=14.0))
        for sign in (-1, 1):
            model.rivets("ogre_plain", [(0, (low + high) / 2, sign * 2.22)], (0, 0, sign), .5)
    wound(model, -11, 10, 11, (1.78, 2.05), 2.1, .22, 3, tile=12.0)
    wound(model, 44, 52, 4.5, (1.74, 2.0), 2.1, .22, 4, tile=12.0)
    axe_head(model)
    for skin, parts in model.rows.items():
        model.rows[skin] = [np.column_stack([turned_about(rows[:, :8], -5.98), rows[:, 8:]]) - np.r_[.18, np.zeros(10)] for rows in parts]
        for rows in model.rows[skin]:
            for at in (0, 3):
                rows[:, at], rows[:, at + 2] = rows[:, at + 2].copy(), -rows[:, at]
    return model


STEEL = Look(glossiness=110, specular=1.3, mirror=.75, cube=CUBES + "ore_steel_e.dds")
IRON = Look(glossiness=55, specular=.9, mirror=.35, cube=CUBES + "ore_iron_e.dds")
LOOKS = {**{skin: Look(glossiness=22, specular=.35) for skin in SKINS}, **{skin: IRON for skin in ("iron", "goblin_blade", "rough", "ogre_iron", "ogre_plain", "tsuba", "blued")},
         **{skin: STEEL for skin in ("cyrus_blade", "guard_blade", "dram_blade", "silver")}, "gold": Look(glossiness=75, specular=1.1, mirror=.9, cube=CUBES + "ore_gold_e.dds"),
         "wire": Look(glossiness=60, specular=.9, mirror=.5, cube=CUBES + "ore_gold_e.dds"), "enamel": Look(glossiness=120, specular=1.2, mirror=.35, cube=CUBES + "shinyglass_e.dds"),
         "fire_blade": Look(glossiness=110, specular=1.2, glow=.35), "soul_blade": Look(glossiness=130, specular=1.5, mirror=1.0, cube=CUBES + "ore_silver_e.dds"),
         "copper": Look(glossiness=60, specular=.9, mirror=.6)}
MODELS = {"cyswd1": cyrus, "cyswd2": lying, "fireswor": partial(cyrus, blade="fire_blade"), "gsword1a": guard, "gsword": cleaver, "drmswrd1": dram, "atorswrd": soul_sword, "ogax0000": ogre_axe}
FAMILY = Family("weapons", MODELS, SKINS, LOOKS, reach=3.0, shade=.55, thin=.06)

if __name__ == "__main__":
    run(FAMILY, __doc__)
