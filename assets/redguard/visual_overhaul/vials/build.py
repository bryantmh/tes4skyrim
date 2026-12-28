"""Build the alchemists' glass: the red, yellow, blue and green bottles, vials, water bottles, powder jars, a beaker, the crystal ball and broken glass.

The cut of each bottle is that of Redguard's own detailed inventory model; its size is that of the bottle in the world.
"""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from joinery import Joiner, loft, turned_over
from parts import circle, lathe, resampled, sweep
from refine import Shell
from remodel import Family, Look, run
from vials.broken import CLEAR, SMOKED, foot, neck, shard
from vials.pages import SKINS

CUBES = "textures" + chr(92) + "cubemaps" + chr(92)
#: A hexagon as (across, deep) shares.
HEXAGON = np.array([(np.cos(a), np.sin(a) / np.sin(np.pi / 3)) for a in np.radians(np.arange(0, 360, 60))])
#: A rectangle with cut corners, as (across, deep) shares.
BLOCK = np.array(((1, -.72), (1, .72), (.80, 1), (-.80, 1), (-1, .72), (-1, -.72), (-.80, -1), (.80, -1)))


def facets(sides, turn=0.0):
    """A regular outline of `sides` corners."""
    angle = 2 * np.pi * (np.arange(sides) + turn) / sides
    return np.column_stack([np.cos(angle), np.sin(angle)])


def cut(model, skin, outline, levels, span=None, tint=1.0, crease=18.0, caps=(True, True), inward=False):
    """Glass cut flat: `outline` carried up (height, half width, half depth) `levels`; `span` lays the page over that height once."""
    loops = np.array([np.column_stack([outline * (wide, deep), np.full(len(outline), high)]) for high, wide, deep in levels])
    rows = loft(loops, 1, crease=crease, tile=14.0, caps=caps)
    rows = turned_over(rows) if inward else rows
    if span:
        around = (np.arctan2(rows[:, 1], rows[:, 0]) / np.pi).reshape(-1, 3)
        rows[:, 6] = (around + 2 * np.round((around[:, :1] - around) / 2)).ravel()
        rows[:, 7] = np.clip((span[1] - rows[:, 2]) / (span[1] - span[0]), .004, .996)
    model.add(skin, rows, tint)


def turned(model, skin, outline, sides=20, tint=1.0):
    """Glass or cork turned round about the bottle's middle."""
    model.add(skin, lathe((0, 0, 0), (0, 0, 1), outline, sides, (.5, 14.0)), tint)


def diamonds(model, skin, levels, sides, span):
    """A round body cut in diamonds: each ring of corners stands half a step round from the one below."""
    points, faces = [], []
    for row, (high, wide, deep) in enumerate(levels):
        points.append(np.column_stack([facets(sides, .5 * (row % 2)) * (wide, deep), np.full(sides, high)]))
    for row in range(len(levels) - 1):
        for i in range(sides):
            low, up, ahead = row * sides, (row + 1) * sides, (i + 1) % sides
            tip = up + ahead if row % 2 else up + i
            faces += [(low + i, low + ahead, tip), (low + i, tip, up + i) if row % 2 else (low + ahead, up + ahead, tip)]
    points, faces = np.concatenate(points), np.array(faces)
    around = np.arctan2(points[:, 1], points[:, 0])[faces] / np.pi
    around += 2 * np.round((around[:, :1] - around) / 2)
    uv = np.dstack([around, (span[1] - points[:, 2][faces]) / (span[1] - span[0])])
    model.add(skin, Shell(points, faces, uv, np.full(len(faces), "")).rows(12.0))


def red(source):
    """Orc's Blood: a diamond-cut drop on a round foot, a long clear neck with a ring, and a spindle stopper."""
    model = Joiner(seed=1, vary=.02)
    turned(model, "crystal", ((-16, .1), (-16, 4.3), (-15.6, 4.7), (-14.9, 4.7), (-14.4, 4.2), (-14, 4.0)))
    levels = [(z, r, r * .9) for z, r in ((-14.3, 4.4), (-13.3, 6.6), (-12, 8.0), (-10.4, 8.7), (-8.7, 8.7), (-6.8, 7.9), (-4.8, 6.6), (-2.8, 5.2), (-.8, 3.9), (1.2, 2.8), (2.4, 2.2))]
    diamonds(model, "redliquid", levels, 14, (-14.4, 2.4))
    cut(model, "crystal", facets(8), ((2.2, 2.25, 2.1), (3.4, 1.65, 1.55), (8.0, 1.3, 1.25), (8.2, 1.3, 1.25)))
    turned(model, "crystal", ((7.4, 1.2), (7.5, 2.1), (7.9, 2.5), (8.3, 2.1), (8.4, 1.1)))
    cut(model, "crystal", facets(8), ((8.2, .8, .8), (9.4, 1.0, 1.0), (12.6, 2.05, 2.05), (13.0, 2.05, 2.05), (16, .04, .04)))
    return model


