"""Build the shop counters, the mapmaker's slanted table, the camp table and the trestle, board by board."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from joinery import Joiner, material, shaped
from remodel import Family, Look, run
from scans import Stuff

FINE, ROUGH = Stuff("Wood067", .9, relief=2.0, contrast=1.0, gloss=.24), Stuff("Wood062", .9, relief=2.6, contrast=.95, gloss=.13)
IRON = Stuff("Metal023", .8, relief=1.6, contrast=.6, gloss=.5, hue=.4)
SKINS = {"counter oak": partial(material, FINE, (86, 47, 28), 1), "dark top": partial(material, FINE, (74, 40, 27), 2),
         "camp boards": partial(material, ROUGH, (82, 43, 32), 3), "trestle": partial(material, ROUGH, (104, 64, 40), 4), "iron": partial(material, IRON, (66, 64, 63), 5, 512)}
LOOKS = {"counter oak": Look(glossiness=28, specular=.45), "dark top": Look(glossiness=34, specular=.6), "camp boards": Look(glossiness=16, specular=.25),
         "trestle": Look(glossiness=14, specular=.2), "iron": Look(glossiness=45, specular=.9)}


def split(model, low, high, count, vary=.16):
    """`count` neighboring (start, end) spans from `low` to `high`, no two quite as wide, a hair apart."""
    widths = 1 + model.rng.uniform(-vary, vary, count)
    edges = low + np.r_[0, np.cumsum(widths)] / widths.sum() * (high - low)
    return [(a + .12, b - .12) for a, b in zip(edges, edges[1:])]


def wall(model, skin, low, high, across, up, count, grain):
    """Boards lying side by side along axis `up`, filling the box `low` to `high`, whose thin axis is `across`; each sits a little in or out."""
    for start, end in split(model, low[up], high[up], count):
        near, far = np.array(low, float), np.array(high, float)
        near[up], far[up] = start, end
        shift = model.rng.uniform(-.2, .2)
        near[across], far[across] = near[across] + shift, far[across] + shift
        model.box(skin, near, far, grain, stations=2)


def framed_side(model, skin, corners, across, way, posts, height):
    """One side of a counter: posts and rails standing proud of sunk boards. `corners` are its (low, high) places along the free axis,
    `across` its thin axis with the face at `way` (a signed distance), `posts` how many uprights."""
    along, (low, high), out = 1 - across, corners, np.sign(way)

    def piece(a, b, z0, z1, deep, grain):
        """A board from a to b along the side, its face `deep` behind the side's own."""
        near, far = np.zeros(3), np.zeros(3)
        near[along], far[along], near[2], far[2] = a, b, z0, z1
        near[across], far[across] = sorted((way - out * deep, way - out * (deep + 4)))
        model.box(skin, near, far, grain, stations=2)
    places = np.linspace(low, high - 7, posts)
    for place in places:
        piece(place, place + 7, 0, height, 0, 2)
    for a, b in zip(places + 7, places[1:]):
        piece(a, b, 0, 9, .4, along)
        piece(a, b, height - 7, height, .4, along)
        for z0, z1 in split(model, 9, height - 7, 4):
            piece(a - .5, b + .5, z0, z1, 2.2 + model.rng.uniform(0, .3), along)
        for z in (4.5, height - 3.5):
            spots = np.zeros((2, 3))
            spots[:, along], spots[:, across], spots[:, 2] = (a - 3.5, b + 3.5), way, z
            model.rivets("iron", spots, np.eye(3)[across] * out, .55)


def silver_counter(shell):
    """The silversmith's counter: a framed body under a top of four planks with cleats at its ends."""
    model = Joiner(seed=1)
    for way in (-32, 32):
        framed_side(model, "counter oak", (-124, 64), 1, way, 4, 64)
    for way in (-124, 64):
        framed_side(model, "counter oak", (-28, 28), 0, way, 2, 64)
    model.box("counter oak", (-126, -34, 61.6), (66, 34, 64.2), 0)
    wall(model, "dark top", (-124, -40, 64), (64, 40, 72), 2, 1, 5, 0)
    for near, far in ((-132, -124.2), (64.2, 72)):
        model.box("dark top", (near, -40, 64), (far, 40, 72), 1, stations=2)
        model.rivets("iron", [((near + far) / 2, y, 72) for y in (-31, -10, 11, 32)], (0, 0, 1), .7)
    return model


