"""Build the storage: the framed crate, the barrel, the powder barrel with its fuse, and the tavern's great cask."""
from functools import partial
from itertools import product
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from cage_sculpt import spline
from joinery import Joiner, head, hoop, material, moved, rivet, staves, turned_about
from parts import lathe, sweep
from remodel import Family, Look, run
from scans import Stuff
from skins import rope_skin

PINE, OAK = Stuff("Wood062", .9, relief=2.6, contrast=.95, gloss=.14), Stuff("Wood067", .9, relief=2.4, contrast=1.0, gloss=.18)
IRON = Stuff("Metal023", .8, relief=1.6, contrast=.7, gloss=.5, hue=.55)
#: The barrel's outline and the cask's, end to end, as (height, radius).
BARREL = tuple((z, 22.6 + 7.9 * np.cos(z / 32 * np.pi / 2) ** .8) for z in np.linspace(-32, 32, 7))
CASK = tuple((z, 50.4 + 11.4 * np.cos(z / 64 * np.pi / 2) ** .8) for z in np.linspace(-64, 64, 9))


def crate(shell):
    """A pine crate: twelve nailed frame timbers with five boards let into every side."""
    model, half, wide = Joiner(seed=1, vary=.10), 32.0, 9.2
    corners = list(product((-1, 1), repeat=2))
    for a, b in corners:
        low, high = sorted((a * half, a * (half - wide))), sorted((b * half, b * (half - wide)))
        model.box("pine", (low[0], high[0], -half + wide - .4), (low[1], high[1], half - wide + .4), 2, bevel=.8, stations=1)
        model.box("pine", (-half, low[0], high[0]), (half, low[1], high[1]), 0, bevel=.8, stations=1)
        model.box("pine", (low[0], -half + wide, high[0]), (low[1], half - wide, high[1]), 1, bevel=.8, stations=1)
    edges = np.linspace(-half + wide - .6, half - wide + .6, 6)
    for axis, side in product(range(3), (-1, 1)):
        across, along = (2, 1 - axis) if axis < 2 else (1, 0)
        for low, high in zip(edges, edges[1:]):
            start, end = np.empty(3), np.empty(3)
            start[axis], end[axis] = sorted((side * (half - 2.6 + model.rng.uniform(-.3, .3)), side * (half - 5)))
            start[across], end[across] = low + .12, high - .12
            start[along], end[along] = edges[0], edges[-1]
            model.box("pine", start, end, along, bevel=.55, stations=2, seen=side * np.eye(3)[axis])
        nail(model, axis, side, half, wide)
    return model


def nail(model, axis, side, half, wide):
    """Drive two nails into both ends of the frame timbers on one side of the crate."""
    way, others = side * np.eye(3)[axis], [i for i in range(3) if i != axis]
    for a, b, step in product((-1, 1), (-1, 1), (.3, .75)):
        spot = side * half * np.eye(3)[axis]
        spot[others] = a * (half - wide * step), b * (half - wide * (1.05 - step))
        model.add("iron", rivet(spot, way, .75), .9)


def cooped(profile, count, hoops, skins, seed, heads=4, sunk=2.0, iron=1.0):
    """A closed barrel round z: `count` staves, a sunk head at both ends, and `hoops` (middle, width) with rivets."""
    model, (stave, lid) = Joiner(seed=seed), skins
    for rows, tint in staves(profile, count, 2.4, seed, .55):
        model.add(stave, rows, tint)
    for side in (-1, 1):
        end, radius = profile[0 if side < 0 else -1]
        low, high = sorted((end - side * sunk, end - side * (sunk + 1.8)))
        for rows, tint in head(radius - 1.6, low, high, heads, seed + 40 + side, 35 * side + seed):
            model.add(lid, rows, tint)
    for middle, wide in hoops:
        model.add("iron", hoop(profile, middle + wide / 2, middle - wide / 2, iron))
        out = np.interp(middle, *np.array(profile).T) + iron
        for turn, step in product(np.radians((20, 140, 260)), (-1, 1)):
            angle = turn + step * 2.2 / out
            way = np.array((np.cos(angle), np.sin(angle), 0))
            model.add("iron", rivet(way * (out - .1) + (0, 0, middle), way, .11 * wide + .35), 1.1)
    return model