def yellow(source):
    """Spider's Milk: a tall flute on a flared foot, a clear shoulder, a ring and a faceted stopper."""
    model, outline = Joiner(seed=2, vary=.02), facets(8, .5)
    cut(model, "crystal", outline, ((-16, 4.4, 3.7), (-15.6, 4.7, 3.9), (-15.1, 4.7, 3.9), (-13.6, 3.0, 2.5), (-13.2, 3.0, 2.5)))
    cut(model, "yellowliquid", outline, ((-13.3, 3.1, 2.6), (3.3, 5.0, 4.0), (3.8, 4.95, 3.95), (5.2, 3.8, 3.1)), (-13.3, 5.2))
    cut(model, "crystal", outline, ((5.1, 3.85, 3.15), (7.2, 1.7, 1.5), (7.6, 1.35, 1.25), (8.8, 1.35, 1.25)))
    cut(model, "crystal", outline, ((7.7, 1.3, 1.2), (7.8, 1.9, 1.8), (8.9, 1.9, 1.8), (9.0, 1.2, 1.1)))
    cut(model, "crystal", facets(8), ((8.8, .7, .7), (10.4, .95, .95), (12.0, 1.75, 1.75), (12.5, 1.75, 1.75), (14.7, .95, .95), (16, .04, .04)))
    return model


def blue(source):
    """Ectoplasm: a straight six-sided bottle between a heavy foot and a molded shoulder, under a stack of cut collars."""
    model = Joiner(seed=3, vary=.02)
    cut(model, "crystal", HEXAGON, ((-15, 4.6, 3.7), (-14.8, 5.1, 4.1), (-13.4, 5.1, 4.1), (-13.1, 4.8, 3.9)))
    cut(model, "blueliquid", HEXAGON, ((-13.2, 4.75, 3.85), (5.7, 4.75, 3.85), (5.9, 5.05, 4.1), (7.2, 5.05, 4.1), (7.5, 4.8, 3.9), (10.2, 1.75, 1.5)), (-13.2, 10.2))
    for low, high, wide in ((10, 11.6, 1.5), (11.2, 12.7, 2.0), (12.6, 13.4, 1.35), (13.1, 14.9, 2.55)):
        cut(model, "crystal", facets(8, .5), ((low, wide * .86, wide * .8), (low + .2, wide, wide * .92), (high - .2, wide, wide * .92), (high, wide * .86, wide * .8)))
    return model


def green(source):
    """Hist Sap: a broad cut decanter widening to its foot, its long side along y, and a great faceted ball for a stopper."""
    model = Joiner(seed=4, vary=.02)
    block = BLOCK[:, ::-1]
    cut(model, "crystal", block, ((-15, 4.5, 7.4), (-14.8, 4.95, 7.9), (-14.0, 4.95, 7.9), (-13.3, 4.6, 7.4)))
    cut(model, "greenliquid", block, ((-13.5, 4.7, 7.55), (4.6, 4.0, 6.7), (5.2, 3.75, 6.4), (7.1, 1.9, 2.2)), (-13.5, 7.1))
    cut(model, "crystal", facets(8, .5), ((6.8, 1.6, 1.6), (7.4, 1.5, 1.5), (7.5, 2.1, 2.1), (7.8, 2.3, 2.3), (9.0, 2.3, 2.3), (9.3, 2.1, 2.1)))
    ball = [(11.95 - 3.05 * np.cos(a), 3.15 * np.sin(a), 3.15 * np.sin(a)) for a in np.radians((12, 38, 66, 90, 114, 142, 172))]
    cut(model, "crystal", facets(10), ball, crease=12.0)
    return model


