"""Build the catacombs' iron brazier, the golden four-legged pedestal of the soul gem, and the two trap blades."""
from functools import partial
from pathlib import Path
import sys

import numpy as np
from scipy.interpolate import PchipInterpolator

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from fire_bowls.build import coals
from joinery import Joiner, loft, material, patchy, turned_about
from parts import lathe, sweep
from refine import unit
from relief import evened
from remodel import Family, Look, run
from scans import Stuff

IRON = Stuff("Metal007", .6, relief=1.6, contrast=1.4, gloss=.4)
GOLD = Stuff("Metal007", .5, relief=.6, contrast=.8, gloss=.7)
#: The pedestal's leg, foot to middle: (out, height, half width) of its outer face, (out, height) of its ridge.
LEG = np.array(((55.9, -40, 9.2, 41, -40), (42.4, -23, 4.3, 36.8, -30), (19.8, -5, 2.9, 15.6, -9), (12.7, 8, 2.9, 9.2, .4), (2, 12.4, 2.9, 1.5, 3)))
#: The edge of the swinging blade and the flat of its cheeks inside it, corner by corner.
AXE_EDGE = ((0, 72), (32, 40), (48, 8), (64, -40), (32, -56), (32, -72), (-32, -72), (-32, -56), (-64, -40), (-48, 8), (-32, 40))
AXE_CHEEK = ((0, 56), (24, 32), (40, 0), (48, -32), (24, -48), (16, -64), (-16, -64), (-24, -48), (-48, -32), (-40, 0), (-24, 32))


def brazier(shell):
    """The iron brazier: a flared pan of coals on a stem, held up by four bars bent at the hip and the knee."""
    model = Joiner(seed=5, vary=.07)
    outline = ((8, .1), (8, 4), (14, 3.2), (14.6, 4.2), (15.6, 4.4), (17, 8), (21, 19), (21.8, 20.2), (27.4, 27.2), (28.2, 27.6), (30.6, 24.2), (31, 23.2), (30.6, 22), (28.4, 20), (25.4, 14), (24.6, .1))
    model.add("iron", lathe((-1, 0, 0), (0, 0, 1), outline, 32, (3.0, 60.0)))
    model.add("iron", lathe((-1, 0, 0), (0, 0, 1), ((-10.4, .1), (-10.4, 3), (-9, 4.2), (-5.4, 4.2), (-4.6, 3.1), (8.4, 2.9)), 16, (.6, 60.0)))
    path = np.array(((1.5, -8.2), (6, -4.6), (9.3, -1.6), (10.4, -1), (11.3, -1.9), (15.6, -6), (20.2, -10.1), (20.9, -11), (20.2, -12.2), (15.8, -19), (11.4, -26.4), (11, -27.6), (11.9, -28.6), (21, -37.4), (31.6, -46.6)))
    ring = np.array(((-1.9, -1), (-1.5, -1.4), (1.5, -1.4), (1.9, -1), (1.9, 1), (1.5, 1.4), (-1.5, 1.4), (-1.9, 1), (-1.9, -1)))
    for turn in (0, 90, 180, 270):
        bar = sweep(np.column_stack([path[:, 0], 0 * path[:, 0], path[:, 1]]), np.linspace(1.05, .95, 15), ring, (.6, 60.0), up=(0, 1, 0), turned=True)
        rows = turned_about(bar, turn)
        rows[:, 0] -= 1
        model.add("iron", rows, 1 + model.rng.uniform(-.08, .08))
        way = np.array((np.cos(np.radians(turn)), np.sin(np.radians(turn)), 0))
        model.rivets("iron", [(-1, 0, -7.4) + way * 4.1], way, .9)
    coals(model, (-1, 0, 25.6), 17, 3.2, 40, 8)
    return model


def leg_place(t, across, height, side=0):
    """A place on the pedestal's leg at `t` (0 foot .. 4 middle): `across` its outer face, or one `side` from edge to ridge."""
    line = PchipInterpolator(np.arange(5), LEG)
    out, z, half, inner, low = line(t).T
    ahead = line.derivative()(t)
    way = unit(np.column_stack([ahead[:, 0], 0 * out, ahead[:, 1]]))
    if side:
        edge, ridge = np.column_stack([out, side * half, z]), np.column_stack([inner, 0 * out, low])
        off = unit(np.cross(way, ridge - edge))
        off = off * np.sign(off[:, 1:2] * side)
        return edge + (ridge - edge) * across[:, None] + off * height
    face = np.cross(np.broadcast_to((0, 1.0, 0), way.shape), way)
    face = face * np.sign(face[:, 2:])
    return np.column_stack([out, half * across, z]) + face * height


def spiral(middle, size, start, turns, stretch, count=18):
    """(t, across) places winding in on `middle`."""
    turn, shrink = start + np.linspace(0, turns * 2 * np.pi, count), np.linspace(1, .15, count)
    return middle[0] + size * shrink * np.cos(turn) * stretch, middle[1] + size * shrink * np.sin(turn)


