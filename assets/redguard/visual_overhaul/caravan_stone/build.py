"""Build the caravan camp's things: the round puzzle stone, the grave with its marker, the wagon's door knob and its bench."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from joinery import Joiner, loft, material, patchy
from parts import lathe, sheet
from refine import unit
from relief import Layer, carved, crags, emboss, every, oval, polygon, rim, stroke
from remodel import Family, Look, Model, run
from scans import Stuff

SAND, EARTH = Stuff("Rock030", .6, relief=2.4, contrast=.9, gloss=.1, hue=.05), Stuff("Ground048", .6, relief=3.0, contrast=.8, gloss=.05)
FINE, MARBLE = Stuff("Wood067", .9, relief=2.0, contrast=1.0, gloss=.24), Stuff("Marble012", .6, relief=1.6, contrast=.9, gloss=.25, hue=.2)
#: The sizes of the stone's twelve-sided rings on its page.
RINGS = (32, 64, 95.5)
#: From where to where each spoke runs, clockwise from the top.
SPOKES = ((32, 95.5), (32, 127), (32, 127), (32, 127), (32, 127), (32, 127), (32, 95.5), (32, 127), (32, 127), (32, 127), (32, 127), (64, 95.5))
#: The peg holes, in the page's own pixels: round ones, and square ones with their turn in degrees.
ROUND = ((108.8, 51.2), (92.9, 92.2), (22.5, 100.4), (181, 71.2), (171.5, 112.6), (232.2, 153.6), (140.8, 171.5), (74.2, 180.5), (99.3, 229.9))
SQUARE = ((140.8, 81.4, 15), (21.8, 153.6, -15), (182.3, 180.5, 45))


def around(angle, radius):
    """A place on the page, `angle` degrees clockwise from the top."""
    turn = np.radians(angle)
    return 128 + radius * np.sin(turn), 128 - radius * np.cos(turn)


def square(x, y, turn, half=4.6):
    """A square hole turned about its middle."""
    corners = np.radians(turn + 45 + 90 * np.arange(4))
    return polygon(*zip(x + half * 2 ** .5 * np.cos(corners), y + half * 2 ** .5 * np.sin(corners)))


CUTS = every(*(stroke(1.5, *(around(30 * k, size) for k in range(13))) for size in RINGS), *(stroke(1.5, around(30 * k, low), around(30 * k, high)) for k, (low, high) in enumerate(SPOKES)))
HOLES = every(*(oval(x, y, 6.2) for x, y in ROUND), *(square(*spot) for spot in SQUARE))
RIMS = every(*(rim(oval(x, y, 7.6), 1.4) for x, y in ROUND), *(rim(square(x, y, turn, 6.0), 1.4) for x, y, turn in SQUARE))
LAYERS = (Layer(HOLES, -2.6, SAND, (62, 42, 24), 12.0), Layer(RIMS, .5, SAND, (178, 126, 78), 4.0), Layer(CUTS, -1.3, SAND, (74, 52, 30), 9.0))


def puzzle(shell):
    """The puzzle stone: a worn disc of sandstone cut into rings and spokes, peg holes sunk in some of its fields."""
    model = Model()
    emboss(model, shell.on("251_1"), "251_1", LAYERS, 11.0, limit=(10, 4, 3, 3))
    model.add("sandstone", shell.on("251_0").split(24).rows(50))
    return model


def mound(out):
    """How high the grave's earth stands at a share `out` of its reach."""
    return -54 + 33 * np.clip(1 - np.asarray(out, float) ** 2.2, 0, 1) ** .9


def grave(shell):
    """The grave: a mound of settled earth and stones over a buried traveler, and a worn upright marker at its head."""
    model, rng = Joiner(seed=2), np.random.default_rng(2)
    turn, out = np.linspace(0, 2 * np.pi, 41), np.linspace(0, 1, 16)
    way = np.column_stack([np.cos(turn), np.sin(turn)]) / np.abs(np.column_stack([np.cos(turn), np.sin(turn)])).max(1)[:, None] ** .35
    flat = np.outer(out, np.ones(41))[..., None] * way * (60, 106) + (0, -6)
    lumps = crags(np.dstack([flat, 0 * flat[..., 0]]).reshape(-1, 3).round(2), 34, 3).reshape(16, 41)
    points = np.dstack([flat, mound(out)[:, None] + 2.4 * lumps * np.minimum(1, 3 * (1 - out))[:, None]])
    points[:, -1] = points[:, 0]
    rows = sheet(points, points[..., :2] / 60)
    model.add("earth", rows if rows[:, 5].mean() > 0 else sheet(points, points[..., :2] / 60, True))
    for _ in range(13):
        angle, reach = rng.uniform(0, 2 * np.pi), rng.uniform(.25, .92)
        model.lay("earth", pebble, (reach * 54 * np.cos(angle), -6 + reach * 96 * np.sin(angle), float(mound(reach))), rng.uniform(2.2, 5.0))
    marker(model)
    return model


