"""The small carried things' pages: gold, a blue stone, aloe skin, a bright feather, gauze, and star iron with its marks."""
from functools import partial

import cv2
import numpy as np

from joinery import material
from scans import Stuff
from skins import Skin, noise, step
from trinkets.pages import SILVER
from weapons.pages import cast_gold

#: The Starstone's marks, each a few strokes of (across, down) places in a unit square, after the source's scratches.
MARKS = (((.0, 1), (.35, .0), (.6, .9)), ((.05, .15), (.75, .0), (.65, .45), (.1, 1), (.9, .9)), ((.1, .9), (.0, .1), (.8, .9), (.8, .0)), ((.0, .0), (.8, .1), (.0, .8), (.9, 1)),
         ((.9, .1), (.3, .0), (.1, .45), (.8, .6), (.6, 1), (.0, .9)), ((.0, .6), (.3, .0), (.5, .6), (.8, .1), (1, .9)), ((.5, .0), (.9, .3), (.5, .55), (.1, .3), (.5, .0)), ((.1, .0), (.2, 1), (.9, .7)),
         ((.0, .3), (.5, .0), (.9, .35), (.4, .6), (.5, 1)), ((.0, .2), (.9, .0), (.4, .5), (.8, 1)), ((.9, .0), (.1, .4), (.9, .6), (.2, 1)), ((.2, 1), (.0, .4), (.6, .0), (.9, .5), (.4, .7)))


def sky_stone(size=256):
    """A clear blue stone, paler where the light gathers on its crown, faintly clouded."""
    down = np.linspace(0, 1, size)[:, None]
    cloud = noise((size, size), (5, 4), 4, 1)
    color = np.array((.03, .36, .62)) * (1 + .22 * cloud)[..., None] + np.array((.20, .30, .30)) * step(.45, 1.0, down)[..., None]
    return Skin(np.clip(color, 0, 1), np.zeros((size, size)), np.full((size, size), .98))


def struck_gold(size=256):
    """The floor of the cut crown: gold punched close with a round tool, dark in the hollows."""
    rng, y, x = np.random.default_rng(2), *np.mgrid[:size, :size]
    height = np.zeros((size, size))
    for cx, cy, r in np.column_stack([rng.uniform(0, size, (520, 2)), rng.uniform(5, 9, 520)]):
        box = np.s_[max(0, int(cy - r)):int(cy + r) + 1, max(0, int(cx - r)):int(cx + r) + 1]
        height[box] = np.minimum(height[box], -np.clip(1 - ((x[box] - cx) ** 2 + (y[box] - cy) ** 2) / r ** 2, 0, 1))
    return Skin(np.clip(np.array((.42, .26, .075)) * (1 + .55 * height)[..., None], 0, 1), 4 * height, np.clip(.7 + .4 * height, .1, 1))


def aloe_skin(size=1024):
    """Aloe: gray-green skin ribbed along the leaf, with pale flecks in broken bands across it and a bloom of wax."""
    ribs, cloud = noise((size, size), (40, 5), 3, 11), noise((size, size), (4, 4), 5, 12)
    bands = .5 + .5 * np.sin(np.linspace(0, 2 * np.pi * 9, size)[:, None] + 1.6 * noise((size, size), (3, 3), 3, 13))
    fleck = step(1.0, 1.5, noise((size, size), (52, 22), 2, 14) + .55 * bands)
    color = np.array((.13, .30, .075)) * (1 + .07 * ribs + .15 * cloud)[..., None]
    color = color * (1 - .55 * fleck[..., None]) + np.array((.36, .47, .30)) * .55 * fleck[..., None]
    return Skin(np.clip(color, 0, 1), 1.5 * ribs + .7 * fleck + .6 * cloud, np.clip(.62 - .2 * fleck + .08 * cloud, .05, 1))


def cut_leaf(size=256):
    """The leaf's cut end: a green rind round clear, veined jelly."""
    y, x = np.mgrid[-1:1:size * 1j, -1:1:size * 1j]
    vein, out = noise((size, size), (9, 9), 4, 21), np.hypot(x, y * 1.6)
    color = np.array((.40, .50, .24)) * (1 + .10 * vein)[..., None]
    rind = step(.72, .86, out)[..., None]
    return Skin(np.clip(color * (1 - rind) + np.array((.13, .24, .07)) * rind, 0, 1), 1.5 * vein, np.full((size, size), .93))


def plume(size=1024):
    """The feather's vane, its quill down the middle: barbs slanting to the point; blue, violet, crimson, red, orange, then yellow."""
    across, down = np.linspace(-1, 1, size)[None], np.linspace(0, 1, size)[:, None]
    barb = down - .10 * np.abs(across) ** 1.2
    fade = barb + .022 * noise((size, size), (22, 5), 4, 31) + .012 * noise((size, size), (110, 3), 2, 32)
    stops = (.12, .20, .30, .38, .47, .62, .72, .82, .92, 1.0)
    tones = np.array(((.05, .06, .24), (.06, .07, .36), (.17, .06, .32), (.36, .05, .20), (.55, .055, .055), (.64, .07, .035), (.66, .21, .04), (.70, .37, .06), (.74, .54, .10), (.76, .62, .16)))
    color = np.stack([np.interp(fade, stops, tone) for tone in tones.T], -1)
    line = np.sin((down + .10 * np.abs(across) * np.sign(across)) * 2 * np.pi * 150 + .8 * noise((size, size), (40, 6), 2, 33))
    split = step(1.35, 1.9, noise((size, size), (70, 3), 2, 34)) * step(.15, .5, np.abs(across))
    color = color * (1 + .13 * line - .35 * split + .05 * noise((size, size), (8, 8), 4, 35))[..., None]
    return Skin(np.clip(color, 0, 1), 1.0 * line - 1.6 * split, np.clip(.5 + .1 * line - .2 * split, .05, 1))


