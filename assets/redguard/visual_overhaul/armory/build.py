"""Build the palace armory's wall: halberds with a forged axe head, leaf-bladed spears, and the checkered heater shields."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from joinery import Joiner, material, rivet, shaped, turned_about
from parts import circle, lathe, runs, sweep
from pikes.build import blade
from relief import Layer, box, carved, every, less, polygon, rim
from remodel import Family, Look, run
from scans import Stuff

ASH = Stuff("Wood062", .7, relief=2.2, contrast=1.0, gloss=.22)
STEEL, PAINT = Stuff("Metal023", .6, relief=1.4, contrast=.8, gloss=.65, hue=.35), Stuff("Wood067", 1.2, relief=1.2, contrast=.5, gloss=.3, hue=.1)
#: The halberd's axe as (out along the head's own line, height): its long edge, its beard, and the beak behind.
AXE = ((-11.3, 121.3), (-7.4, 118.3), (-3.4, 116.4), (-1.0, 115.0), (1.1, 115.0), (2.6, 108.6), (5.0, 104.2), (7.6, 101.4), (4.8, 101.0), (2.4, 100.8), (1.1, 94.6), (-1.0, 94.0),
       (-2.2, 92.6), (-3.6, 90.4), (-4.4, 90.8), (-5.8, 96.4), (-7.0, 102.0), (-8.4, 108.0), (-9.8, 114.0))
#: The way the head lies across the shaft, in degrees from x.
TURN = float(np.degrees(np.arctan2(6, 10)))
#: The shield's outline as (across, up), from its left shoulder round to the right one, and how far its middle stands out.
SHIELD, BOW = ((-16, 32), (-16, 1), (-14.2, -7.5), (-11.6, -15), (-8, -21), (-4, -27.2), (0, -32), (4, -27.2), (8, -21), (11.6, -15), (14.2, -7.5), (16, 1), (16, 32)), 1.6


def shaft(model, low, high, radius, seed):
    """An ash shaft, a little uneven, with an iron foot."""
    heights, rng = np.linspace(low + 3, high, 9), np.random.default_rng(seed)
    path = np.column_stack([rng.uniform(-.06, .06, (9, 2)), heights])
    path[[0, -1], :2] = 0
    model.add("ash", sweep(path, radius * (1 + rng.uniform(-.03, .03, 9)), 10, (.3, 60.0)))
    model.add("steel", lathe((0, 0, 0), (0, 0, 1), ((low, .02), (low + 1.2, .55 * radius), (low + 3.6, 1.16 * radius), (low + 6, 1.2 * radius), (low + 6.2, radius)), 10, (.3, 40.0)))


def langets(model, low, high, radius, turn):
    """Two iron strips nailed down the shaft below a head."""
    for way in (turn + 90, turn - 90):
        side = np.array((np.cos(np.radians(way)), np.sin(np.radians(way)), 0))
        model.board("steel", side * radius + (0, 0, low), side * radius + (0, 0, high), .7, .28, up=side, bevel=.08, tile=30.0)
        for z in (low + 1.6, (low + high) / 2, high - 3):
            model.add("steel", rivet(side * (radius + .14) + (0, 0, z), side, .2))


def halberd(shell):
    """The halberd: axe, beak and spike on a socket ring, on the source's measures."""
    model = Joiner(seed=1, vary=.03)
    shaft(model, 0, 94, .95, 1)
    langets(model, 74, 95, .95, TURN)
    model.add("steel", lathe((0, 0, 0), (0, 0, 1), ((91, 1.0), (91.2, 1.5), (92.6, 1.5), (93, 1.2), (114, 1.15), (114.4, 1.55), (115.8, 1.5), (116.4, .95), (118, .8), (124, .5), (128, .02)), 10, (.3, 40.0)))
    for half, inner in ((.5, 1.0), (.95, .72)):
        spots = np.array((-2.4, 105)) + (np.array(AXE) - (-2.4, 105)) * inner
        model.add("steel", turned_about(shaped(spots, -half, half, 1, bevel=.42, crease=20.0), TURN), 1.0 if inner == 1 else .93)
    return model


def spear(shell):
    """The spear: a leaf blade with a ridge, its socket, two rings and a cord binding."""
    model = Joiner(seed=2, vary=.03)
    shaft(model, -64, 47, .85, 2)
    model.add("steel", lathe((0, 0, 0), (0, 0, 1), ((41.6, .9), (41.8, 1.2), (42.8, 1.2), (43, 1.02), (49, .85), (49.2, 1.15), (50.2, 1.1), (50.6, .7), (54, .5)), 10, (.3, 40.0)))
    model.add("steel", blade(50.4, 64, 1.55, .55))
    coil = np.linspace(0, 2 * np.pi * 7, 71)
    model.add("cord", sweep(np.column_stack([1.0 * np.cos(coil), 1.0 * np.sin(coil), 38.2 + coil / coil[-1] * 3.0]), .22, 5, (.1, 20.0)))
    return model


def bowed(x, y):
    """How far the shield's face stands out at a place."""
    return BOW * np.clip(1 - (np.abs(x) / 16) ** 2, 0, 1) * np.clip((y + 34) / 20, 0, 1)


def spaced(line, count):
    """`count` points evenly along a line, its corners kept straight."""
    along = runs(line)
    return np.column_stack([np.interp(np.linspace(0, along[-1], count), along, line[:, axis]) for axis in range(line.shape[1])])


