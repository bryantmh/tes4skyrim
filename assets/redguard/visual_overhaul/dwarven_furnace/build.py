"""Build the great dwarven furnace: two eight-sided boilers joined by a vented duct, red glass in their fire doors."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from dwarven_plates import BRONZE, framed, outward, plate, red_glass, shrunk, slotted
from joinery import Joiner, loft, material, rivet
from parts import sweep
from refine import unit
from relief import evened
from remodel import Family, Look, Model, run

#: A boiler's outline from the floor up: its height and the two corners of the first quarter, from its own middle.
RINGS = ((-488, (109, 45), (45, 108)), (-296, (109, 45), (45, 108)), (-168, (280, 69), (116, 167)), (-8, (280, 69), (116, 167)), (152, (153, 46), (63, 111)))
STACK = ((152, (60, 23), (25, 56)), (488, (60, 23), (25, 56)))
#: What 21_1 draws, in shares of its width and height from the top: plain plates, square bosses, a vent and a grate.
PLATES = ((.03, .05, .31, .33), (.02, .34, .30, .44), (.47, .37, .58, .49), (.37, .56, .56, .72), (.40, .73, .81, .91), (.03, .82, .38, .98), (.40, .93, .81, .98), (.35, .05, .44, .33))
BOSSES = ((.47, .13, .77, .34), (.03, .455, .20, .555), (.60, .60, .77, .71))
VENTS = ((.60, .49, .77, .59), (.03, .67, .32, .81))
#: How the page lies on the foot and the two shoulders: its copper edge upright, then along the belt.
LAID = {0: (0, 1, 2, 3), 1: (1, 2, 3, 0), 3: (3, 0, 1, 2)}


def ring(z, first, second, middle):
    """The eight corners of a boiler at height `z`, round (0, `middle`)."""
    quarter = [first, second]
    around = quarter + [(-x, y) for x, y in quarter[::-1]] + [(-x, -y) for x, y in quarter] + [(x, -y) for x, y in quarter[::-1]]
    return np.array([(x, y + middle, z) for x, y in around], float)


def part_of(side, share):
    """The corners of the part `share` (left, top, right, bottom) of a four-cornered side given foot first."""
    left, top, right, bottom = share
    low = [side[0] + (side[1] - side[0]) * x for x in (left, right)]
    high = [side[3] + (side[2] - side[3]) * x for x in (left, right)]
    return np.array([high[0] + (low[0] - high[0]) * bottom, high[1] + (low[1] - high[1]) * bottom, high[1] + (low[1] - high[1]) * top, high[0] + (low[0] - high[0]) * top])


def machined(model, side, way, narrow):
    """A side as 21_1 draws it: riveted plates, stepped bosses and vents on a dark field, a copper strap down one edge."""
    plate(model, "field", side, way, .6, .2, low=-2)
    for share in PLATES[::2] if narrow else PLATES:
        plate(model, "bronze", part_of(side, share), way, 2.4, .8, tint=1 + model.rng.uniform(-.09, .09))
    for share in BOSSES[::2] if narrow else BOSSES:
        spots = part_of(side, share)
        wide = .16 * min(np.linalg.norm(spots[1] - spots[0]), np.linalg.norm(spots[2] - spots[1]))
        framed(model, spots, way, wide, 3.8, "dark", "black")
    for share in VENTS[1:] if narrow else VENTS:
        spots = part_of(side, share)
        slotted(model, spots, way, .10 * np.linalg.norm(spots[1] - spots[0]), 3.6)
    strap = part_of(side, (.84, .01, .985, .99))
    plate(model, "copper", strap, way, 4.0, 1.1)
    for share in (.1, .5, .9):
        spot = part_of(strap, (.5, share, .5, share))[0]
        model.add("copper", rivet(spot + way * 3.8, way, 3.0, 6), 1.2)


def fire_door(model, side, way):
    """A pane of thick red glass in a heavy frame, a boss at each corner."""
    inner = shrunk(side, 17.0)
    pane = shrunk(side, 13.0)
    model.lay("glass", loft, [pane - way * 3, pane + way * 2.4], crease=20.0)
    for i in range(4):
        j = (i + 1) % 4
        plate(model, "bronze", [side[i], side[j], inner[j], inner[i]], way, 8.0, 2.0)
        spot = (side[i] + inner[i]) / 2 + way * 7.6
        model.add("copper", rivet(spot, way, 5.0, 10), 1.15)


def paneled(model, side, way):
    """A side of four mitered panels, two over two."""
    for left, top in ((0, 0), (.5, 0), (0, .5), (.5, .5)):
        framed(model, part_of(side, (left, top, left + .5, top + .5)), way, 9.0, 5.0)


def belt(model, side, way, inward):
    """A side of the belt: a fire door on the four broad sides, panels between them, nothing where the duct joins."""
    if abs(way[0]) > .9 or way[1] * inward < -.9:
        fire_door(model, side, way)
    elif way[1] * inward < .9:
        paneled(model, side, way)


def sides_of(low, high):
    """(corners foot first, outward way) of the sides between two rings."""
    middle = (low.mean(0) + high.mean(0)) / 2
    for i in range(8):
        j = (i + 1) % 8
        side = np.array([low[i], low[j], high[j], high[i]])
        way = outward(side, middle)
        if np.cross(side[1] - side[0], side[2] - side[1]) @ way < 0:
            side = side[[1, 0, 3, 2]]
        yield side, way


def collar(model, corners, size):
    """A heavy bronze molding round a ring of corners."""
    closed = np.concatenate([corners, corners[:1]])
    for a, b in zip(closed, closed[1:]):
        way = unit(b - a) * size * .4
        model.add("bronze", sweep(np.linspace(a - way, b + way, 3), size, 8, (.4, 60.0)))


def boiler(model, middle):
    """One boiler: its foot, the belt of fire doors and panels between two sloping shoulders, its lid and its stack."""
    inward = -np.sign(middle)
    rings = [ring(*one, middle) for one in RINGS]
    for number, (low, high) in enumerate(zip(rings, rings[1:])):
        for side, way in sides_of(low, high):
            if number == 2:
                belt(model, side, way, inward)
            else:
                machined(model, side[list(LAID[number])], way, number == 0)
    stack = [ring(*one, middle) for one in STACK]
    for side, way in sides_of(*stack):
        machined(model, side, way, True)
    plate(model, "scale", rings[4], np.array((0, 0, 1.0)), 2.0, .6, low=-4)
    for corners, size in ((rings[0] + (0, 0, 5), 6.0), (rings[1], 6.0), (rings[2], 8.0), (rings[3], 8.0), (rings[4], 6.0), (stack[0] + (0, 0, 5), 6.0), (stack[1] - (0, 0, 4), 6.0)):
        collar(model, corners, size)
    mouth(model, stack[1], (0, middle, 0))


def mouth(model, rim, middle):
    """The open top of a stack: its lip and the sooty tube inside."""
    up, inner = np.array((0, 0, 1.0)), shrunk(rim, 7.0)
    plate(model, "black", inner - 70 * up, up, 1.0, .2)
    for a, b, c, d in zip(rim, np.roll(rim, -1, 0), np.roll(inner, -1, 0), inner):
        plate(model, "bronze", [a, b, c, d], up, 2.0, .5, low=-3)
        out = unit((c + d) / 2 * (1, 1, 0) - middle)
        model.lay("dark", loft, [np.array([d, c, c - 70 * up, d - 70 * up]) + out * by for by in (0, 5)], crease=20.0)


def furnace(shell):
    """The whole furnace."""
    model = Joiner(seed=13, vary=.05)
    for middle in (-226, 226):
        boiler(model, middle)
    section = np.array(((0, -168), (74, -136), (74, -40), (0, -8), (-74, -40), (-74, -136)), float)
    for a, b in zip(section, np.roll(section, -1, 0)):
        side = np.array([(a[0], -59, a[1]), (a[0], 59, a[1]), (b[0], 59, b[1]), (b[0], -59, b[1])])
        slotted(model, side, outward(side, np.array((0, 0, -88.0))), 13.0, 7.0)
        model.add("bronze", sweep(np.linspace(side[0], side[1], 3), 5.0, 8, (.4, 60.0)))
    field = Model()
    field.rows = {"field": model.rows.pop("field")}
    model.rows["field"] = evened(field, 34.0).rows["field"]
    return model


SKINS = {"bronze": partial(material, BRONZE, (128, 88, 26), 1, 1024, .35), "field": partial(material, BRONZE, (106, 74, 24), 7, 1024, .4), "dark": partial(material, BRONZE, (62, 46, 20), 2, 512, .4), "copper": partial(material, BRONZE, (112, 48, 18), 5, 512, .35),
         "scale": partial(material, BRONZE, (92, 74, 44), 6, 512, .5), "black": partial(material, BRONZE, (18, 14, 9), 4, 512), "glass": red_glass}
METAL = Look(True, glossiness=50, specular=1.0, mirror=.55)
LOOKS = {**dict.fromkeys(SKINS, METAL), "black": Look(True), "glass": Look(True, glossiness=120, specular=1.4, glow=.9)}
FAMILY = Family("dwarven_furnace", {"dr_frnc": furnace}, SKINS, LOOKS, reach=60.0, shade=.6, thin=(1.2, 2.5, 6.0, 5.0))

if __name__ == "__main__":
    run(FAMILY, __doc__)