def horn(size=128):
    """The feather's quill: gray horn."""
    return Skin(np.clip(np.array((.44, .46, .50)) * (1 + .10 * noise((size, size), (4, 20), 3, 41))[..., None], 0, 1), np.zeros((size, size)), np.full((size, size), .7))


def gauze(size=1024, threads=44, stained=False):
    """Loose linen weave with slubs and dropped threads; `stained` with old blood soaked through its middle."""
    down, across = np.mgrid[:size, :size] / size
    drift = [.10 * noise((size, size), cells, 3, seed) for cells, seed in (((5, 20), 51), ((20, 5), 52))]
    warp, weft = across * threads + drift[0], down * threads + drift[1]
    thick = [1 + .25 * noise((size, size), cells, 2, seed) for cells, seed in (((4, threads), 53), ((threads, 4), 54))]
    over = np.cos(np.pi * np.floor(warp)) * np.cos(np.pi * np.floor(weft))
    round_ = [np.clip(1 - ((np.mod(line, 1) - .5) / (.46 * fat)) ** 2, 0, 1) ** .5 for line, fat in zip((warp, weft), thick)]
    height = np.maximum(round_[0] * (1 + .35 * over), round_[1] * (1 - .35 * over))
    soil = noise((size, size), (4, 4), 5, 55)
    color = np.array((.60, .575, .52)) * (.45 + .50 * np.clip(height, 0, 1.2) + .05 * soil)[..., None]
    if stained:
        color = soaked(color, down, across)
    return Skin(np.clip(color, 0, 1), 5.0 * height, np.clip(.12 + .05 * height, .05, 1))


def soaked(color, down, across):
    """`color` with a stain of old blood: a dark ragged heart, a browner tide line, and spots thrown off it."""
    shape = color.shape[:2]
    far = np.hypot((across - .40) / .23, (down - .50) / .38) + .26 * noise(shape, (6, 6), 5, 61, .6)
    drops = step(1.75, 2.1, noise(shape, (15, 15), 2, 62)) * step(1.7, 1.1, far)
    wet = np.maximum(step(1.02, .90, far), drops)
    heart, tide = step(.75, .25, far), np.exp(-((far - .93) / .06) ** 2)
    blood = np.array((.36, .085, .045)) * (1 - .45 * heart - .25 * tide)[..., None]
    amount = (.88 * wet)[..., None]
    return color * (1 - amount) + blood * amount * (.55 + .75 * color.mean(2, keepdims=True))


def star_iron(shape, count, seed):
    """Black iron fallen from the sky, dimpled and crusted, with white marks scratched in it in loose rows."""
    fine, dimple = noise(shape, (30, 30 * shape[1] // shape[0]), 4, seed), noise(shape, (7, 7 * shape[1] // shape[0]), 3, seed + 1)
    glint = step(1.7, 2.3, noise(shape, (90, 90 * shape[1] // shape[0]), 1, seed + 2))
    color = np.array((.055, .052, .050)) * (1 + .35 * fine + .25 * dimple)[..., None] + .10 * glint[..., None]
    scratch, rng = scored(shape, count, seed), np.random.default_rng(seed)
    worn = scratch * np.clip(.75 + .3 * noise(shape, (40, 40), 3, seed + 3) + rng.uniform(-.15, .15), 0, 1)
    color = color * (1 - worn[..., None]) + np.array((.56, .56, .54)) * worn[..., None]
    return Skin(np.clip(color, 0, 1), 9.0 * dimple + 4.5 * fine - 2.5 * scratch, np.clip(.5 + .12 * fine - .3 * worn, .05, 1))


def scored(shape, count, seed):
    """0 to 1 where one of `count` (rows, columns) scattered marks is scratched; they repeat across the page's sides."""
    rng, canvas = np.random.default_rng(seed), np.zeros(shape, np.uint8)
    rows, columns = count
    tall, wide = shape[0] / rows, shape[1] / columns
    for row, column in np.ndindex(rows, columns):
        if rng.random() < .10:
            continue
        mark, turn, size = np.array(MARKS[rng.integers(len(MARKS))]) - .5, rng.normal(0, .35), min(tall, wide) * rng.uniform(.55, .85)
        spun = mark @ np.array(((np.cos(turn), np.sin(turn)), (-np.sin(turn), np.cos(turn)))) * size
        spot = spun + ((column + .5 + rng.uniform(-.18, .18)) * wide, (row + .5 + rng.uniform(-.18, .18)) * tall)
        cv2.polylines(canvas, [np.round(spot * 16).astype(np.int32)], False, 255, max(2, int(size / 11)), cv2.LINE_AA, 4)
    rough = noise(shape, (60, 60), 3, seed + 5)
    return step(.25, .75, cv2.GaussianBlur(canvas, (0, 0), 1.6) / 255.0 + .16 * rough * (canvas > 0))


SKINS = {"gold": cast_gold, "struck": struck_gold, "silver": partial(material, SILVER, (166, 166, 162), 7, 512), "sky": sky_stone, "aloe": aloe_skin, "gel": cut_leaf,
         "thorn": partial(material, Stuff("Wood062", .4, relief=.4, contrast=.4, gloss=.4), (128, 116, 62), 3, 128), "quill": horn, "plume": plume, "gauze": gauze, "blood": partial(gauze, stained=True),
         "marks": partial(star_iron, (1024, 1024), (9, 8), 71), "edge": partial(star_iron, (256, 2048), (2, 18), 81)}