def slanted(model, x, low, high, foot, thick=8.0, count=6):
    """A wall of the bins across y: boards from z `foot` up to the slope that falls from the back edge to the front, under a cap."""
    def reach(z):
        """How far toward the front a board goes at height z."""
        return float(np.clip(32 - (z - 64) * 2, low + 1.5, high))
    for z0, z1 in split(model, foot, 95.6, count, .1):
        turn = [(high, 64 + (32 - high) / 2)] if z0 < 64 + (32 - high) / 2 < z1 else []
        model.lay("counter oak", _cut, (low, z0), (reach(z0), z0), *turn, (reach(z1), z1), (low, z1), x=x, thick=thick)
    ends = [(x, y, 64 + (32 - y) / 2 + .2) for y in (low, high)]
    model.board("counter oak", *ends, thick + 1.2, 2.2, up=(0, .447, .894), stations=2)


def _cut(*corners, x=0.0, thick=8.0, seed=0):
    """A board with a slanted end, between x - thick / 2 and x + thick / 2."""
    return shaped(np.array(corners), x - thick / 2, x + thick / 2, 0, seed, bevel=.5)


def bins(shell):
    """The grocer's display: two open bins under a slope, plank walls held by battens and nails."""
    model = Joiner(seed=2)
    wall(model, "counter oak", (-76, 25, 0), (76, 31, 63.4), 1, 2, 5, 0)
    wall(model, "counter oak", (-76, -31, 0), (76, -25, 95), 1, 2, 7, 0)
    for x in (-76, 76):
        slanted(model, x, -32, 32, 0)
    slanted(model, 4, -25, 25, 56, 7.0, 3)
    wall(model, "counter oak", (-73, -26, 52), (73, 26, 56), 2, 1, 5, 0)
    model.box("counter oak", (-80, 24, 62.6), (80, 33, 65), 0, stations=3)
    model.box("counter oak", (-80, -32.6, 94), (80, -24, 96.4), 0, stations=3)
    for x in (-73, 4, 73):
        model.box("counter oak", (x - 3.4, 31, 1), (x + 3.4, 33, 62.4), 2, stations=2)
        model.box("counter oak", (x - 3.4, -33, 1), (x + 3.4, -31, 93.8), 2, stations=2)
        model.rivets("iron", [(x, 33, z) for z in (6, 19, 32, 45, 57)], (0, 1, 0), .7)
        model.rivets("iron", [(x, -33, z) for z in (6, 33, 60, 87)], (0, -1, 0), .7)
    model.box("counter oak", (-81, -33.4, 0), (81, -31, 5), 0, stations=2)
    for way in (-1, 1):
        model.rivets("iron", [(way * 80, y, z) for z in (8, 30, 52) for y in (-28, 28)], (way, 0, 0), .7)
    return model


SLOPE = np.array((0, 98, -34)) / np.hypot(98, 34)
RISE = np.array((0, 34, 98)) / np.hypot(98, 34)


def on_slope(x, down, lift):
    """A place on the mapmaker's table: `down` its slope from the upper edge, `lift` off its face."""
    return np.array((x, -49, 29)) + SLOPE * down + RISE * lift