def vial(source):
    """The Glass Vial: a fluted tube drawn to a point, a molded neck and a cork."""
    model = Joiner(seed=5, vary=.02)
    flute = facets(28) * np.tile((1, .86), 14)[:, None]
    cut(model, "crystal", flute, ((-15, .05, .05), (-14.4, .5, .5), (-11, 1.95, 1.95), (-10.4, 2.1, 2.1), (4.8, 2.1, 2.1), (5.2, 1.95, 1.95)), crease=40.0)
    turned(model, "crystal", ((5.0, 2.0), (6.6, 1.5), (7.8, 1.25), (8.1, 1.6), (8.5, 1.6), (8.8, 1.25), (9.1, 1.6), (9.5, 1.6), (9.8, 1.3), (10.4, 1.4), (11.0, 2.2), (11.6, 2.3), (11.8, 1.9), (11.7, 1.2)))
    turned(model, "cork", ((10.8, 1.2), (11.8, 1.35), (14.6, 1.75), (15.0, 1.6), (15.0, .02)))
    return model


def water(source, skin="dark"):
    """The dark bottle: straight sides, a punt under it, sloping shoulders and a double lip; `skin` tells what it holds."""
    model = Joiner(seed=6, vary=.02)
    low = lathe((0, 0, 0), (0, 0, 1), ((-10.2, .05), (-10.4, 1.0), (-10.9, 2.3), (-10.8, 2.75), (-10.3, 2.98), (3.0, 3.02)), 24)
    low[:, 7] = np.clip((3.0 - low[:, 2]) / 13.9, .004, .996)
    model.add(skin, low)
    turned(model, "dark", ((2.9, 3.02), (3.6, 2.94), (4.6, 2.45), (5.8, 1.6), (6.8, 1.14), (8.8, .95), (9.1, 1.22), (9.4, 1.3), (9.6, 1.0), (10.0, 1.0), (10.2, 1.32), (10.6, 1.4), (10.9, 1.2), (10.85, .75), (9.9, .7)), 24)
    return model


def jar(source):
    """The orange powder: a cut glass jar half full, closed by a cork."""
    model = Joiner(seed=7, vary=.03)
    cut(model, "powder", HEXAGON, ((-11, 4.4, 3.5), (-10.7, 4.9, 3.9), (9.0, 4.9, 3.9), (9.6, 4.4, 3.5)), (-11, 9.6))
    turned(model, "crystal", ((9.3, 3.5), (9.5, 3.6), (9.9, 3.75), (10.3, 3.75), (10.5, 3.5), (10.4, 3.0)))
    turned(model, "cork", ((9.8, 3.0), (10.4, 3.1), (10.9, 3.0), (11.0, 2.7), (11.0, .02)))
    return model


def lich_dust(source):
    """Lich Dust: a stoneware jar, a mossy green cloth tied down over its mouth with cord."""
    model = Joiner(seed=8, vary=.04)
    model.add("dust", lathe((0, 0, 0), (0, 0, 1), ((-8, .1), (-8, 6.4), (-7.6, 7.0), (-6.6, 7.3), (-1, 7.3), (3, 7.1), (4.4, 6.7), (4.9, 6.2)), 24, (1.0, 13.0)))
    turn, loops = np.linspace(0, 2 * np.pi, 49), []
    pleat = np.sin(turn * 9 + 1) * .6 + np.sin(turn * 14) * .4
    for high, wide, deep in ((-.6, 8.05, .45), (1.4, 7.85, .35), (3.4, 7.5, .22), (4.6, 6.75, .10), (5.3, 6.8, .10), (6.6, 6.7, .06), (7.4, 6.1, .03), (7.9, 4.0, 0), (8.0, .1, 0)):
        drop = high - .8 * deep * np.sin(turn * 5 + 2) * (high < 1)
        loops.append(np.column_stack([(wide + deep * pleat) * np.cos(turn), (wide + deep * pleat) * np.sin(turn), drop * np.ones(49)])[:-1])
    model.add("cloth", loft(np.array(loops), 2, crease=80.0, caps=(False, True), tile=16.0))
    for high in (4.5, 5.0):
        model.add("cord", sweep(np.column_stack([6.95 * np.cos(turn), 6.95 * np.sin(turn), np.full(49, high)]), .26, 6, (.1, 8.0)))
    for way in (-1, 1):
        ear = np.array([(6.9, 0, 4.8), (7.8, way * 1.3, 5.4), (8.1, way * 1.9, 4.3), (7.6, way * .9, 4.2), (7.0, 0, 4.7)])
        tail = np.array([(7.0, 0, 4.7), (7.7, way * .8, 3.2), (7.9, way * 1.4 + .2, 1.2)])
        for line, count in ((ear, 11), (tail, 7)):
            model.add("cord", sweep(resampled(line, count), .2, 6, (.1, 8.0)))
    return model


