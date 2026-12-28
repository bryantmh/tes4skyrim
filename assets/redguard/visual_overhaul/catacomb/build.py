"""Build the catacombs' pillars: carved and tiled bases, round columns, sandstone jambs and the two grave gates."""
from dataclasses import replace
from functools import partial
from itertools import product
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

import pages
import urns
from joinery import box
from parts import lathe, sheet
from refine import crosses
from remodel import Family, Look, run
from setpiece import piece

#: The oval stone of the slate page, in source pixels: its middle and half sizes
OVAL = np.array((63.0, 173.0)), np.array((22.5, 41.0))
#: Moldings where one page of a square pillar meets the next: (skin, first pages, second pages, shape)
LEDGES = [("208_2", ("208_1",), ("208_0", "208_2"), (2.4, 2.2)), ("208_2", ("208_1",), ("208_8", "206_7"), (2.6, 2.4)),
          ("208_10", ("208_7",), ("208_10",), (2.2, 2.0)), ("205_0", ("208_9",), ("208_7", "208_8"), (2.0, 1.8))]
BEZEL = ((1.24, -.5), (1.22, 3.5), (1.15, 5.0), (1.06, 5.0), (1.0, 3.4), (.98, .5))
#: The torch plate's hole, its middle and how far from it no bead lies; its collar's four stones; and one bead.
HOLE = 12.5, 7.5
COLLAR = [((6.2, -6.2, -5), (18.8, -4, 5)), ((6.2, 4, -5), (18.8, 6.2, 5)), ((6.2, -4, -5), (8, 4, 5)), ((17, -4, -5), (18.8, 4, 5))]
BEAD = ((-.6, 3.0), (.5, 2.95), (1.5, 2.35), (2.1, 1.3), (2.3, .01))
DOME = ((1.0, 1.5), (.97, 4.0), (.86, 6.8), (.64, 9.4), (.34, 11.0), (.001, 11.6))


def lay_ovals(model, shell):
    """The slate page's oval carnelians: a raised bezel round a domed stone."""
    turn = np.linspace(0, 2 * np.pi, 25)
    ring = np.column_stack([np.cos(turn), np.sin(turn)])
    size = np.array((128, 256))
    first = shell.locate("208_0", (OVAL[0] + OVAL[1] * ring) / size)
    share = np.ptp(first[0], axis=0).max() / 82
    for skin, outline in (("208_2", BEZEL), ("carnelian", DOME)):
        loops = [shell.locate("208_0", (OVAL[0] + OVAL[1] * ring * wide) / size, lift * share) for wide, lift in outline]
        places = np.array([ring * wide * (.27, .5) + .5 for wide, _ in outline])
        for points in map(np.array, zip(*loops)):
            up = points[1].mean(0) - points[0].mean(0)
            rows = sheet(points, places)
            model.add(skin, rows if (rows[:, 3:6] @ up).mean() > 0 else sheet(points, places, flip=True))


def pillar(shell, joins=(), **how):
    """A set piece with its oval stones."""
    model = piece(shell, pages.SKINS, joins=joins, **how)
    if "208_0" in shell.page:
        lay_ovals(model, shell)
    return model


def column(shell):
    """An eight-sided column turned round, with a ring where one of its pages meets the next."""
    out = np.hypot(shell.points[:, 0], shell.points[:, 1])
    levels, which = np.unique(shell.points[:, 2], return_inverse=True)
    radius = np.array([out[which == i].max() for i in range(len(levels))])
    fine = shell.split(18)
    x, y, z = fine.points.T
    size = np.interp(z, levels, radius) / np.hypot(x, y)
    model = pillar(replace(fine, points=np.column_stack([x * size, y * size, z])), deep=.8, wear=0.0)
    heights = shell.points[shell.faces][:, :, 2]
    for level, wide in list(zip(levels, radius))[1:-1]:
        if len(np.unique(shell.page[(heights == level).any(1)])) > 1:
            ring = ((-4, wide - 1), (-3.4, wide + 3.2), (-1, wide + 4.6), (1, wide + 4.6), (3.4, wide + 3.2), (4, wide - 1))
            model.add("208_2", lathe((0, 0, level), (0, 0, 1), ring, 28, (2.0, 128.0)))
    return model


def torch_holder(shell):
    """The torches' wall plate: slate inlaid with checks and strings of glass beads, a sandstone collar round its hole."""
    bare = replace(shell, page=np.where((shell.page == "208_8") & ~facing_up(shell), "208_2", shell.page))
    model = pillar(bare, deep=.15, wear=.04)
    beads = shell.pick((shell.page == "208_8") & facing_up(shell))
    for across, along in product((8.4, 23.4), np.arange(4, 64, 8)):
        spot = np.array((across / 32, along / 64))
        for start, end in zip(beads.locate("208_8", (spot, spot)), beads.locate("208_8", (spot, spot), 1.0)):
            if abs(start[0][0] - HOLE[0]) > HOLE[1]:
                model.add("glass", lathe(start[0], end[0] - start[0], BEAD, 10))
    for low, high in COLLAR:
        model.add("208_9", box(low, high, grain=int(np.argmax(np.subtract(high, low)[:2])), bevel=.5))
    for side in (-1, 1):
        for y in (-11.2, 11.2):
            model.add("208_2", box((-23, y - 1.1, side * 4 - .8), (23.4, y + 1.1, side * 4 + .8), bevel=.45))
        model.add("208_2", box((21.4, -10.4, side * 4 - .8), (23.6, 10.4, side * 4 + .8), 1, bevel=.45))
    return model


def facing_up(shell):
    """Which faces look up or down."""
    way = crosses(shell.points, shell.faces)
    return np.abs(way[:, 2]) > .8 * np.linalg.norm(way, axis=1)


SQUARE = partial(pillar, joins=LEDGES, deep=.8, wear=.08)
GATE = partial(pillar, crease=32, deep=2.5, wear=.35, hold=("210_9",))
MODELS = dict.fromkeys([f"ctpill{key}" for key in ("01", "02", "03", "04", "05", "06", "07", "51", "b1", "b3")], SQUARE)
MODELS["torchh01"] = torch_holder
MODELS |= dict.fromkeys(("ctpillf1", "ctpillf2", "ctpillf3"), column) | dict.fromkeys(("ctpillg1", "ctpillg2"), GATE)
MODELS |= {name: partial(urns.urn, pages.SKINS, sides, moldings) for name, sides, moldings in (
    ("cc#pill1", 6, (48, -145)), ("cc#pillb", 8, (300, -200)), ("cc#pills", 8, (188, -133)), ("ctpil65a", 8, (372, -338)), ("ctpil72a", 8, (420, -420)))}
MODELS |= {"ctpil65b": partial(urns.fallen, pages.SKINS), "ctpil65c": partial(urns.stumps, pages.SKINS)}
LOOKS = {page: Look(True, glossiness=30, specular=.5) for page in pages.SKINS}
LOOKS |= {page: Look(True, glossiness=90, specular=1.2) for page in ("glass", "carnelian", "210_9", "208_7", "208_8")}
FAMILY = Family("catacomb", MODELS, pages.SKINS, LOOKS, reach=50.0, shade=.7, thin=(.6, .8, 1.0, 1.0))

if __name__ == "__main__":
    run(FAMILY, __doc__)
