"""Build the Empire's banners: the forked hangings, the small one on its strap, the ensign flying outdoors and its iron pole."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from imperial_banners import pages
from joinery import Joiner, material, turned_over
from parts import lathe, sheet, sweep
from remodel import Family, Look, run
from scans import Stuff

#: How far down its page the middle of the forked tail is cut, and its two points.
FORK, POINTS = 167 / 224, 220 / 224


def cloth(model, skin, spots, uv, thick):
    """A cloth through the (rows, columns, 3) `spots`, seen from both sides, with a rolled hem."""
    rows = sheet(spots, uv)
    for side in (rows, turned_over(rows)):
        out = side.copy()
        out[:, :3] += out[:, 3:6] * thick / 2
        model.add(skin, out)
    edges = (spots[0], spots[-1], spots[:, 0], spots[:, -1])
    marks = (uv[0], uv[-1], uv[:, 0], uv[:, -1])
    for line, mark in zip(edges, marks):
        hem = sweep(line, thick * .9, 6, (.03, 60.0))
        hem[:, 6:8] = mark[np.linalg.norm(line[None] - hem[:, None, :3], axis=2).argmin(1)]
        model.add(skin, hem, .92)


def hanging(shell, across, down, skin="banner", span=(0.0, 1.0), deep=2.2, seed=0, model=None):
    """A forked banner hung by its upper edge: `across` its (axis, from, to), `down` the same from its top to its points."""
    model = model or Joiner(seed=seed, vary=.02)
    u, t = np.meshgrid(np.linspace(0, 1, 25), np.linspace(0, 1, 27))
    forked = skin == "banner"
    v = t * (FORK + (POINTS - FORK) * np.abs(2 * u - 1)) if forked else t
    flat = 3 - across[0] - down[0]
    spots = np.zeros((*u.shape, 3))
    spots[..., across[0]] = across[1] + (across[2] - across[1]) * u
    spots[..., down[0]] = down[1] + (down[2] - down[1]) * (span[0] + (span[1] - span[0]) * v / (POINTS if forked else 1))
    drop = span[0] + (span[1] - span[0]) * v
    spots[..., flat] = deep * (.35 + .65 * drop) * (np.sin(u * 15.2 + .8 * np.sin(3 * drop) + seed) * .6 + .3 * np.sin(u * 27 - 2 * drop))
    cloth(model, skin, spots, np.dstack([u, v]), .25 * deep)
    return model


def small_banner(shell):
    """The small banner sewn to the foot of its long red strap."""
    model = hanging(shell, (0, -32, 31), (2, 198, -58), "strap", (0.0, .505), 1.6, 4)
    hanging(shell, (0, -32.6, 31), (2, 198, -58), "banner", (.5, 1.0), 1.6, 4, model)
    return model


def ensign(shell):
    """The ensign streaming from its pole in a steady wind."""
    model = Joiner(seed=6, vary=.02)
    u, v = np.meshgrid(np.linspace(0, 1, 37), np.linspace(0, 1, 17))
    along = u * (145.6 + 22.4 * np.abs(2 * v - 1)) / 168
    x = 6.4 * np.sin(6.6 * along + 1.1 * v - .3) * along ** .7 + 1.5 * np.sin(15 * along - 3 * v) * along - 1.5
    y = 194 * along - .6
    z = 58 - 116 * v - 5 * along ** 2 * (1 - v) + 2.2 * np.sin(7 * along) * along
    cloth(model, "ensign", np.dstack([x, y, z]), np.dstack([along * 168 / 172, v]), .7)
    return model


def pole(shell):
    """The iron flagpole: a round shaft with a collar and a spear point."""
    model = Joiner(seed=7, vary=.02)
    outline = ((-202, 5.0), (-196, 5.0), (-194, 3.8), (176, 3.0), (177, 4.4), (180, 4.8), (183, 4.4), (184, 2.6), (187, 2.2), (190, 3.6), (193, 3.8), (198, 1.8), (202, .05))
    stations = [(z, float(np.interp(z, *np.transpose(outline)))) for z in np.linspace(-150, 130, 5)]
    model.add("iron", lathe((0, 0, 0), (0, 0, 1), sorted(outline + tuple(stations)), 12, (.5, 60.0)))
    return model


SKINS = {"banner": pages.banner, "ensign": pages.ensign, "strap": pages.strap, "iron": partial(material, Stuff("Metal023", .5, relief=.8, contrast=1.0, gloss=.4, hue=.3), (62, 60, 58), 3, 512)}
LOOKS = {**dict.fromkeys(SKINS, Look(True, glossiness=10, specular=.12)), "iron": Look(True, glossiness=40, specular=.7)}
MODELS = {"flag_01a": partial(hanging, across=(1, -33, 33), down=(0, -57.6, 70.4), deep=1.4, seed=1), "flag_02": partial(hanging, across=(2, -66, 66), down=(0, -115.2, 140.8), seed=2),
          "flag_05": partial(hanging, across=(0, -99, 99), down=(2, 211, -173), deep=3.4, seed=3), "flag_06": small_banner, "flaga01": ensign, "flagpole": pole}
FAMILY = Family("imperial_banners", MODELS, SKINS, LOOKS, reach=14.0, shade=.45, thin=(.25, .8, 2.0, 2.0))

if __name__ == "__main__":
    run(FAMILY, __doc__)