def drafting_table(shell):
    """The mapmaker's table: a slanted top of six planks between cleats, a ledge to stop the pens, an apron and pegged legs."""
    model, long = Joiner(seed=3), np.hypot(98, 34)
    for start, end in split(model, 0, long, 6):
        middle = (start + end) / 2
        model.board("dark top", on_slope(-65, middle, -3.6), on_slope(65, middle, -3.6), end - start, 7.0, up=RISE, stations=3)
    for x in (-68.6, 68.6):
        model.board("dark top", on_slope(x, 0, -3.7), on_slope(x, long, -3.7), 6.8, 7.4, up=RISE, stations=2)
        model.rivets("iron", [on_slope(x, down, 0) for down in (12, 38, 64, 91)], RISE, .7)
    model.board("dark top", on_slope(-52, long - 2.2, .9), on_slope(52, long - 2.2, .9), 2.2, 2.0, up=RISE, bevel=.5, stations=2)
    tops = {-40: 18.5, 40: -8.8}
    for x in (-60, 60):
        for y, top in tops.items():
            model.box("dark top", (x - 4, y - 4, -64), (x + 4, y + 4, top), 2, stations=3)
            for z in (-11.5, -6.5 if y > 0 else 8):
                model.rivets("iron", [(x + np.sign(x) * 4, y, z)], (np.sign(x), 0, 0), .8)
        model.lay("dark top", _cut, (-36.2, -16), (36.2, -16), (36.2, -7.6), (-36.2, 17.4), x=x, thick=3.0)
    wall(model, "dark top", (-56.2, -41.5, -16), (56.2, -38.5, 18.2), 1, 2, 3, 0)
    model.box("dark top", (-56.2, 38.5, -16), (56.2, 41.5, -8.6), 0, stations=3)
    for x in (-30, 30):
        model.board("dark top", on_slope(x, 14, -8.4), on_slope(x, long - 14, -8.4), 6, 3, up=RISE)
    return model


def camp_table(shell):
    """The camp's table: five rough planks on battens, thin legs let into them and braced."""
    model = Joiner(seed=4, vary=.14)
    for start, end in split(model, -32, 32, 5):
        ends = model.rng.uniform(-1.4, .3, 2)
        model.box("camp boards", (start, -80 - ends[0], 28), (end, 80 + ends[1], 32), 1, stations=4, worn=.4)
    for y in (-68, 0, 68):
        model.box("camp boards", (-29, y - 3.2, 25), (29, y + 3.2, 28.1), 0, stations=2)
        model.rivets("iron", [(x, y + model.rng.uniform(-1, 1), 32) for x in (-26, -13, 1, 13, 26)], (0, 0, 1), .6)
    for x in (-22, 22):
        for y in (-68, 68):
            model.board("camp boards", (x, y, 27.5), (x, y, -20), 4.6, 4.6, up=(0, 1, 0), stations=3, taper=.85, worn=.4)
            model.board("camp boards", (x, y - np.sign(y) * 1.5, 8), (x, y - np.sign(y) * 17, 26.5), 2.6, 2.2, up=(1, 0, 0))
    for y in (-68, 68):
        model.box("camp boards", (-20, y - 1.2, -4), (20, y + 1.2, 0), 0, stations=2)
    return model


def trestle(shell):
    """A carpenter's trestle: a beam on two pairs of splayed legs, each pair tied by a board and bolted."""
    model = Joiner(seed=5, vary=.12)
    model.box("trestle", (-30, -3.1, -5.2), (30, 2.9, 2.7), 0, stations=4, worn=.45)
    for x in (-25, 25):
        for way in (-1, 1):
            foot, head = np.array((x, way * 13.8, -50.1)), np.array((x, way * 1.6, -4.2))
            model.board("trestle", foot, head, 5.4, 9.8, up=(1, 0, 0), stations=3, worn=.4)
            tilt = np.array((0, way * .966, .257))
            model.rivets("iron", [head + (dx, way * 1.6, -5) + tilt * 1.2 for dx in (-2.4, 2.4)], tilt, .8)
        out = x + np.sign(x) * 4.9
        half = np.interp(-31, (-50.1, -4.2), (13.8, 1.6))
        model.lay("trestle", _cut, (-half - 3.6, -35), (half + 3.6, -35), (half + 1.2, -28), (-half - 1.2, -28), x=out + np.sign(x) * 1.2, thick=2.2)
        model.rivets("iron", [(out + np.sign(x) * 2.3, y, -31.5) for y in (-half, half)], (np.sign(x), 0, 0), .8)
    return model


FAMILY = Family("counters", {"ss_count": silver_counter, "gr_displ": bins, "cg_draft": drafting_table, "camp2": camp_table, "stand": trestle}, SKINS, LOOKS,
                reach=12.0, shade=.6, thin=(.6, 1.6, 2.0, 1.6))

if __name__ == "__main__":
    run(FAMILY, __doc__)
