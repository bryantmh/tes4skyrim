"""Build the harbor tower's lookout: the watchman's tall chair, the telescope on its wall arm, and the wheel."""
from functools import partial
from pathlib import Path
import sys

import numpy as np
from scipy.interpolate import PchipInterpolator

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from joinery import Joiner, loft, material, patchy, shaped, turned_about
from organic import squared, through
from parts import lathe
from refine import unit
from remodel import Family, Look, run
from scans import Stuff

WOOD = Stuff("Wood067", .5, relief=2.0, contrast=1.3, gloss=.25, hue=.25)
BRASS = Stuff("Metal007", .5, relief=.5, contrast=.7, gloss=.7)
STEEL = Stuff("Metal007", .6, relief=1.0, contrast=1.0, gloss=.5)
#: The telescope's arm from under the tube to the wall: the four corners of each of its sections.
ARM = (((7, -28, 8.5), (16, -28, 8.5), (16, 14, 9.5), (7, 14, 9.5)), ((5.4, -13, 4), (14.8, -13, 4), (14.8, 11, 4), (5.4, 11, 4)), ((3.5, -2.5, -1), (13.5, -2.5, -1), (13.5, 9.5, -1), (3.5, 9.5, -1)),
       ((-16, 11, -22), (-7, 11, -22), (-7, 23, -22), (-16, 23, -22)), ((-14, 22, -34), (-5, 24, -34), (-8, 36, -34), (-17, 34, -34)),
       ((1, 62, -53), (1, 62, -37), (1, 70, -37), (1, 70, -53)))


def chair(shell):
    """The tall chair: legs leaning in to a boarded seat, rungs to climb by, a shaped back and one arm to lean on."""
    model = Joiner(seed=14, vary=.08)
    for foot, top in (((-40, -32), (-32, -24)), ((32, -32), (24, -24)), ((-32, 32), (-32, 32)), ((24, 32), (24, 32))):
        model.board("wood", (*foot, -136), (*top, 65), 8.2, 8.2, up=(0, 1, 0), bevel=1.0, stations=7, worn=.35)
    for z in (-96, -56, -16, 24):
        model.box("wood", (-29, 30.4, z - 3.4), (21, 35, z + 3.4), 0, bevel=1.2, stations=5, worn=.4)
        for x in (-32, 24):
            model.rivets("iron", [(x, 36, z)], (0, 1, 0), 1.1)
    for i in range(4):
        low = -36 + 16 * i
        model.box("wood", (low + .2, -28, 64.2), (low + 15.6, 36, 71.8 - .2 * (i % 2)), 1, bevel=1.0, stations=5, worn=.35)
        for y in (-24, 32):
            model.rivets("iron", [(low + x, y, 71.7) for x in (4, 12)], (0, 0, 1), .9)
    chair_back(model)
    arm = np.array(((27.5, -33), (35.5, -33), (38, -22), (43.4, -5), (44, 32), (42.5, 35.4), (29.5, 35.8), (28, 34), (27.8, -10)))
    model.lay("wood", shaped, arm, 96.2, 103.8, 2, bevel=.1, upright=True)
    return model


def chair_back(model):
    """The chair's leaning back: three upright boards under one arch, held by two battens."""
    lean, edges = np.degrees(np.arctan2(8, 48)), np.array((-36, -15.2, 7.4, 28))
    for left, right in zip(edges, edges[1:]):
        xs = np.linspace(left + .15, right - .25, 9)
        arch = 62.8 - 16.5 * np.clip((np.abs(xs + 4) - 15) / 17, 0, 1) ** 1.6
        outline = np.array([(xs[0], 0), *zip(xs, arch), (xs[-1], 0)])
        rows = turned_about(shaped(outline, -3.9, 3.9, 1, seed=int(left) + 60, bevel=.08, upright=True), lean, 0)
        rows[:, :3] += (0, -24, 71.6)
        model.add("wood", rows, 1 + model.rng.uniform(-.07, .07))
    for z, wide in ((17, 58), (43, 52)):
        y = -19.8 - z / 6
        model.box("wood", (-4 - wide / 2, y - 1, 68.2 + z), (-4 + wide / 2, y + 1.6, 75 + z), 0, bevel=.7, stations=4)
        model.rivets("iron", [(-4 + s * wide * .4, y + 1.6, 71.6 + z) for s in (-1, 0, 1)], (0, 1, 0), .9)


