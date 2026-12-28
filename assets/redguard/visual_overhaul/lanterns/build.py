"""Build the lanterns: six-sided amber ones, hung, on a hook and against a wall, the bowl lamps, and the wall bracket."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

import lamps
from joinery import Joiner, material, rivet
from parts import lathe, sweep
from remodel import Family, Look, run
from scans import Stuff

UP = (0, 0, 1)


def lantern(shell, middle=(0, 0, 0), hook=False, wall=None):
    """One lantern about `middle`, with a ring and hook to hang by, or only the part in front of a `wall` at that x."""
    model = Joiner(seed=2, vary=.05)
    lamps.cage(model, np.array(middle, float))
    if hook:
        turn = np.linspace(0, 2 * np.pi, 17)
        model.add("iron", sweep(np.column_stack([0 * turn, 5.6 * np.sin(turn), 5.6 * np.cos(turn)]), 1.15, 8, (.3, 40.0)))
        curl = np.array(((0, 0, -4.4), (3.0, 0, -6.4), (3.2, 0, -9.6), (.6, 0, -12), (0, 0, -15), (0, 0, -20)))
        model.add("iron", sweep(curl, (.8, 1.1, 1.2, 1.2, 1.2, 1.5), 8, (.3, 40.0)))
    if wall is not None:
        for skin, rows in model.rows.items():
            tris = np.concatenate(rows).reshape(-1, 3, 8)
            model.rows[skin] = [tris[(tris[..., 0] > wall - .5).any(1)].reshape(-1, 8)]
    return model


def bowl(model, rim, skin="iron"):
    """An eight-inch lamp bowl with its rim at `rim`: beaten iron with a rolled lip, coals inside."""
    outline = ((-21, .02), (-20.6, 7), (-18.5, 13), (-14, 18.6), (-6, 22.4), (0, 23.4), (1.2, 24.2), (2.2, 23.6), (1.8, 22.2), (-2, 21), (-7, 18.5), (-10, 14), (-11.5, 8), (-12, .02))
    model.add(skin, lathe((0, 0, rim), UP, outline, 24, (3.0, 40.0)))
    for turn in np.radians(np.arange(0, 360, 45)):
        path = np.array([(r * np.cos(turn), r * np.sin(turn), rim + z) for z, r in ((1, 24), (-6, 22.9), (-14, 19.1), (-18.5, 13.5))])
        model.add(skin, sweep(path, .9, 6, (.2, 40.0)))
    rng = np.random.default_rng(4)
    for _ in range(26):
        out, turn, size = 15 * np.sqrt(rng.random()), rng.uniform(0, 6.28), rng.uniform(2.2, 4.0)
        spot = (out * np.cos(turn), out * np.sin(turn), rim - 10.5 + .012 * out ** 2 + rng.uniform(-1, 1))
        model.add("coal", lathe(spot, rng.normal(size=3), ((-size, .02), (-.6 * size, .8 * size), (.5 * size, .9 * size), (size, .02)), 6, (.4, 20.0)))


def hanging_bowl(shell):
    """The bowl lamp on three chains from one ring."""
    model = Joiner(seed=3)
    bowl(model, -3)
    for turn in np.radians((-135, -45, 90)):
        start, end = np.array((22.6 * np.cos(turn), 22.6 * np.sin(turn), -2)), np.array((1.6 * np.cos(turn), 1.6 * np.sin(turn), 57))
        way = (end - start) / np.linalg.norm(end - start)
        across = np.cross(way, (np.cos(turn), np.sin(turn), 0))
        for number, at in enumerate(np.arange(1.5, np.linalg.norm(end - start), 4.3)):
            side = across if number % 2 else np.cross(way, across)
            loop = [start + way * (at + 3.0 * np.cos(a)) + side * 1.5 * np.sin(a) for a in np.linspace(0, 2 * np.pi, 9)]
            model.add("iron", sweep(np.array(loop), .55, 5, (.2, 40.0)))
    turn = np.linspace(0, 2 * np.pi, 13)
    model.add("iron", sweep(np.column_stack([3 * np.cos(turn), 0 * turn, 57 + 3 * np.sin(turn)]), .8, 6, (.2, 40.0)))
    return model


def standing_bowl(shell):
    """The bowl lamp on a tall iron stem with knops and a spreading foot."""
    model = Joiner(seed=4)
    bowl(model, 207)
    foot = ((0, 24), (1.6, 24), (2.4, 22.4), (5, 19), (9, 11), (13, 5.6), (16, 4.4), (17, 5.4), (18.4, 5.4), (19.4, 3.6))
    knops = [spot for z in (60, 104, 148) for spot in ((z - 4, 2.9), (z - 2.4, 4.6), (z, 5.4), (z + 2.4, 4.6), (z + 4, 2.9))]
    model.add("iron", lathe((0, 0, 0), UP, (*foot, (22, 3.1), *knops, (178, 3.0), (182, 4.6), (185, 7.5), (188, 9), (190, .02)), 16, (1.0, 40.0)))
    for turn in np.radians(np.arange(0, 360, 60)):
        path = np.array([(r * np.cos(turn), r * np.sin(turn), z) for r, z in ((21.5, 3.6), (15, 7.8), (9, 11.8), (4.6, 17))])
        model.add("iron", sweep(path, 1.0, 6, (.2, 40.0)))
    return model


def bracket(shell):
    """The lanterns' wall arm: a studded plate, a square bar with a stop at its end, and a curled brace."""
    model = Joiner(seed=5)
    model.box("iron", (-28.4, -10.6, -15.6), (-24.6, 10.6, 15.6), 2, bevel=1.4, tile=40.0)
    model.box("iron", (-25, -7, -11.6), (-22.6, 7, 13), 2, bevel=1.0, tile=40.0)
    for y in (-8.4, 8.4):
        for z in (-12.8, 0, 12.8):
            model.add("iron", rivet((-24.6, y, z), (1, 0, 0), 1.3, 8), 1.2)
    model.board("iron", (-24, .2, 6), (28.6, .2, 6), 6.4, 5.4, bevel=.9, tile=40.0)
    model.box("iron", (24.6, -4.4, 2), (28.2, 4.8, 10), 2, bevel=.8, tile=40.0)
    model.add("iron", sweep(np.array(((-23, .2, -9), (-14, .2, -7.4), (-5, .2, -2), (3, .2, 3), (8, .2, 3.4), (10, .2, .6), (7.6, .2, -1.4), (5.6, .2, .4))),
                            (1.9, 1.8, 1.7, 1.6, 1.4, 1.2, 1.0, .8), 8, (.3, 40.0)))
    return model


SKINS = {**lamps.SKINS,
         "coal": partial(material, Stuff("Rock030", .5, relief=3.0, contrast=1.6, gloss=.1, hue=.3), (40, 32, 28), 2, 512)}
LOOKS = {**lamps.LOOKS, "coal": Look(True, glossiness=10, specular=.2)}
MODELS = {"lantern1": lantern, "lantern2": partial(lantern, middle=(0, 0, -45.6), hook=True), "lantern3": partial(lantern, middle=(-36, -1.5, 0), wall=-40),
          "lantern4": hanging_bowl, "lantern5": standing_bowl, "lanthol1": bracket}
FAMILY = Family("lanterns", MODELS, SKINS, LOOKS, reach=14.0, shade=.5, thin=(.4, .8, 1.5, 1.5))

if __name__ == "__main__":
    run(FAMILY, __doc__)