def filigree():
    """The lines worked on a leg: scrolls and flutes down both sides, a knot between borders on its foot."""
    wires, along = [], np.linspace(.12, 2.75, 60)
    for side in (-1, 1):
        wires.append(leg_place(along, .5 + .2 * np.sin(along * 7), .25, side))
        for i, at in enumerate(np.arange(.32, 2.7, .449)):
            wires.append(leg_place(*spiral((at, .5 + (.12 if i % 2 else -.12)), .2, i * np.pi, 1.4 * (-1) ** i, .75), .3, side))
        wires += [leg_place(np.full(6, at), np.linspace(.12, .86, 6), .2, side) for at in np.arange(2.9, 3.95, .15)]
        k = np.linspace(0, 1, 40)
        wires.append(leg_place(.1 + 1.0 * k, side * .62 * np.cos(k * 2.5 * np.pi) * (1 - .3 * k), .1))
        wires += [leg_place(*spiral((at, side * .42), .27, np.pi * (at > .3), side * 1.2, .55), .1) for at in (.16, .56)]
        wires.append(leg_place(np.linspace(.03, 1.25, 20), np.full(20, side * .84), .05))
    return np.vstack([sweep(wire, .34, 5, (.2, 30.0)) for wire in wires])


def leg():
    """One golden leg: a broad outer face, both sides drawn together to a ridge underneath."""
    t = np.linspace(0, 4, 41)
    lines = ((.1, 0, 1), (.92, 0, 0), (0, .15, 0), (-.92, 0, 0), (.1, 0, -1), (.55, .25, -1), (.93, 0, -1), (.93, 0, 1), (.55, .25, 1))
    return loft(np.stack([leg_place(t, np.full(41, float(across)), height, side) for across, height, side in lines], 1), crease=35.0, tile=60.0)


def diamond(size, z, cut=.12):
    """An eight-cornered ring at `z`: a square standing on its corners `size` out, each corner cut."""
    corners = np.array(((1, 0), (0, 1), (-1, 0), (0, -1)), float)
    return np.array([(*(corner * (1 - cut) + near * cut) * size, z) for i, corner in enumerate(corners) for near in (corners[i - 1], corners[(i + 1) % 4])])


def gem_face(model, turn):
    """One face of the pedestal's crown: a green stone in a three-sided setting, with a notch cut above it."""
    base, tip = np.array((3.5, 3.5, 19.2)), np.array((0, 0, 32.0))
    up, side = unit(tip - base), unit(np.array((-1.0, 1, 0)))
    out = np.cross(side, up) * np.sign(np.cross(side, up)[0])
    place = lambda a, b, c: base + side * a + up * b + out * c
    gem = [[place(a * s, .6 + b * s, c) for a, b in ((-2.9, 0), (2.9, 0), (0, 3.6))] for s, c in ((1, -.2), (1, .15), (.7, .5), (.05, .6))]
    setting = np.array([place(a, b, .15) for a, b in ((-3.5, .2), (3.5, .2), (0, 4.7), (-3.5, .2))])
    notch = [[place(a * s, 6.4 + b * s, c) for a, b in ((-.9, 0), (.9, 0), (0, 2.6))] for s, c in ((1, -.2), (.9, .06))]
    for skin, rows in (("green", loft(gem, crease=12.0, tile=20.0)), ("gold", sweep(setting, .34, 6, (.2, 30.0))), ("dark", loft(notch, tile=20.0)),
                       ("bead", lathe(place(0, 1.9, .3), out, ((0, .95), (.35, .85), (.6, .5), (.7, .02)), 12))):
        model.add(skin, turned_about(rows, turn))


def horn(line, count, shape, up=None, ridged=0):
    """A horn through (out, height, thickness) places, its first `ridged` stations ringed."""
    line = PchipInterpolator(np.arange(len(line)), line)(np.linspace(0, len(line) - 1, count))
    size = line[:, 2] * (1 + .12 * np.cos(np.arange(count) * 2.4) * (np.arange(count) < ridged))
    return sweep(np.column_stack([line[:, 0], 0 * size, line[:, 1]]), size, shape, (.4, 40.0), up=up)