def telescope(shell):
    """A brass telescope drawn out in four tubes, a glass at its wide end, held by a bent steel arm."""
    model, middle, ahead = Joiner(seed=8, vary=.03), (12, 0, 15.7), (0, 1, 0)
    tubes = (((-81.6, 10.2), (-82, 11.6), (-81.6, 12.4), (-77, 12.4), (-76.4, 11.8), (-35.6, 11.0), (-35, 11.6), (-32, 11.6), (-31.2, 10.9), (-30.8, 8.5)),
             ((-31, 8.5), (11.4, 8.0), (12, 8.6), (15, 8.6), (15.8, 7.9), (16.4, 6.3)), ((16, 6.3), (34.4, 5.4), (35, 6.0), (37.8, 6.0), (38.6, 5.3), (39.2, 4.4)),
             ((39, 4.4), (51, 3.5), (51.6, 4.1), (55.6, 4.3), (57, 3.8), (57.2, 2.4), (55.4, 1.6), (53.5, 1.5)))
    for outline in tubes:
        model.add("brass", lathe(middle, ahead, outline, 28, (1.0, 60.0)))
    model.add("brass", lathe(middle, ahead, ((-76, 9.2), (-79, 9.4), (-81.6, 10.2)), 28, (1.0, 60.0)), .6)
    model.add("glass", lathe(middle, ahead, ((-80.2, .02), (-79.8, 4), (-78.6, 7.4), (-77, 9.6)), 28, (1.0, 60.0)))
    model.add("dark", lathe(middle, (0, -1, 0), ((-54, .02), (-54, 1.7)), 14))
    for y, r in ((-27, 9.0), (8, 8.7)):
        model.add("steel", lathe(middle, ahead, ((y - 2.6, r - .8), (y - 2.6, r + .5), (y - 2, r + .9), (y + 2, r + .9), (y + 2.6, r + .5), (y + 2.6, r - .8)), 28, (1.0, 40.0)))
    places = np.array((0, .5, 1, 3.2, 4.4, 7.2))
    corners = PchipInterpolator(places, np.array(ARM, float))(np.linspace(0, places[-1], 30))
    u, v = squared(20, .55)
    model.lay("steel", loft, through(corners, u[None], v[None]), crease=50.0, tile=60)
    return model


def felly(model, way, after, reach, wide):
    """One straight piece of the wheel's rim between the spokes along `way` and `after`, mitered at both ends."""
    up, along = np.array((0, 0, 1.0)), unit(after - way)
    out = np.cross(along, up)
    middle, half, miter = out * (reach * way @ out), reach * way @ along, np.tan(np.pi / 8)
    ring = np.array(((-1, -.75), (-.75, -1), (.75, -1), (1, -.75), (1, .75), (.75, 1), (-.75, 1), (-1, .75))) * wide
    loops = [[middle + along * end * (abs(half) - .1 + a * miter) + out * a + up * b for a, b in ring] for end in np.linspace(-1, 1, 6)]
    model.lay("wood", loft, loops, crease=35.0)
    for face in (-1, 1):
        model.rivets("iron", [reach * way + up * wide * face + along * 5, reach * after + up * wide * face - along * 5], up * face, 1.0)


def wheel(shell):
    """The wheel: eight turned spokes from a round hub through a rim of eight joined pieces, ending in handles."""
    model, up = Joiner(seed=21, vary=.07), (0, 0, 1)
    spoke = ((6, 3.4), (14, 3.4), (15, 4.1), (17, 4.1), (18, 3.1), (30, 3.4), (44, 3.9), (57, 3.2), (58, 4.0), (60.5, 4.0), (61.5, 3.4), (76, 3.4), (76.6, 2.4), (79, 2.0), (83, 2.8), (88, 3.4), (92.5, 3.1), (95.3, 1.9), (96, .05))
    ways = [np.array((np.cos(turn), np.sin(turn), 0)) for turn in np.arange(9) * np.pi / 4]
    for way, after in zip(ways, ways[1:]):
        model.add("wood", lathe((0, 0, 0), way, spoke, 12, (.5, 72.0)), 1 + model.rng.uniform(-.08, .08))
        felly(model, way, after, 72.2, 4.0)
    model.add("wood", lathe((0, 0, 0), up, ((-5.4, .05), (-5.4, 4), (-4.6, 5), (-4.6, 9.4), (-3.8, 10.6), (3.8, 10.6), (4.6, 9.4), (4.6, 5), (5.4, 4), (5.4, .05)), 24, (1.0, 72.0)))
    return model


SKINS = {"wood": partial(material, WOOD, (74, 36, 19), 1), "brass": partial(patchy, BRASS, (150, 116, 24), (((86, 58, 14), .3, .5),), 2, 1024, .2, (6, 6), 1.4), "steel": partial(material, STEEL, (96, 102, 118), 3, 512),
         "iron": partial(material, STEEL, (52, 48, 46), 4, 256), "glass": partial(material, BRASS, (58, 72, 92), 5, 256, 0), "dark": partial(material, BRASS, (12, 14, 18), 6, 256)}
METAL = Look(True, glossiness=60, specular=1.1, mirror=.6)
LOOKS = {"wood": Look(glossiness=22, specular=.3), "brass": METAL, "steel": Look(True, glossiness=45, specular=.9, mirror=.45), "iron": Look(True, glossiness=30, specular=.6),
         "glass": Look(True, glossiness=120, specular=2.2, mirror=1.0), "dark": Look()}
FAMILY = Family("harbor_lookout", {"ht_chair": chair, "ht_tele": telescope, "ht_wheel": wheel}, SKINS, LOOKS, reach=15.0, shade=.55, thin=(.2, .8, 1.5, 1.6))

if __name__ == "__main__":
    run(FAMILY, __doc__)
