"""Build hung cloth: the washing on the harbor's lines, a pair of velvet curtains on a rod, and the tavern's banner."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from hangings import pages
from imperial_banners.build import cloth
from joinery import Joiner, loft, material, turned_over
from parts import sheet
from remodel import Family, Look, run
from scans import Stuff
from wagons.cloth import cloth as woven


def tube(model, skin, rings, seed, tile=48.0, tint=1.0):
    """A hanging tube of cloth, a sleeve, a leg or a body, through (middle, half width, half depth) `rings`, open at its end."""
    turn, loops = 2 * np.pi * np.arange(28) / 28, []
    for i, (middle, wide, deep) in enumerate((*rings, (np.array(rings[-1][0]) + (0, 0, 2.5), .86 * rings[-1][1], .7 * rings[-1][2]))):
        crease = 1 + (.07 * np.sin(3 * turn + seed + .5 * i) + .06 * np.sin(7 * turn - .3 * i + 2 * seed)) * min(i, 3) / 2
        loops.append(np.column_stack([wide * crease ** .4 * np.cos(turn), deep * crease ** 2 * np.sin(turn), 0 * turn]) + middle)
    model.lay(skin, loft, loops, crease=60.0, tile=tile, tint=tint)


def trousers(shell):
    """Gray trousers hung by the waist: a band over two legs that meet in a seam down to the crotch."""
    model = Joiner(seed=1, vary=.02)
    turn = 2 * np.pi * np.arange(28) / 28
    tube(model, "gray", [((-1, 0, z), wide, deep) for z, wide, deep in ((-.9, 10.0, 1.9), (-1.2, 10.4, 2.6), (-3.4, 10.4, 2.7), (-3.8, 10.0, 2.2))], 1, tint=.92)
    for side, foot in ((-1, -7.0), (1, 5.0)):
        loops = []
        for i, z in enumerate((-1.4, -4, -7, -10, -12.5, -16, -21, -27, -33, -38, -40.4, -41, -38.5)):
            split = np.clip((-z - 9) / 5, 0, 1)
            inner, outer = -1 + side * (.02 + 1.0 * split + 1.9 * np.clip((-z - 14) / 26, 0, 1)), np.interp(-z, (0, 10, 41), (-1 + side * 9.7, -1 + side * 9.9, foot + side * 3.2))
            square, half = .5 + .5 * split, abs(outer - inner) / 2 * (.85 if i == 12 else 1)
            deep = np.interp(-z, (0, 5, 9, 14, 41), (.7, 1.1, 2.0, 2.2, 1.7)) * (.7 if i == 12 else 1)
            fold = 1 + (.10 * np.sin(3 * turn + side + .4 * i) + .07 * np.sin(5 * turn - .5 * i)) * min(i, 4) / 4
            loops.append(np.column_stack([(inner + outer) / 2 + half * np.sign(np.cos(turn)) * np.abs(np.cos(turn)) ** square, deep * fold * np.sign(np.sin(turn)) * np.abs(np.sin(turn)) ** square, np.full(28, z)]))
        model.lay("gray", loft, loops, crease=60.0, tile=48.0)
    return model


def shirt(shell):
    """A gray shirt with a green vest over it, hung by its hem so that its sleeves dangle."""
    model = Joiner(seed=2, vary=.03)
    body = ((0, 9.4, .9), (-3, 9.6, 1.4), (-10, 10.2, 2.3), (-17, 11, 2.6), (-21, 10.6, 2.6), (-24.5, 7.4, 2.2), (-27, 4.6, 1.8))
    tube(model, "gray", [((.5, 0, z), wide, deep) for z, wide, deep in body], 1)
    for side in (-1, 1):
        path = np.linspace((7.5 * side + .5, 0, -20.5), (14.6 * side, 0, -30.4), 6)
        way = np.array((side * .58, 0, -.81))
        across, turn = np.array((side * .81, 0, .58)), 2 * np.pi * np.arange(20) / 20
        loops = [middle + w * np.cos(turn)[:, None] * across + (1.9 + .25 * np.sin(4 * turn + i))[:, None] * np.sin(turn)[:, None] * (0, 1, 0)
                 for i, (middle, w) in enumerate(zip(np.vstack([path, path[-1] - 2 * way]), (4.6, 4.7, 4.5, 4.3, 4.2, 4.4, 3.6)))]
        model.lay("gray", loft, loops, crease=60.0, tile=48.0)
        vest(model, side, body)
    return model


def vest(model, side, body):
    """One half of the green vest, its front edge curving back from the hem to the arm, with a rolled border."""
    high = np.linspace(.3, -20.5, 15)
    wide, deep = (np.interp(-high, [-z for z, *_ in body], [ring[k] for ring in body]) for k in (1, 2))
    open_ = np.interp(-high, (0, 8, 14, 18, 20.5), (.9, 2.6, 5.2, 8.2, 10.2))
    share = np.linspace(-1, 1, 21)
    turn = np.arccos(np.clip(open_ / (wide + .5), 0, .999))[:, None] * share
    spots = np.dstack([.5 + side * (wide[:, None] + .5) * np.cos(turn), (deep[:, None] + .55) * np.sin(turn), np.repeat(high[:, None], 21, 1)])
    cloth(model, "green", spots, np.dstack([share[None] * .3 + np.zeros((15, 1)), np.repeat(-high[:, None] / 48, 21, 1)]), .35)


def hung_over(shell, skin, left, right, long, seed, page=(1.0, 1.0)):
    """A sheet folded over a line: a short flap behind, the rest in front in loose upright folds."""
    model, wide = Joiner(seed=seed, vary=.02), right - left
    down = np.r_[-5.2, -2.5, -1.0, -.35, 0, .35, 1.0, np.linspace(2.5, long, 16)]
    u = np.linspace(0, 1, 37)
    fold = np.sin(u * wide * .62 + seed)[None] * .6 + np.sin(u * wide * 1.31 + 2 * seed)[None] * .3
    slack = np.clip(np.abs(down) / 12, 0, 1)[:, None]
    y = -np.sign(down)[:, None] * np.sqrt(np.clip(np.abs(down), 0, .8))[:, None] * .8 + fold * slack * 1.5
    z = -np.abs(down)[:, None] - .5 * slack * np.cos(u * 9 + seed)[None]
    x = left + wide * (u[None] + .012 * np.sin(down / 6 + seed)[:, None] * slack)
    v = (down - down[0]) / np.ptp(down)
    cloth(model, skin, np.dstack([x, y, z]), np.dstack(np.broadcast_arrays(u[None] * page[0], v[:, None] * page[1])), .3)
    return model


def curtains(shell):
    """Two velvet curtains gathered on a wooden rod."""
    model = Joiner(seed=6, vary=.03)
    model.board("wood", (-56, 0, 68), (56, 0, 68), 7.8, 5.8, up=(0, 1, 0), bevel=1.2, stations=6, worn=.25)
    for top, foot, seed in (((-48.4, -.6), (-49.4, 3.4), 1), ((.8, 48.6), (-1.6, 52.4), 2)):
        u, t = np.meshgrid(np.linspace(0, 1, 73), np.r_[-.022, 0, .02, np.linspace(.05, 1, 17)])
        x = (top[0] + (top[1] - top[0]) * u) * (1 - t) + (foot[0] + (foot[1] - foot[0]) * u) * t
        deep = np.interp(t, (0, .1, 1), (1.4, 1.7, 2.7))
        phase = 2 * np.pi * 6.5 * u + .8 * np.sin(2.6 * t + seed) + seed
        y = deep * (np.sin(phase) + .22 * np.sin(2.3 * phase + 3 * t)) - 1.2
        x = x + .55 * deep * np.cos(phase) * np.clip(t * 4, 0, 1) * (np.abs(2 * u - 1) < .97)
        z = 65.4 - 134.5 * t - (3.2 * np.sin(np.pi * u) + 1.2 * np.sin(phase)) * np.clip(t, 0, 1) ** 3
        cloth(model, "velvet", np.dstack([x, y, z]), np.dstack([u, np.clip(t, .002, .998)]), .7)
    return model


def banner(shell):
    """The tavern's long forked banner, painted differently on its two sides."""
    model = Joiner(seed=9, vary=.02)
    u, t = np.meshgrid(np.linspace(0, 1, 21), np.linspace(0, 1, 61))
    v = t * (.875 + .125 * np.abs(2 * u - 1))
    z = 1.1 * np.sin(9 * v + 1.5 * u) * (.3 + v) + .6 * np.sin(u * 11 + 5 * v) * v
    spots = np.dstack([-32 + 64 * u, 192 - 384 * v, z])
    rows = sheet(spots, np.dstack([u, v]))
    rows = rows if rows[:, 5].mean() > 0 else turned_over(rows)
    back = turned_over(rows)
    back[:, 6] = 1 - back[:, 6]
    for skin, side in (("patched", rows), ("stags", back)):
        side[:, :3] += side[:, 3:6] * .5
        model.add(skin, side)
    for line, across in ((spots[0], (u[0], v[0])), (spots[-1], (u[-1], v[-1])), (spots[:, 0], (u[:, 0], v[:, 0])), (spots[:, -1], (u[:, -1], v[:, -1]))):
        model.add("patched", pages.hem(line, np.column_stack(across), .8))
    return model