def inkwell(source):
    """The cube of cut crystal, its shoulders beveled and a dark well sunk in its top."""
    model = Joiner(seed=9, vary=.02)
    square = np.array(((1, -.84), (1, .84), (.84, 1), (-.84, 1), (-1, .84), (-1, -.84), (-.84, -1), (.84, -1)))
    cut(model, "crystal", square, ((-5, 3.7, 3.7), (-4.7, 4, 4), (2.8, 4, 4), (3.0, 3.9, 3.9), (4.9, 2.1, 2.1), (5.0, 1.9, 1.9)))
    turned(model, "crystal", ((4.8, 1.3), (5.2, 1.45), (5.3, 1.2), (5.0, 1.0)), 16)
    model.add("dark", lathe((0, 0, 0), (0, 0, 1), ((5.05, 1.1), (5.08, .02)), 16))
    return model


def beaker(source):
    """The tall silver beaker: six sides flaring from a stepped foot, engraved peaks above and below a green enamel band."""
    model = Joiner(seed=10, vary=.03)
    cut(model, "silver", HEXAGON, ((-16, 7.6, 6.6), (-15.7, 8, 7), (-15.2, 8, 7), (-13.2, 4.8, 4.2), (-12.6, 4.2, 3.7), (-12.2, 4.3, 3.8)))
    walls = ((-12.3, 4.0), (0.2, 5.75), (0.4, 5.95), (2.6, 6.25), (2.8, 6.1), (15.6, 7.8), (16, 7.8))
    inside = ((15.2, 7.8), (15.4, 8.05), (15.9, 8.05), (16.1, 7.8), (16.05, 7.3), (13, 6.9), (-6, 4.2), (-11, 3.4))
    cut(model, "beaker", HEXAGON, [(z, r, r * .875) for z, r in walls], (-12.3, 16), caps=(True, False))
    cut(model, "silver", HEXAGON, [(z, r, r * .875) for z, r in inside[:5]], caps=(False, False))
    cut(model, "silver", HEXAGON, [(z, r, r * .875) for z, r in inside[4:]], tint=.8, caps=(False, True), inward=True)
    cut(model, "enamel", HEXAGON, [(z, r, r * .875) for z, r in ((.55, 6.0), (.6, 6.03), (2.4, 6.24), (2.45, 6.2))])
    return model


def mage_jar(source):
    """The mages' squat jar: six cut sides of yellow liquid, a pinched neck, and a heavy lid of green-veined glass."""
    model = Joiner(seed=12, vary=.02)
    cut(model, "yellowliquid", HEXAGON, ((-13, 14.2, 12.3), (-12.4, 15, 13), (2.4, 15, 13), (3.2, 14.6, 12.7)), (-13, 9))
    cut(model, "crystal", HEXAGON, ((3.0, 14.3, 12.4), (4.8, 12.2, 10.4), (5.2, 11.9, 10.2), (5.6, 12.2, 10.4)))
    cut(model, "crystal", HEXAGON, ((5.4, 12.2, 10.6), (6.8, 14.6, 12.7), (7.2, 15, 13), (9.8, 15, 13), (10.3, 14.5, 12.6), (12.9, 4.4, 3.8), (13.2, 3.2, 2.8), (13.9, 2.2, 1.9), (14.0, .1, .1)), tint=(.62, .86, .70))
    return model


