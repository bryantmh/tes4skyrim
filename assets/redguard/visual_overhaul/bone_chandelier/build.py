"""Build N'Gasta's chandelier: five backbones that arch out of a sheaf of leg bones, each with a skull at its end and a candle on the skull."""
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from cage_sculpt import smoothstep, spline
from candles.build import LOOKS, SKINS, candle
from dark_pillars.build import skull
from remodel import Family, Model
from statue import Brush, Statue, run

#: The shaft's middle, and how far round it each arm goes.
MIDDLE, ARMS = np.array((-18.5, -5.0, 0.0)), np.radians((0, 72, 144, 216, 288))
#: An arm as (out from the shaft, height).
ARM = ((6, -140), (20, -146), (32, -112), (45, -83), (66, -82), (88, -108), (112, -150), (131, -168), (156, -169), (184, -140), (208, -106), (219, -88), (222, -66), (223, -46))
#: How much smaller than the pillars' skulls these are, and where one sits on its arm.
GROWN, HEAD = .74, (246.0, -38.0)
#: The leg bones of the shaft: (foot, top, how many stand round it, how far from its middle, how thick).
SHEAVES = ((-182, -108, 5, 9.5, 5.0), (-90, 8, 6, 10.0, 5.2), (6, 92, 4, 8.0, 5.4), (100, 150, 4, 6.0, 4.4))


def bones(brush):
    """The shaft: sheaves of leg bones, knobbed at both ends, bound with cord, under a crown of flat bones and an iron ring."""
    here = brush.local(MIDDLE, np.eye(3))
    here.tube(((0, 0, -196), (0, 0, 160)), (7, 7), k=1)
    for number, (foot, top, count, out, thick) in enumerate(SHEAVES):
        for turn in 2 * np.pi * (np.arange(count) + .5 * (number % 2)) / count:
            way, side = np.array((np.cos(turn), np.sin(turn), 0)), np.array((-np.sin(turn), np.cos(turn), 0))
            lean = 1.6 * np.sin(3 * turn + number)
            here.tube([way * out + (0, 0, foot + 4), way * (out - 1.2) + side * lean + (0, 0, (foot + top) / 2), way * out + (0, 0, top - 4)], (thick, .68 * thick, thick), k=.8)
            for z in (foot + 2, top - 2):
                for hand in (-1, 1):
                    here.ball(way * (out + .6) + side * hand * .55 * thick + (0, 0, z), (.86 * thick, .86 * thick, .8 * thick), k=1.4)
        for step in range(4):
            ring = np.linspace(0, 2 * np.pi, 25)
            z = foot + (top - foot) * (.28 if number % 2 else .7) + 2.1 * step
            here.tube(np.column_stack([(out + .55 * thick) * np.cos(ring), (out + .55 * thick) * np.sin(ring), z + .6 * np.sin(ring + step)]), np.full(25, 1.25), k=.3, material=1.0)
    for turn in 2 * np.pi * np.arange(8) / 8:
        way = np.array((np.cos(turn), np.sin(turn), 0))
        here.tube([way * 4 + (0, 0, 150), way * 20 + (0, 0, 159), way * 36 + (0, 0, 163)], (5, 5.4, 2.4), k=2)
        here.tube([way * 5 + (0, 0, 97), way * 15 + (0, 0, 101), way * 25 + (0, 0, 92)], (4, 4.6, 1.6), k=1.5)
        here.tube([way * 4 + (0, 0, -188), way * 14 + (0, 0, -198), way * 25 + (0, 0, -206)], (5, 4.6, 1.4), k=2)
    ring = np.linspace(0, 2 * np.pi, 33)
    here.tube(np.column_stack([17 * np.cos(ring), 0 * ring, 187 + 17 * np.sin(ring)]), np.full(33, 2.0), k=.5, material=1.0)


