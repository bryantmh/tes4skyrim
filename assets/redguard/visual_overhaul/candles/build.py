"""Build the gold candlesticks, small and standing, and the burnt candle end that is set into them."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from joinery import material
from parts import lathe, runs, sheet, sweep
from remodel import Family, Look, Model, run
from scans import Stuff
from skins import Skin, noise, step

#: The small stick from its foot to the lip of its cup, as (height, radius).
SMALL = ((-32, .02), (-32, 2.5), (-31.7, 2.75), (-31.2, 2.7), (-30.9, 2.3), (-30.2, 2.2), (-29.4, 1.65), (-28.2, 1.2), (-27.3, 1.0), (-26.9, 1.35), (-26.4, 1.4),
         (-26.0, 1.05), (-24.6, 1.2), (-22.6, 1.75), (-21.0, 2.2), (-20.0, 2.3), (-19.4, 2.0), (-18.7, 1.25), (-18.1, 1.0), (-17.7, 1.3), (-17.1, 2.1), (-16.5, 2.7),
         (-16.0, 2.85), (-15.7, 2.7), (-16.1, 2.2), (-16.3, 1.2), (-16.3, .02))
#: The standing one: a stepped foot, a long shaft with turned knops, and a deep cup.
TALL = ((-76, .02), (-76, 7.4), (-75.4, 7.8), (-74.6, 7.7), (-74.0, 6.9), (-73.2, 6.7), (-71.6, 5.0), (-70.2, 3.5), (-69.0, 2.6), (-68.2, 2.9), (-67.4, 2.9), (-66.8, 2.2),
        (-62, 1.95), (-50, 1.75), (-37.4, 1.7), (-36.8, 2.3), (-35.8, 2.6), (-34.8, 2.3), (-34.2, 1.7), (-20, 1.65), (-14.6, 1.65), (-14, 2.4), (-12.6, 3.0), (-11.2, 2.4),
        (-10.6, 1.65), (6, 1.65), (22, 1.7), (34, 1.8), (41, 1.95), (42.4, 2.0), (43, 2.7), (43.8, 2.9), (44.6, 2.4), (46.5, 2.7), (49, 4.2), (51, 5.6), (52, 6.1), (52.6, 5.9),
        (54, 5.0), (56.5, 4.4), (58.2, 4.7), (59, 5.0), (59.3, 4.7), (58.4, 3.6), (58.0, 1.2), (58.0, .02))


def gadroons(model, outline, low, high, count, depth, sides=48):
    """The part of a turned stick between two heights with lobes chased round it."""
    z, r = np.array(outline, float).T
    keep = (z >= low) & (z <= high)
    turn = np.linspace(0, 2 * np.pi, sides + 1)
    swell = 1 + depth * (np.abs(np.sin(turn * count / 2)) - .5) * np.sin(np.pi * np.clip((z[keep] - low) / (high - low), 0, 1))[:, None]
    wide = r[keep][:, None] * swell
    points = np.stack([wide * np.cos(turn), wide * np.sin(turn), np.broadcast_to(z[keep][:, None], wide.shape)], -1)
    uv = np.dstack(np.broadcast_arrays(np.linspace(0, 1, sides + 1)[None], (runs(np.column_stack([z[keep], r[keep]])) / 12)[:, None]))
    model.add("gold", sheet(points, uv, flip=True))


def turned(model, outline, lobed, count, sides=22):
    """A turned stick whose `lobed` spans (low, high) are chased."""
    heights = np.array([z for z, _ in outline])
    cuts = [0, *(int(np.argmin(np.abs(heights - z))) for span in lobed for z in span), len(outline) - 1]
    for part, (first, last) in enumerate(zip(cuts, cuts[1:])):
        if part % 2:
            gadroons(model, outline, heights[first], heights[last], count, .13)
        elif last > first:
            model.add("gold", lathe((0, 0, 0), (0, 0, 1), outline[first:last + 1], sides, (1.0, 12.0)))


def candle(model, foot, top, radius, seed, burnt=True):
    """A candle with an uneven, dished top, wax run down its side and a bent wick, black when it has burnt."""
    rng, turn = np.random.default_rng(seed), np.linspace(0, 2 * np.pi, 17)
    lean = .10 * radius * np.sin(turn + rng.uniform(0, 6)) + .06 * radius * np.sin(3 * turn)
    rows = [(foot, 1.0), (foot + .5 * (top - foot), .98), (top - .35 * radius, 1.0), (top, .93), (top - .06 * radius, .72), (top - .30 * radius, .4), (top - .34 * radius, .02)]
    points = np.array([np.column_stack([share * radius * np.cos(turn), share * radius * np.sin(turn), z + lean * (z > top - radius)]) for z, share in rows])
    uv = np.dstack(np.broadcast_arrays(np.linspace(0, 1, 17)[None], ((top - np.array([z for z, _ in rows])) / 9)[:, None]))
    model.add("wax", sheet(points, uv, flip=True))
    for _ in range(4):
        at, long = rng.uniform(0, 2 * np.pi), rng.uniform(.25, .8) * (top - foot)
        way = np.array((np.cos(at), np.sin(at), 0))
        path = np.array([way * radius * .9 + (0, 0, top - .05 * radius), way * radius * 1.0 + (0, 0, top - .3 * long), way * radius * 1.02 + (0, 0, top - long)])
        model.add("wax", sweep(path, np.array((.05, .075, .13)) * radius, 6, (.3, 9.0)))
    wick = np.array(((0, 0, top - .4 * radius), (.03, 0, top + .25 * radius), (.16 * radius, .05, top + .6 * radius)))
    model.add("wick", sweep(wick, .10 * radius, 6, (.3, 4.0)), .45 if burnt else 1.0)


def small_stick(shell):
    """The small candlestick with its candle."""
    model = Model()
    turned(model, SMALL, ((-24.6, -19.4),), 10)
    candle(model, -16.3, -8, 1.02, 3)
    return model


def standing_stick(shell):
    """The tall candlestick that stands on the floor."""
    model = Model()
    turned(model, TALL, ((-73.2, -69.0), (44.6, 52)), 12)
    candle(model, 58, 67, 1.05, 5)
    return model


def candle_end(shell):
    """The burnt candle that is set above a stick."""
    model = Model()
    candle(model, 2, 8.2, 1.05, 7)
    return model


def tallow(size=256):
    """Old ivory wax, yellower and sooty near the flame."""
    cloud, down = noise((size, size), (4, 4), 5, 2), np.linspace(0, 1, size)[:, None]
    soot = step(.13, .0, down + .05 * cloud)[..., None]
    color = np.array((.70, .62, .44)) * (1 + .06 * cloud)[..., None]
    color = color * (1 - .55 * soot) + np.array((.16, .11, .07)) * .55 * soot
    return Skin(np.clip(color, 0, 1), .8 * cloud, .55 - .2 * soot[..., 0] * np.ones((size, size)))


SKINS = {"gold": partial(material, Stuff("Metal009", .4, relief=.5, contrast=.6, gloss=.75, hue=.2), (176, 126, 48), 1, 512, .12), "wax": tallow,
         "wick": partial(material, Stuff("Fabric030", .5, relief=1.0, contrast=.6, gloss=.05), (70, 60, 48), 3, 256)}
LOOKS = {"gold": Look(glossiness=70, specular=1.1, mirror=.9), "wax": Look(glossiness=35, specular=.5, through=1.2)}
FAMILY = Family("candles", {"candbot1": small_stick, "candbot2": standing_stick, "candtop1": candle_end}, SKINS, LOOKS, reach=5.0, shade=.55,
                thin=(.12, 1.0, 2.0, 2.0))

if __name__ == "__main__":
    run(FAMILY, __doc__)