def decanter(source):
    """The mages' slim decanter: five cut sides of red, sloping shoulders, and a tall cut stopper of green-veined glass."""
    model, five = Joiner(seed=13, vary=.02), facets(5, .5)
    cut(model, "redliquid", five, ((-13, 4.7, 4.7), (-12.5, 5.2, 5.2), (-.4, 5.2, 5.2), (.2, 5.0, 5.0)), (-13, 4))
    cut(model, "crystal", five, ((0, 4.95, 4.95), (3.4, 1.7, 1.7), (3.9, 1.35, 1.35), (5.2, 1.3, 1.3), (5.5, 1.75, 1.75), (5.9, 1.75, 1.75), (6.0, 1.4, 1.4)))
    cut(model, "crystal", facets(6), ((5.9, .95, .95), (6.3, 1.1, 1.1), (7.9, 2.1, 2.1), (8.2, 2.2, 2.2), (10.7, 2.2, 2.2), (11.0, 2.05, 2.05), (12.8, .4, .4), (13.0, .1, .1)), tint=(.62, .86, .70))
    return model


def crystal_ball(source):
    """The Crystal Ball: a green clouded sphere in a claw ring on a stepped, mossy stone foot."""
    model = Joiner(seed=11, vary=.03)
    cut(model, "moss", HEXAGON, ((-8, 7.7, 6.7), (-7.8, 8, 7), (-6.2, 8, 7), (-5.9, 7.6, 6.65), (-5.3, 5.4, 4.8), (-5.1, 4.95, 4.35), (-4.2, 4.95, 4.35), (-3.9, 4.5, 3.95), (-3.3, 4.0, 3.5)))
    turn, ring = np.radians(np.linspace(0, 180, 25)), np.linspace(0, 2 * np.pi, 41)
    model.add("orb", lathe((0, 0, 2.0), (0, 0, 1), np.column_stack([-6.0 * np.cos(turn), np.maximum(6.0 * np.sin(turn), .01)]), 36, (2.0, 18.85)))
    model.add("silver", sweep(np.column_stack([3.75 * np.cos(ring), 3.75 * np.sin(ring), np.full(41, -3.0)]), .45, 8, (.2, 8.0)))
    claw = np.array([(3.6, -3.2), (4.6, -2.4), (5.35, -1.2), (5.75, .1)])
    for angle in np.radians(np.arange(6) * 60 + 30):
        path = resampled(np.column_stack([claw[:, 0] * np.cos(angle), claw[:, 0] * np.sin(angle), claw[:, 1]]), 8)
        model.add("silver", sweep(path, np.linspace(.5, .12, 8), circle(8), (.2, 8.0)))
    return model


GLASS, STONE = Look(glossiness=150, specular=1.7, mirror=.85, cube=CUBES + "shinyglass_e.dds"), Look(glossiness=25, specular=.4)
LOOKS = {**{skin: GLASS for skin in ("redliquid", "yellowliquid", "blueliquid", "greenliquid", "crystal", "dark", "withwater", "withaloe", "powder", "orb", "enamel", "dregs")},
         **{skin: Look(glossiness=80, specular=1.2, mirror=1.0, cube=CUBES + "ore_silver_e.dds") for skin in ("silver", "beaker")}, "dust": Look(glossiness=50, specular=.6), "moss": STONE, "cork": STONE, "pane": Look(True, glossiness=150, specular=1.7, mirror=.9, cube=CUBES + "shinyglass_e.dds", solid=.5),
         "cloth": Look(glossiness=12, specular=.2), "cord": Look(glossiness=12, specular=.2)}
MODELS = {"potnrd01": red, "potnrd02": red, "potnyl01": yellow, "potnyl02": yellow, "potnbl01": blue, "potnbl02": blue, "potngr01": green, "potngr02": green, "ncelix01": vial, "rgitem29": vial,
          "xwater1": water, "rgitem65": partial(water, skin="withwater"), "rgitem66": partial(water, skin="withaloe"), "powdor02": jar, "powdwt01": lich_dust, "ncelix02": inkwell,
          "ncitem01": beaker, "ncitem02": crystal_ball, "mg_jar1": mage_jar, "mg_jar2": decanter,
          **{f"{kind}{number}": partial(build, tint=tint) for kind, tint in (("mg_brok", CLEAR), ("alcbrok", SMOKED)) for number, build in enumerate((foot, neck, foot, shard), 1)}}
FAMILY = Family("vials", MODELS, SKINS, LOOKS, reach=5.0, shade=.5, thin=(.15, .6, 1.5, 2.0))

if __name__ == "__main__":
    run(FAMILY, __doc__)