def arm(brush):
    """One arm along +x of `brush`: a backbone, each joint with its spine and two wings, shrinking toward the skull."""
    line = spline(np.array([(out, 0, z) for out, z in ARM], float), steps=16)
    along = np.r_[0, np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))]
    brush.tube(line[::6], np.full(len(line[::6]), 2.5), k=.8)
    places = np.arange(4, along[-1] - 2, 9.4)
    for number, at in enumerate(places):
        spot, ahead = (np.array([np.interp(at + step, along, line[:, axis]) for axis in range(3)]) for step in (0, 1))
        size, way = 1.12 - .34 * number / len(places), ahead - spot
        back = np.array((-way[2], 0, way[0])) * np.sign(way[0] + .3)
        brush.tube((spot - 3.0 * way, spot, spot + 3.0 * way), np.array((5.4, 4.3, 5.4)) * size, k=.6)
        brush.tube((spot + 2 * back, spot + 9.5 * size * back - 2.4 * way), np.array((2.6, 1.1)) * size, k=1)
        for hand in (-1, 1):
            brush.tube((spot, spot + (0, hand * 9.4 * size, 0) + 1.2 * back - 1.6 * way), np.array((2.8, 1.2)) * size, k=1)


def heads(brush):
    """The five arms and their skulls, each turned to look outward."""
    for turn in ARMS:
        out, side = np.array((np.cos(turn), np.sin(turn), 0)), np.array((-np.sin(turn), np.cos(turn), 0))
        arm(brush.local(MIDDLE, np.array((out, side, (0, 0, 1)))))
        face = brush.local(MIDDLE + HEAD[0] * out + (0, 0, HEAD[1]), np.array((side, (0, 0, 1), out)))
        face = Brush(face.clay, face.size * GROWN)
        face.ball((0, 14, -16), (25.5, 24, 28), k=5)
        skull(face)
    brush.clay.material[:] = 0


def bare(brush):
    """Take the source's own coarse shape away; everything is sculpted anew where it was."""
    brush.clay.dist[:] = 1e3


def grain(brush):
    """The fine pitting of old bone."""
    brush.rough(.25, 7, 4)
    brush.rough(.12, 2.4, 6)


def tones(points):
    """(marrow, gold, shade): soot-dark sockets and noses, and brown where the bones are bound."""
    dark = np.zeros(len(points))
    for turn in ARMS:
        out, side = np.array((np.cos(turn), np.sin(turn), 0)), np.array((-np.sin(turn), np.cos(turn), 0))
        gap = (points - MIDDLE - HEAD[0] * out - (0, 0, HEAD[1])) / GROWN
        x, y, z = np.abs(gap @ side), gap[:, 2], gap @ out
        eye = smoothstep(1.1, .7, np.hypot((x - 12.2) / 8.4, (y + 4.5) / 7.4)) * smoothstep(13, 8, z)
        nose = smoothstep(1.1, .6, np.hypot(x / 5, (y + 13) / 6)) * smoothstep(14.5, 11, z)
        dark = np.maximum(dark, np.where(z > 0, np.maximum(eye, nose), 0))
    return np.stack([.6 * dark, 0 * dark, .9 * dark], 1)


def lights(shell):
    """The five candles, each melted onto its skull."""
    model = Model()
    for number, turn in enumerate(ARMS):
        one = Model()
        candle(one, -1.6, 5.2, 1.0, 11 + number)
        for skin, rows in one.rows.items():
            for part in rows:
                part = part * (*[9.0] * 3, *[1.0] * (part.shape[1] - 3))
                part[:, :3] += MIDDLE + 227 * np.array((np.cos(turn), np.sin(turn), 0))
                model.rows.setdefault(skin, []).append(part)
    return model


CANDLES = Family("bone_chandelier", {"ncchand": lights}, {skin: SKINS[skin] for skin in ("wax", "wick")}, {"wax": LOOKS["wax"]}, reach=20.0, shade=.5)
STATUES = {"ncchand": Statue((bare, heads, bones, grain), tones, rounding=1.0, size=2.6, triangles=26000, texture=2048, detail=1.3, reach=120.0, fittings=CANDLES, paint="oldbone", cube=None, glossiness=30.0, specular=.4)}

if __name__ == "__main__":
    run("bone_chandelier", STATUES, __doc__)