def facing(model, skin, base, sign):
    """The shield's front or back, bowed, drawn with its page."""
    edge = spaced(np.array((*SHIELD, SHIELD[0]), float), 65)[:-1] * .985
    middle, shares = np.array((0, 4.0)), np.array((0, .3, .58, .82, 1))[:, None, None]
    flat = middle + shares * (edge - middle)
    points = np.dstack([flat[..., 0], base + bowed(flat[..., 0], flat[..., 1]), flat[..., 1]])
    uv = np.dstack([.5 + sign * flat[..., 0] / 32, (32 - flat[..., 1]) / 64])
    around = np.arange(65) % 64
    rows = loft_faces(points[:, around], uv[:, around], sign)
    model.add(skin, rows)


def loft_faces(points, uv, sign):
    """Corner rows of rings of `points` facing y `sign`, smooth."""
    first, second = np.gradient(points, axis=0), np.gradient(points, axis=1)
    normal = np.cross(first, second)
    normal[0] = (0, 1, 0)
    normal *= np.sign(normal[..., 1:2] * sign)
    normal /= np.maximum(np.linalg.norm(normal, axis=2, keepdims=True), 1e-9)
    whole = np.dstack([points, normal, uv])
    a, b, c, d = whole[:-1, :-1], whole[:-1, 1:], whole[1:, 1:], whole[1:, :-1]
    tris = np.concatenate([np.stack([a, d, c], 2), np.stack([a, c, b], 2)]).reshape(-1, 3, 8)
    turned = np.cross(tris[:, 1, :3] - tris[:, 0, :3], tris[:, 2, :3] - tris[:, 0, :3])
    tris = tris[np.linalg.norm(turned, axis=1) > 1e-6]
    turned = np.cross(tris[:, 1, :3] - tris[:, 0, :3], tris[:, 2, :3] - tris[:, 0, :3])
    tris[turned[:, 1] * sign < 0] = tris[turned[:, 1] * sign < 0][:, ::-1]
    return tris.reshape(-1, 8)


def shield(shell):
    """The heater shield: a bowed board, painted in front, edged with a riveted steel rim, two straps behind."""
    model = Joiner(seed=3, vary=.03)
    facing(model, "119_4", -.6, 1)
    facing(model, "back", -1.3, -1)
    edge = np.array([(x, -.95 + bowed(x, z), z) for x, z in SHIELD], float)
    outline = np.array([(np.cos(a) * 1.0, np.sin(a) * .75) for a in np.linspace(0, 2 * np.pi, 9)])
    sides = (edge[[0, 1, 2, 3, 4, 5, 6]], edge[[6, 7, 8, 9, 10, 11, 12]], np.array([(x, -.95 + bowed(x, 32), 32) for x in np.linspace(16, -16, 9)]))
    for line in sides:
        path = spaced(line, 13)
        model.add("steel", sweep(path, 1.0, outline, (.3, 40.0), up=(0, 1, 0), turned=True))
        for spot in path[1:-1:2]:
            inward = np.array((0, 0, 2)) - spot
            model.add("steel", rivet(spot + (inward[0] * .02, .72, inward[2] * .02), (0, 1, 0), .34))
    for z in (12, -4):
        path = np.array([(x, -1.4 + bowed(x, z) - 1.6 * np.cos(x / 9 * np.pi / 2), z) for x in np.linspace(-9, 9, 9)])
        model.add("leather", sweep(path, 1.0, circle(8) * (1.3, .22), (.3, 30.0), up=(0, 1, 0), turned=True))
    return model


def heraldry():
    """The shield's face: worn black and white squares about a red lozenge with a dark edge."""
    lozenge = polygon((32, 8), (56, 64), (32, 120), (8, 64))
    checks = less(every(*(box(8 * x, 8 * y, 8 * x + 8, 8 * y + 8) for y in range(16) for x in range(8) if (x + y) % 2)), lozenge)
    layers = (Layer(rim(lozenge, 1.4), .1, PAINT, (44, 12, 10), lift=2.0, flat=True), Layer(lozenge, .1, PAINT, (98, 18, 14), lift=2.0, flat=True, wear=.15, fade=.05),
              Layer(checks, .1, PAINT, (30, 29, 28), lift=1.5, flat=True, wear=.1, fade=.15))
    return carved("119_4", PAINT, layers, (176, 168, 150), tiling=False, bright=.85)


SKINS = {"ash": partial(material, ASH, (72, 36, 24), 1, 512), "steel": partial(material, STEEL, (112, 112, 112), 2, 512, .1), "119_4": heraldry,
         "back": partial(material, ASH, (84, 60, 40), 4, 512), "leather": partial(material, Stuff("Leather026", .6, relief=1.0, contrast=.8, gloss=.25), (66, 42, 28), 5, 256),
         "cord": partial(material, Stuff("Fabric030", .5, relief=1.2, contrast=.8, gloss=.1), (96, 76, 50), 6, 256)}
FAMILY = Family("armory", {"ar-hlbrd": halberd, "ar_spear": spear, "ar_sheld": shield}, SKINS,
                {**{skin: Look(glossiness=18, specular=.3) for skin in SKINS}, "steel": Look(glossiness=70, specular=1.1, mirror=.3), "119_4": Look(glossiness=35, specular=.5)},
                reach=4.0, shade=.5, thin=.25)

if __name__ == "__main__":
    run(FAMILY, __doc__)
