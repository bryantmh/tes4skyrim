"""The cavern mushrooms' skins and the spots on them, drawn once for the texture and for the model's swellings."""
from functools import lru_cache, partial

import numpy as np
from scipy.ndimage import gaussian_filter
from scipy.spatial import cKDTree

from scans import Stuff, aged, cut
from skins import Skin, noise, step

SIZE = 1024
FLESH = Stuff("Leather011", .6, relief=1.0, contrast=.7, gloss=.45, hue=.2)


@lru_cache(None)
def cells(count, seed, loose=.8):
    """(distance to the nearest middle, distance to the next cell, cell number) over a repeating page scattered with `count` cells."""
    rng, side = np.random.default_rng(seed), int(np.ceil(np.sqrt(count)))
    grid = np.stack(np.meshgrid(np.arange(side), np.arange(side), indexing="ij"), -1).reshape(-1, 2)
    spots = (grid + .5 + loose * rng.uniform(-.5, .5, grid.shape)) / side
    around = np.concatenate([spots + (a, b) for a in (-1, 0, 1) for b in (-1, 0, 1)])
    at = (np.mgrid[:SIZE, :SIZE].reshape(2, -1).T + .5) / SIZE
    away, number = cKDTree(around).query(at, k=2)
    return (away[:, 0] * side).reshape(SIZE, SIZE), ((away[:, 1] - away[:, 0]) * side).reshape(SIZE, SIZE), (number[:, 0] % len(spots)).reshape(SIZE, SIZE)


def crimson_marks():
    """(wart 0..1, ring 0..1): sparse warts of uneven size, pale-rimmed."""
    away, _, number = cells(49, 3)
    size = np.random.default_rng(8).choice((.0, .16, .22, .30), number.max() + 1)[number] * (1 + .3 * noise((SIZE, SIZE), (12, 12), 2, 4))
    near = away / np.maximum(size, 1e-3)
    return np.sqrt(np.clip(1 - near ** 2, 0, 1)), np.exp(-((near - .85) / .22) ** 2) * (size > .05)


def blister_marks():
    """(blister 0..1, cell number): swellings pressed against each other."""
    away, edge, number = cells(81, 5, .95)
    return np.clip(edge / .55, 0, 1) ** .5 * np.clip(1.15 - .5 * away, 0, 1), number


def ring_marks():
    """(crater rim 0..1, distance from each eye): the eyed pattern of the small ones."""
    away, edge, _ = cells(36, 7, .7)
    return np.exp(-((edge - .10) / .16) ** 2), away


MARKS = {"crimson": crimson_marks, "blistered": blister_marks, "ringed": ring_marks}


@lru_cache(None)
def swelling(skin):
    """The page `skin`'s spots as a smooth height field for the model."""
    return gaussian_filter(MARKS[skin]()[0], 6, mode="wrap")


def mixed(low, high, amount):
    """Two colors (0..255) blended by a field."""
    return np.array(low) / 255 * (1 - amount[..., None]) + np.array(high) / 255 * amount[..., None]


def crimson():
    """Wet crimson skin, darker in clouds, its warts red inside a pale crust."""
    wart, crust = crimson_marks()
    tone, relief = cut(FLESH, (SIZE, SIZE), 1, tiling=True)
    color = mixed((52, 7, 15), (138, 20, 38), step(-.6, .7, noise((SIZE, SIZE), (7, 7), 5, 2))) * tone
    color += (np.array((.59, .16, .10)) * tone - color) * step(.2, .7, wart)[..., None]
    color += (np.array((.66, .58, .50)) * tone - color) * (.9 * crust)[..., None]
    return Skin(np.clip(aged(color, 12 * wart, 3), 0, 1), relief + 14 * wart + 5 * crust, .62 - .3 * crust)


def blistered():
    """Green blisters, some ripened yellow, some split red, dark slime between them."""
    swollen, number = blister_marks()
    tone, relief = cut(FLESH, (SIZE, SIZE), 5, tiling=True)
    ripe = np.random.default_rng(6).random(number.max() + 1)[number][..., None]
    skin = np.where(ripe < .2, np.array((114, 104, 44)), np.where(ripe > .88, np.array((112, 34, 26)), np.array((48, 86, 40)))) / 255
    color = skin * tone * (.35 + .8 * swollen)[..., None]
    color += (np.array((.05, .07, .09)) - color) * step(.45, .1, swollen)[..., None]
    color += .10 * step(.7, 1.0, swollen)[..., None] * np.array((1, 1, .6))
    return Skin(np.clip(aged(color, 14 * swollen, 7), 0, 1), relief + 22 * swollen, .45 + .4 * swollen)


def ringed():
    """Rust-red skin with pale-lipped craters, each round a slate-blue eye."""
    lip, away = ring_marks()
    tone, relief = cut(FLESH, (SIZE, SIZE), 9, tiling=True)
    cloud = step(-.6, .6, noise((SIZE, SIZE), (3, 3), 4, 8))
    color = mixed((116, 40, 24), (74, 50, 40), cloud)
    color += (mixed((176, 116, 74), (172, 166, 156), cloud) - color) * lip[..., None]
    eye = step(.24, .15, away)
    color += (np.array((.13, .14, .22)) - color) * (.92 * eye)[..., None]
    return Skin(np.clip(aged(color * tone, 9 * lip, 3), 0, 1), relief + 11 * lip - 7 * eye, .4 + .35 * eye)


def fibrous(low, high, seed):
    """A stem's skin: long fibers, bruised and scaly in patches."""
    size = (SIZE, SIZE // 2)
    fiber = noise(size, (4, 60), 4, seed) + .5 * noise(size, (9, 22), 4, seed + 1)
    scale = np.clip(noise(size, (16, 9), 4, seed + 2), 0, 1)
    tone, relief = cut(FLESH, size, seed, tiling=True)
    color = mixed(low, high, step(-1.0, 1.0, fiber)) * tone * (1 - .35 * scale)[..., None]
    return Skin(np.clip(aged(color, 5 * fiber, seed), 0, 1), relief + 5 * fiber + 3 * scale, np.full(size, .35))


def gilled():
    """The gills' thin brown flesh, paler toward the rim."""
    size = (512, 512)
    line = noise(size, (3, 48), 3, 2)
    color = mixed((58, 30, 21), (108, 66, 46), step(-1, 1, line + .4 * noise(size, (4, 4), 4, 3)))
    return Skin(color, 3 * line, np.full(size, .25))


SKINS = {"crimson": crimson, "blistered": blistered, "ringed": ringed, "gills": gilled, "jade": partial(fibrous, (18, 58, 38), (52, 128, 84), 3),
         "tawny": partial(fibrous, (62, 46, 28), (134, 108, 72), 5)}