def barrel(shell):
    """The red-brown barrel under two broad riveted hoops."""
    return cooped(BARREL, 16, ((-16.4, 6.4), (16.4, 6.4)), ("red oak", "red oak"), 3)


def powder(shell):
    """The powder barrel: gray staves, some stained by sulfur, a stained lid, and a rope fuse out of its middle."""
    model = cooped(BARREL, 16, ((-16.4, 6.0), (16.4, 6.0)), ("gray oak", "sulfur"), 4)
    for number, (rows, tint) in enumerate(staves(BARREL, 16, 2.4, 4, .55)):
        if number in (2, 3, 9, 14):
            model.add("sulfur", moved(rows, .06 * np.array((np.cos(number * np.pi / 8 + .2), np.sin(number * np.pi / 8 + .2), 0))), tint)
    model.add("iron", lathe((0, 0, 29.6), (0, 0, 1), ((0, 4.4), (.7, 4.2), (.9, 3.4), (.9, 1.6)), 14, (.3, 40.0)))
    path = spline(np.array(((0, 0, 28), (.2, 0, 32), (-1.9, 1.3, 38), (.2, .4, 45), (1.0, 1.7, 51.4)), float), steps=4)
    model.add("rope", sweep(path, np.linspace(1.75, 1.55, len(path)), 8, (1.0, 9.0)))
    for turn in np.radians((0, 75, 150, 220, 300)):
        way = np.array((np.cos(turn), np.sin(turn), 1.3))
        model.add("rope", sweep([path[-1] - (0, 0, .4), path[-1] + way * 1.1, path[-1] + way * (1.9, 1.9, 1.7)], (.55, .42, .12), 4, (.5, 9.0)), .9)
    return model


def cask(shell):
    """The tavern's great cask on its side: blackened staves, blued hoops, a pale head with its bung."""
    model = cooped(CASK, 22, ((-38.4, 13.4), (38.4, 13.4)), ("black oak", "pale oak"), 6, 7, 4.0, 1.5)
    for middle in (-60.5, 60.5):
        model.add("iron", hoop(CASK, middle + 2.6, middle - 2.6, 1.0))
    laid = Joiner()
    for skin, parts in model.rows.items():
        for part in parts:
            laid.add("blued iron" if skin == "iron" else skin, turned_about(part[:, :8], 90, 0), part[:, 8:])
    for side in (-1, 1):
        laid.add("bung", lathe((0, side * 59, -37), (0, side, 0), ((0, 4.6), (1.2, 4.5), (1.4, 3.6), (4.2, 3.2), (4.5, 2.8), (4.5, .02)), 14, (.6, 40.0)))
    return laid


SKINS = {"pine": partial(material, PINE, (138, 92, 56), 1), "red oak": partial(material, OAK, (86, 43, 27), 2),
         "gray oak": partial(material, PINE, (92, 80, 54), 3), "sulfur": partial(material, PINE, (98, 87, 36), 4),
         "black oak": partial(material, OAK, (52, 33, 27), 5), "pale oak": partial(material, PINE, (104, 80, 52), 6),
         "bung": partial(material, OAK, (120, 72, 50), 7, 512), "iron": partial(material, IRON, (86, 88, 91), 8),
         "blued iron": partial(material, IRON, (56, 68, 80), 9),
         "rope": partial(rope_skin, 256, 3, (.58, .45, .29), (.12, .07, .04), 5)}
METAL = Look(glossiness=45, specular=.9, mirror=.35, cube="textures" + chr(92) + "cubemaps" + chr(92) + "shinydull_e.dds")
LOOKS = {"iron": METAL, "blued iron": METAL}
MODELS = {"mkcrate1": crate, "barrel": barrel, "cv_brl01": powder, "tv_barrl": cask}
FAMILY = Family("cooperage", MODELS, SKINS, LOOKS, reach=9.0, shade=.55, thin=(.7, 1.6, 2.0, 1.6))

if __name__ == "__main__":
    run(FAMILY, __doc__)
