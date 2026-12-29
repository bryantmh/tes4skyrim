"""The log ends that run out of the harbor house's side wall, where its source has a stone box to climb by.

See: docs/commentary/assets_redguard_visual_overhaul.md#log-ends
"""
from dataclasses import replace

import numpy as np

from joinery import material
from overhaul_build import source_image
from pages import DARK_WOOD
from parts import circle, lathe
from scans import cut
from skins import Skin, grid, grime, noise, step

#: How many logs lie side by side in the box, and how far the thinnest and the shortest stay behind the largest.
COUNT, THIN, SHORT = 5, .07, 9.0


def timber(page="132_0"):
    """The mean color of the beams over the house's door, 0..255."""
    return np.asarray(source_image(page).convert("RGB"), float).mean((0, 1))


def bark():
    """The side of a peeled log, its grain running along it."""
    return material(replace(DARK_WOOD, turn=90.0), timber(), 3)


def end_grain():
    """A sawn log's end: yearly rings about its heart, and drying splits."""
    shape = (512, 512)
    u, v = grid(shape)
    away, turn = np.hypot(u - .48, v - .53) + .012 * noise(shape, (4, 4), 3, 2), np.arctan2(u - .48, v - .53)
    ring = .5 + .5 * np.sin(away * 150)
    split = step(.965, 1, np.cos(turn * 5 + 1.4 * noise(shape, (3, 3), 2, 5))) * step(.05, .2, away)
    grain, relief = cut(DARK_WOOD, shape, 6, tiling=True)
    tone = 1.05 + .16 * ring - .6 * split
    return grime(Skin(np.clip(timber() / 255 * tone[..., None] * grain, 0, 1), 1.4 * ring - 5 * split + relief, np.full(shape, .12)), .25, 7)


def log_ends(model, box):
    """Logs side by side out of the wall, whose tops and ends are those of the source's `box`, a Shell on the wall's west side."""
    low, high = box.points.min(0), box.points.max(0)
    rng, wide = np.random.default_rng(8), (high[1] - low[1]) / COUNT
    for number in range(COUNT):
        radius, end = wide / 2 * (1 - THIN * rng.random()), low[0] + SHORT * rng.random()
        start = np.array([high[0] + 4, low[1] + wide * (number + .5), high[2] - radius])
        long, tone = start[0] - end, rng.uniform(.86, 1.0)
        outline = [(0, radius), (long * .5, radius * .985), (long - 2.5, radius), (long, radius - 2.5)]
        model.add("log", lathe(start, (-1, 0, 0), outline, 20, (1.0, 180.0)), tone)
        ring = circle(20) * (radius - 2.5)
        fan = np.stack([np.zeros((20, 2)), ring[1:], ring[:-1]], 1).reshape(-1, 2)
        spots = np.column_stack([np.full(len(fan), end), start[1] + fan[:, 0], start[2] + fan[:, 1]])
        model.add("log_end", np.column_stack([spots, np.tile((-1.0, 0, 0), (len(fan), 1)), .5 + .48 * fan / radius]), tone)