SKINS = {"gray": partial(woven, (96, 103, 126), 1024, 1), "green": partial(woven, (18, 92, 60), 512, 2), "linen": partial(woven, (138, 138, 134), 1024, 3), "slate": partial(woven, (98, 105, 126), 1024, 4),
         "dotted": pages.dotted, "velvet": pages.velvet, "patched": pages.patched, "stags": pages.stags,
         "wood": partial(material, Stuff("Wood067", .5, relief=2.0, contrast=1.3, gloss=.25, hue=.25), (74, 36, 19), 5, 512)}
LOOKS = {**dict.fromkeys(SKINS, Look(glossiness=8, specular=.08)), "velvet": Look(glossiness=14, specular=.2), "wood": Look(glossiness=22, specular=.3)}
MODELS = {"hbcloth1": trousers, "hbcloth2": shirt, "hbcloth3": partial(hung_over, skin="linen", left=-32, right=16, long=31.5, seed=3), "hbcloth4": partial(hung_over, skin="dotted", left=-16, right=0, long=23.5, seed=4, page=(1.0, 1.75)),
          "hbcloth5": partial(hung_over, skin="slate", left=-16, right=0, long=31.5, seed=5, page=(.4, .9)), "tapstry": curtains, "tv_bannr": banner}
FAMILY = Family("hangings", MODELS, SKINS, LOOKS, reach=8.0, shade=.5, thin=(.15, .8, 2.0, 2.0))

if __name__ == "__main__":
    run(FAMILY, __doc__)
