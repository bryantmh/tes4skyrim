"""Build the temple's tabernacle: a gilt canopy over a small cupboard with ring handles, on a table with a carved apron."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from joinery import Joiner, material, shaped
from parts import sweep
from relief import evened
from remodel import Family, Look, run
from scans import Stuff
from setpiece import add_faces, boxed

WALNUT = Stuff("Wood062", .5, relief=1.8, contrast=1.3, gloss=.3)
GILT = Stuff("Metal007", .6, relief=2.2, contrast=1.3, gloss=.6)
#: The table's front, side by side: its (x, y) corners from the back on the left round to the back on the right.
TABLE = ((-64, 32), (-64, -16), (-32, -32), (32, -32), (64, -16), (64, 32))
#: One scroll bracket of the apron, in 192_14's texels: the dark hollow beside a leg, curling in under the gold band.
SCROLL = ((0, 32), (12, 32), (18, 42), (27, 47), (35, 50), (40, 60), (40, 68), (36, 71), (31, 68), (30, 60), (26, 55), (20, 56), (14, 62), (15, 74), (21, 84), (28, 94), (33, 108), (33, 128), (0, 128))
FOOT, TOP = -68.0, -4.0


def on_side(rows, a, b, out=0.0):
    """Rows made lying in x (along) and z, their faces toward -y, moved to stand on the table's side from `a` to `b`."""
    a, b = np.array(a, float), np.array(b, float)
    way = (b - a) / np.linalg.norm(b - a)
    into = np.array([-way[1], way[0]])
    out_rows = rows.copy()
    for k in (0, 3):
        out_rows[:, k:k + 2] = rows[:, k, None] * way + rows[:, k + 1, None] * into
    out_rows[:, :2] += a - into * out
    return out_rows


def apron(model, a, b):
    """One side of the table: its board, and a scroll bracket carved at each end, standing off a dark hollow."""
    long = float(np.hypot(*np.subtract(b, a)))
    model.add("walnut", on_side(shaped(((0, FOOT), (long, FOOT), (long, TOP - 16), (0, TOP - 16)), 3.4, 5.0, 1, 3, .1, upright=True), a, b), .5)
    spots = np.array(SCROLL, float) * (.5 * long / 64, -.5) + (0, TOP)
    middle = np.vstack([spots[1:-1], (long, 0) + spots[1:-1][::-1] * (-1, 1)])
    model.add("walnut", on_side(shaped(middle, 0, 3.6, 1, 5, .5, upright=True), a, b), 1.05)
    for one in (spots[1:-2], (long, 0) + spots[1:-2] * (-1, 1)):
        path = np.column_stack([one[:, 0], np.full(len(one), .1), one[:, 1]])
        model.add("walnut", on_side(sweep(path, .8, 6, (.2, 30.0)), a, b), 1.35)
    model.add("gilt", on_side(shaped(((0, TOP - 16), (long, TOP - 16), (long, TOP - 3.6), (0, TOP - 3.6)), -.6, 5, 1, 7, .5), a, b))


def ring_handle(model, x):
    """A gold ring hanging from a square boss on a cupboard door."""
    turn = np.linspace(0, 2 * np.pi, 21)
    model.box("gilt", (x - 1.7, -2.0, 16.9), (x + 1.7, -.4, 20.4), 0, bevel=.5)
    model.add("gilt", sweep(np.array([(x, -2.2, 17.6), (x, -2.6, 16.2)]), 1.0, 8, (.2, 20.0)))
    model.add("gilt", sweep(np.column_stack([x + 3.6 * np.sin(turn), -1.9 - .5 * np.cos(turn), 12.7 + 3.6 * np.cos(turn)]), .62, 8, (.2, 20.0)))


def tabernacle(shell):
    """The whole shrine."""
    model = Joiner(seed=9, vary=.06)
    sides = list(zip(TABLE, TABLE[1:]))
    for a, b in sides:
        apron(model, a, b)
    model.add("gilt", shaped(np.array(TABLE) * (1.012, 1.02) - (0, .6), TOP - 3.8, TOP, 2, 11, 1.0))
    top = shell.on("192_13")
    canopy = top.pick(top.points[top.faces][:, :, 2].min(1) > TOP + 1)
    gold = boxed(canopy, ("192_13",), "gilt", 90.0).rounded(38, .8, 5.0, .12).softened(2, .35, 45)
    add_faces(model, gold, 45, .05)
    wood = shell.on("192_8")
    back = wood.pick(np.ptp(wood.points[wood.faces][:, :, 1], axis=1) < .1)
    planks = boxed(back, ("192_8",), "walnut", 110.0)
    add_faces(model, planks.split(16), 40, .1)
    for a, b in (((-32, 32), (-32, 8)), ((-32, 8), (-16, 0)), ((16, 0), (32, 8)), ((32, 8), (32, 32))):
        long = float(np.hypot(*np.subtract(b, a)))
        model.add("walnut", on_side(shaped(((0, TOP), (long, TOP), (long, 28.4), (0, 28.4)), 0, 3, 1, 13, .3, upright=True), a, b))
    for low, high in ((-15.9, -.45), (.45, 15.9)):
        model.box("walnut", (low, .3, TOP + .6), (high, 3.4, 28), 2, bevel=.7, tint=1.08)
    model.box("walnut", (-16, 1.6, TOP), (16, 4, 28.2), 2, tint=.35, bevel=.1)
    for x in (-5.2, 5.2):
        ring_handle(model, x)
    return evened(model, 9.0)


SKINS = {"walnut": partial(material, WALNUT, (74, 58, 35), 1), "gilt": partial(material, GILT, (132, 99, 24), 2)}
LOOKS = {"walnut": Look(True, 26, .35), "gilt": Look(True, 55, 1.0, mirror=.45)}
FAMILY = Family("tabernacle", {"t_taber": tabernacle}, SKINS, LOOKS, reach=16.0, shade=.6, thin=(.6, 1.0, 1.5, 1.8))

if __name__ == "__main__":
    run(FAMILY, __doc__)
