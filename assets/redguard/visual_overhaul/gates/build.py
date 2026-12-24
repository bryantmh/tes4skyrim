"""Build N'Gasta's gates: forged iron frames and bent bars tied by riveted copper bands."""
from dataclasses import dataclass
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from joinery import Joiner, material, rivet
from parts import beam, resampled, sweep
from remodel import Family, Look, run
from scans import Stuff

COPPER = Stuff("Metal022", .8, relief=1.8, contrast=.9, gloss=.5, hue=.5)
IRON = Stuff("Metal023", .7, relief=2.2, contrast=.9, gloss=.4, hue=.35)


@dataclass(frozen=True)
class Leaf:
    """One gate leaf, drawn for x above zero: its frame's line, its bars' lines and depth, its bands, where it stands."""

    frame: tuple
    bars: tuple
    bands: tuple
    reach: tuple
    side: int = 1
    middle: float = 0.0


SMALL = (((5, -153), (5, 32), (94, 154), (156, 154)),
         (((124, -148), (124, 152)), ((68, -148), (68, -20), (68, 14), (60, 48), (50, 95))), ((-114, -82), (-18, 14)))
GREAT = (((5, -155), (5, 29), (50, 74), (95, 121), (190, 152), (236, 152)),
         (((204, -150), (204, 150)), ((162, -150), (162, 8), (159, 70), (155, 139)), ((122, -150), (122, -10), (121, 14), (110, 64), (95, 116)),
          ((60, -150), (60, -8), (59, 14), (55, 40), (49, 72))), ((-116, -84), (-24, 8)))


def bar(model, line, half, bend, seed):
    """A forged bar with worn corners through the (x, z) places `line`, its hammered faces uneven; `bend` rounds its turns."""
    flat = np.array(line, float)
    path = np.column_stack([flat[:, 0], np.zeros(len(flat)), flat[:, 1]])
    size = np.linalg.norm(np.diff(path, axis=0), axis=1).sum()
    path = resampled(path, max(3, int(size / 14))) if bend else np.concatenate([np.linspace(a, b, max(2, int(np.linalg.norm(b - a) / 14)))[:-1]
                                                                                for a, b in zip(path, path[1:])] + [path[-1:]])
    wave = 1 + .045 * np.sin(np.arange(len(path)) * 2.3 + seed) + .03 * np.sin(np.arange(len(path)) * 5.1 + 2 * seed)
    model.add("iron", sweep(path, wave, beam(*half, .3), (.45, 60.0), up=(0, 1, 0)), 1 + .05 * np.sin(3 * seed))


def tie(model, spot, half, long=4.4):
    """A collar forged round a bar at the (x, z) place `spot`."""
    x, z = spot
    model.board("iron", (x, 0, z - long), (x, 0, z + long), 2 * half[0] + 3.2, 2 * half[1] + 3.2, up=(0, 1, 0), bevel=1.0, tile=48.0, tint=1.1)


def gate(shell, leaf):
    """The leaf: its frame, its bars tied to it, and copper bands with rolled edges and domed rivets on both faces."""
    model, frame = Joiner(seed=4, vary=.04), np.array(leaf.frame, float)
    for start, end in zip(frame, frame[1:]):
        bar(model, (start, end), (3.6, 7.2), False, start[0])
    end = frame[-1][0]
    bar(model, ((3, frame[0][1] + 3), (end, frame[0][1] + 3)), (3.6, 7.2), False, 2)
    for x, z in frame[1:-1]:
        model.board("iron", (x, -8.2, z), (x, 8.2, z), 9.8, 9.8, bevel=1.6, tile=48.0, tint=1.1)
        for side in (-1, 1):
            model.add("steel", rivet((x, 8.2 * side, z), (0, side, 0), 2.6, 10), .8)
    for number, line in enumerate(leaf.bars):
        half = (3.6, 3.6) if number % 2 == 0 else (3.2, 3.0)
        bar(model, line, half, len(line) > 2, 5 + number)
        tie(model, (line[0][0], line[0][1] + 9), half)
        tie(model, np.array(line[-1]) + (0, -11 if number == 0 else -10) + ((3.5, 0) if len(line) > 3 else (0, 0)), half)
        for low, high in leaf.bands:
            for z in (low - 5, high + 5):
                tie(model, (line[0][0], z), half, 2.2)
    for low, high in leaf.bands:
        band(model, leaf.reach, low, high)
    return placed(model, leaf)


def band(model, reach, low, high):
    """A copper band over the bars from `reach` start to end, bordered by rolled edges, a row of rivets on each face."""
    start, end = reach
    model.box("copper", (start, -4.6, low), (end, 4.6, high), 0, bevel=.8, stations=9, tile=64.0)
    for z in (low + 1.3, high - 1.3):
        path = np.column_stack([np.linspace(start, end, 12), np.zeros(12), np.full(12, z)])
        model.add("copper", sweep(path, 1.0, beam(5.9, 1.5, .5), (.3, 64.0), up=(0, 0, 1)), .85)
    count = int((end - start) / 19)
    for x in start + (np.arange(count) + .5) * (end - start) / count:
        for side in (-1, 1):
            model.add("steel", rivet((x, 4.5 * side, (low + high) / 2), (0, side, 0), 3.1, 10), 1 + .1 * np.sin(x))


def placed(model, leaf):
    """`model` mirrored for a leaf on the other side, and moved to its depth."""
    for rows in model.rows.values():
        for part in rows:
            part[:, 1] += leaf.middle
            if leaf.side < 0:
                part[:, [0, 3]] *= -1
                part[:] = part.reshape(-1, 3, part.shape[1])[:, ::-1].reshape(part.shape)
    return model


SKINS = {"iron": partial(material, IRON, (72, 74, 74), 1), "copper": partial(material, COPPER, (138, 92, 54), 2), "steel": partial(material, IRON, (150, 146, 136), 3, 256)}
CUBE = "textures" + chr(92) + "cubemaps" + chr(92) + "shinydull_e.dds"
LOOKS = {"iron": Look(True, glossiness=32, specular=.7, mirror=.15, cube=CUBE), "copper": Look(True, glossiness=45, specular=.9, mirror=.35),
         "steel": Look(True, glossiness=60, specular=1.0, mirror=.4, cube=CUBE)}
MODELS = {"ncgate01": partial(gate, leaf=Leaf(*SMALL, (8, 120), -1)), "ncgate02": partial(gate, leaf=Leaf(*SMALL, (8, 184), 1, 8)),
          "ncgate03": partial(gate, leaf=Leaf(*GREAT, (8, 202), -1, 10)), "ncgate04": partial(gate, leaf=Leaf(*GREAT, (8, 262), 1, -10))}
FAMILY = Family("gates", MODELS, SKINS, LOOKS, reach=14.0, shade=.5, thin=(.5, 1.0, 1.6, 1.6))

if __name__ == "__main__":
    run(FAMILY, __doc__)