def pedestal(shell):
    """The golden pedestal: four engraved legs, a flared square plate, a jeweled crown, four silver horns and four gold ones."""
    model = Joiner(seed=7, vary=.03)
    plate = ((5, 11.6), (5.6, 12.6), (8, 14.4), (13.6, 17), (15.4, 17.5), (15.8, 18), (15.4, 18.5), (12.6, 18.5), (12.2, 18.1), (8.4, 18.1), (7.9, 18.8), (7, 19.1), (4.4, 24), (.6, 31.8), (.1, 32))
    model.lay("gold", loft, [diamond(*one) for one in plate], crease=30.0, tile=60.0)
    blade = np.array(((-1, 0), (0, -.7), (1, 0), (0, .7), (-1, 0)))
    for turn in (0, 90, 180, 270):
        model.add("gold", turned_about(leg(), turn + 45))
        model.add("dark", turned_about(filigree(), turn + 45))
        gem_face(model, turn)
        model.add("silver", turned_about(horn(((5.2, 20.8, 1.7), (15.5, 22.4, 1.35), (24, 30.2, .9), (31, 28, .08)), 22, 9, ridged=12), turn))
        model.add("gold", turned_about(horn(((1.2, 30, .8), (6.9, 28.6, 1.1), (9.6, 34, 1.25), (8.8, 40, .06)), 16, blade, (0, 1, 0)), turn + 45))
    return model


def ground_blade(edge, cheek, axis, seed, nicks):
    """A blade ground to an edge all round: flat cheeks, a hollow bevel, and `nicks` broken out of the edge."""
    model, rng = Joiner(seed=seed), np.random.default_rng(seed)
    dents = rng.uniform(0, .02, len(edge))
    dents[rng.choice(len(edge), nicks, replace=False)] += rng.uniform(.06, .22, nicks)
    edge = edge + (cheek - edge) * dents[:, None]
    loops = []
    for share, z in ((0, -4), (.12, -3.5), (.55, -1.35), (.97, -.18), (1, 0), (.97, .18), (.55, 1.35), (.12, 3.5), (0, 4)):
        flat = cheek + (edge - cheek) * share
        loops.append(np.insert(flat, axis, z, 1))
    rows = loft(loops, seed, crease=28.0, tile=150.0).reshape(-1, 3, 8)
    beveled = np.abs(rows[:, :, axis]).mean(1) < 3.4
    model.add("steel", rows[~beveled].reshape(-1, 8))
    model.add("ground", rows[beveled].reshape(-1, 8))
    evened(model, 14.0)
    return model


def swinging(shell):
    """The swinging blade, shaped like a broad spade under its stub."""
    at = np.concatenate([np.linspace(i, i + 1, 9)[:-1] for i in range(11)])
    curves = [np.column_stack([np.interp(at, np.arange(12), np.array((*line, line[0]), float)[:, k]) for k in (0, 1)]) for line in (AXE_EDGE, AXE_CHEEK)]
    return ground_blade(*curves, 2, 4, 9)


def disc(shell):
    """The round blade that turns in its slot."""
    turn = np.linspace(0, 2 * np.pi, 97)[:-1]
    ring = np.column_stack([np.cos(turn), np.sin(turn)])
    return ground_blade(127 * ring, 101 * ring, 1, 9, 13)


COAL = Stuff("Rock030", .5, relief=3.0, contrast=1.9, gloss=.1, hue=.3)
SKINS = {"iron": partial(patchy, IRON, (86, 84, 83), (((56, 44, 36), .25, .6),), 1, 1024, .3, (5, 5), .9), "gold": partial(patchy, GOLD, (196, 134, 34), (((112, 66, 18), .26, .5),), 2, 1024, .2, (6, 6), 1.5),
         "dark": partial(material, GOLD, (104, 62, 18), 3, 512, .4), "silver": partial(material, GOLD, (142, 149, 174), 4, 512), "green": partial(material, GOLD, (14, 62, 16), 5, 256, 0), "bead": partial(material, GOLD, (30, 150, 34), 6, 128, 0),
         "steel": partial(patchy, IRON, (40, 40, 39), (((52, 18, 12), .07, .75), ((24, 21, 19), .3, .6)), 7, 2048, .3, (7, 7), .5), "ground": partial(patchy, IRON, (58, 58, 57), (((56, 18, 12), .1, .75), ((40, 32, 26), .22, .7)), 8, 1024, .3, (9, 9), .5), "coal": partial(material, COAL, (38, 32, 30), 6, 256), "ember": partial(material, COAL, (150, 48, 12), 7, 256)}
METAL, STONE = Look(True, glossiness=55, specular=1.1, mirror=.55), Look(True, glossiness=130, specular=1.8, mirror=.6)
LOOKS = {**dict.fromkeys(("gold", "dark", "silver"), METAL), **dict.fromkeys(("green", "bead"), STONE), "iron": Look(True, glossiness=30, specular=.6), **dict.fromkeys(("steel", "ground"), Look(True, glossiness=40, specular=.8, mirror=.3)),
         "coal": Look(glossiness=10, specular=.1), "ember": Look(True, glossiness=10, specular=.1, glow=1.6)}
FAMILY = Family("catacomb_pieces", {"cc#80brz": brazier, "sg_pdstl": pedestal, "ctblad02": swinging, "ctblade": disc}, SKINS, LOOKS, reach=10.0, shade=.55, thin=(.2, .8, 1.5, 1.6))

if __name__ == "__main__":
    run(FAMILY, __doc__)