def pebble(spot, size, seed):
    """A stone half sunk at `spot`."""
    rng, turn = np.random.default_rng(seed), np.linspace(0, 2 * np.pi, 8)[:-1]
    loops = [np.column_stack([np.cos(turn) * r * size * rng.uniform(.85, 1.15, 7) * 1.25, np.sin(turn) * r * size * rng.uniform(.85, 1.15, 7), np.full(7, z * size)]) + spot
             for r, z in ((.9, -.5), (1, 0), (.8, .45), (.4, .68))]
    return loft(loops, seed, crease=40.0, tile=50.0)


def marker(model):
    """The gray headstone, narrow at its foot and rounded at its head, its face pitted and its edges knocked off."""
    up = np.array((-50, -30, -5, 18, 34, 46, 51.5, 54))
    half = np.array((4.6, 7.4, 11.8, 16, 14.6, 12, 7.4, 2.4))
    ring = np.array(((-1, -.6), (-.84, -1), (-.3, -1.04), (.3, -1.04), (.84, -1), (1, -.6), (1, .6), (.84, 1), (.3, 1.04), (-.3, 1.04), (-.84, 1), (-1, .6)))
    loops = [np.column_stack([ring[:, 0] * wide, 88 + ring[:, 1] * 4 * min(1, .55 + wide / 20), np.full(12, z)]) for z, wide in zip(up, half)]
    fine = [loops[0]]
    for low, high in zip(loops, loops[1:]):
        fine += [low + (high - low) * share for share in (.5, 1)]
    model.lay("marker", loft, fine, crease=50.0, tile=50.0)
    rows = model.rows["marker"][0]
    rows[:, :3] += rows[:, 3:6] * (.55 * crags(rows[:, :3].round(2), 11, 5))[:, None]


def knob(shell):
    """The wagon's door knob: gray metal, faceted and pulled to a blunt point, on a red block through which its stem runs."""
    model, way = Joiner(seed=3), (0, -1, 0)
    model.box("red", (-5, -4, -6), (5, 0, 6), 2, bevel=.45, stations=1)
    model.add("metal", lathe((0, 0, 0), way, ((3.8, 5.0), (4.3, 5.2), (4.8, 4.9), (5.2, 4.0), (10.6, 3.6), (11.0, 4.2)), 16, (1.0, 14.0)))
    turn = np.radians(np.arange(8) * 45 + 22.5)
    ring = np.column_stack([np.cos(turn), np.sin(turn)])
    loops = [np.column_stack([ring[:, 0] * r, np.full(8, -y), ring[:, 1] * r]) for y, r in ((10.8, 5.6), (11.2, 7.4), (12.2, 8.1), (13.6, 8.0), (15.2, 6.7), (17.2, 3.0), (18.0, .9))]
    model.lay("metal", loft, loops, crease=22.0, tile=16.0)
    return model


def bench(shell):
    """The wagon's bench: a mahogany locker planked all round, its lid of three boards, and a leaning back of five."""
    model = Joiner(seed=4, vary=.07)
    for low, high in ((-2, 8.4), (8.6, 19), (19.2, 27.4)):
        for y in (-16, 20):
            model.box("mahogany", (-31, y - 1, low), (31, y + 1, high), 0, bevel=.4, stations=2)
        for x in (-31, 31):
            model.box("mahogany", (x - 1, -15, low), (x + 1, 19, high), 1, bevel=.4, stations=1)
    for low, high in ((-17.4, -4.6), (-4.4, 8.2), (8.4, 21.4)):
        model.box("mahogany", (-32.4, low, 27.4), (32.4, high, 30.2), 0, bevel=.55, stations=2)
    start, end = np.array((0, -10, 29)), np.array((0, -17, 78))
    lean = unit(np.cross(end - start, (1, 0, 0)))
    for x in np.linspace(-22.4, 22.4, 5):
        model.board("mahogany", start + (x, 0, 0), end + (x, 0, 0), 11.0, 7.4, up=lean, bevel=.6, stations=1)
    return model


def puzzle_page():
    """The puzzle stone's upper face."""
    return carved("251_1", SAND, LAYERS, (160, 112, 68))


SKINS = {"251_1": puzzle_page, "sandstone": partial(material, SAND, (160, 112, 68), 1), "earth": partial(patchy, EARTH, (146, 102, 62), (((108, 76, 46), .3, .6),), 2, 1024, .4),
         "marker": partial(patchy, MARBLE, (146, 146, 146), (((104, 108, 100), .3, .6), ((176, 176, 174), .2, .5)), 3, 1024, .4), "red": partial(material, MARBLE, (100, 46, 34), 4, 512),
         "metal": partial(material, Stuff("Metal009", .5, relief=1.0, contrast=.8, gloss=.5, hue=.2), (118, 120, 120), 5, 512, .3), "mahogany": partial(material, FINE, (92, 34, 24), 6)}
STONE = Look(glossiness=15, specular=.2)
LOOKS = {**dict.fromkeys(SKINS, STONE), "metal": Look(glossiness=55, specular=.9, mirror=.45), "mahogany": Look(glossiness=35, specular=.5), "red": Look(glossiness=35, specular=.5)}
FAMILY = Family("caravan_stone", {"gyppuzle": puzzle, "gypgrave": grave, "gypknob": knob, "island_gypbench": bench}, SKINS, LOOKS, reach=14.0, shade=.55, thin=.1)

if __name__ == "__main__":
    run(FAMILY, __doc__)
