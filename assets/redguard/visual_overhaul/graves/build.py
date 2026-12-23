"""Build the two carved tombs of the Necromancer's Isle: the marble "RIP" stone and the long stone with its acanthus frieze."""
from functools import lru_cache, partial
from pathlib import Path
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import distance_transform_edt, gaussian_filter

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from cage_sculpt import spline
from joinery import Joiner, box, loft
from parts import beam, sheet
from remodel import Family, Look, run
from scans import LIFT, Stuff, aged, cut
from skins import Skin, grime, noise, step

ROCK = Stuff("Rock030", .5, relief=1.6, contrast=.55, gloss=.2, hue=.2)
GRAY, GREEN = (122, 123, 121), (110, 119, 111)
#: Texels per unit of the lettered faces and friezes.
FINE = 12
#: The left half of the marble stone's carving, as lines on its 96 by 24 base, from its middle and up from its foot.
WING = {"rim": [(-34, 9.5), (-27, 14), (-18.5, 17), (-11, 15.2), (-4.6, 11)],
        "keel": [(-34, 9.5), (-27, 7.6), (-20, 4.6), (-13, 4.2), (-9, 2.2)],
        "curl": [(-4.6, 11), (-7.4, 10), (-8.4, 6.6), (-10.6, 5.2), (-11.4, 7.2), (-9.6, 8.0)],
        "rib one": [(-9, 12.6), (-15, 12.4), (-21, 10.4), (-26, 9.8)], "rib two": [(-9.6, 10), (-15, 8.8), (-20, 6.8), (-23, 6.6)]}
CENTER = [[(-6, 18.4), (-3, 16.4), (0, 15.8), (3, 16.4), (6, 18.4)], [(-6.4, 3.4), (-3, 6.0), (0, 7), (3, 6.0), (6.4, 3.4)]]
#: Half of one repeat of the acanthus frieze, on 45 by 24 units: fronds from the foot of its middle.
FROND = [[(0, 1.6), (2.2, 7), (6, 12.4), (11, 14.6), (15.6, 13), (16.6, 9.4), (13.8, 7.6), (11.8, 9.4)],
         [(0, 1.6), (4, 4.6), (8.6, 5.2), (11.6, 3.2), (10.4, 1.8)], [(22.5, 1.6), (21.4, 8), (18.8, 13), (15, 17)],
         [(0, 1.6), (.2, 9), (0, 17)], [(6, 12.4), (8, 9.6), (9.4, 7.4)], [(11, 14.6), (12, 11.8), (11.8, 9.4)]]
#: The frieze's bead ends, and the row of beads over it: (across, up, radius).
BEADS = [(side * x, y, 1.7) for side in (1, -1) for x, y in ((11.8, 9.4), (10.6, 2.2), (15.4, 17.2))]
BEADS += [(x, 20.4, 1.45) for x in np.arange(-20.25, 22.5, 4.5)]
#: The long stone's family name: the isle's own Hallins, for the same stone stands on eleven graves.
INSCRIPTION = "HALLIN"


def marble(paint, veins=.55, seed=0, shape=(1024, 1024)):
    """(color, relief) of polished stone in `paint`, clouded and crossed by thin dark veins."""
    tone, relief = cut(ROCK, shape, seed, tiling=True)
    broad = noise(shape, (4, 4), 5, seed + 1, .6)
    vein = np.maximum(*(step(.07, 0, np.abs(noise(shape, (3, 3), 4, seed + 2 + i, .55))) for i in range(2)))
    vein *= np.clip(.55 + noise(shape, (4, 4), 3, seed + 7), 0, 1)
    color = np.array(paint) / 255 * LIFT * tone * ((1 + .09 * broad) * (1 - veins * vein))[..., None]
    return color, relief - 1.2 * vein


def plain(paint, veins, seed):
    """A page of the stone without carving."""
    color, relief = marble(paint, veins, seed)
    return grime(Skin(aged(color, relief, seed), relief, np.full(relief.shape, .3)), .12, seed)


def carved(paint, veins, seed, drawing, wrap):
    """The stone with the carving `drawing` makes (texels, up and down): dirt in its hollows, its edges rubbed pale."""
    height = drawing()
    color, relief = marble(paint, veins, seed, height.shape)
    broad = gaussian_filter(height, 14, mode="wrap" if wrap else "nearest")
    low, high = np.clip((broad - height) / 12, 0, 1), np.clip((height - broad) / 16, 0, 1)
    color = color * (1 - .62 * low + .16 * high)[..., None]
    return grime(Skin(aged(color, relief + height, seed), relief + height, .3 - .15 * low), .14, seed)


def places(wide, tall):
    """(across from the middle, up from the foot) of every texel of a face `wide` by `tall` units."""
    y, x = np.mgrid[:int(tall * FINE), :int(wide * FINE)] + .5
    return x / FINE - wide / 2, tall - y / FINE


def ridges(lines, across, up, radius, period=None):
    """How near (1 to 0) each place is to any of the smooth `lines`, `radius` units wide, repeating every `period`."""
    points, gap = np.column_stack([across.ravel(), up.ravel()]), np.full(across.size, np.inf)
    for shift in (0,) if period is None else (-period, 0, period):
        for line in lines:
            path = spline(np.column_stack([np.array(line, float) + (shift, 0), np.zeros(len(line))]), steps=5)
            gap = np.minimum(gap, nearest(points, path[:, :2]))
    return np.sqrt(np.clip(1 - (gap / radius) ** 2, 0, 1)).reshape(across.shape)


def nearest(points, path):
    """The distance of each (n,2) point from a polyline."""
    out = np.full(len(points), np.inf)
    for start, end in zip(path, path[1:]):
        way = end - start
        share = np.clip((points - start) @ way / max(way @ way, 1e-9), 0, 1)
        out = np.minimum(out, np.linalg.norm(points - start - share[:, None] * way, axis=1))
    return out


def mirrored(lines):
    """`lines` and their mirror images."""
    return [*lines, *([(-x, y) for x, y in line] for line in lines)]


@lru_cache(None)
def wings():
    """The marble stone's carving (texels high): two leaves with ribs and curled stems under a small shell."""
    across, up = places(96, 24)
    outline = spline(np.array([(x, y, 0) for x, y in WING["rim"] + WING["curl"][1:4] + WING["keel"][::-1][1:]], float),
                     closed=True, steps=6)
    height = np.zeros(across.shape)
    for side in (1, -1):
        page = Image.new("L", across.shape[::-1])
        ImageDraw.Draw(page).polygon([((side * x + 48) * FINE, (24 - y) * FINE) for x, y, _ in outline], fill=1)
        height += 15 * (1 - np.exp(-distance_transform_edt(np.asarray(page)) / 16))
    ribs = ridges(mirrored([WING["rib one"], WING["rib two"]]), across, up, .7)
    height = height - 9 * ribs * (height > 0) + 16 * ridges(mirrored([WING["rim"], WING["keel"], WING["curl"]]), across, up, .75)
    return height + 18 * ridges(CENTER, across, up, .95) + framing(96, 24, 2.2)


@lru_cache(None)
def acanthus():
    """One repeat of the long stone's frieze (texels high): curling fronds with bead ends under a row of beads."""
    across, up = places(45, 24)
    lines = mirrored(FROND)
    height = 20 * ridges(lines, across, up, 1.35, 45) - 8 * ridges(lines, across, up, .35, 45)
    for x, y, size in BEADS:
        gap = np.hypot((across - x + 22.5) % 45 - 22.5, up - y)
        height = np.maximum(height, 26 * np.sqrt(np.clip(1 - (gap / size) ** 2, 0, 1)))
    return height


def framing(wide, tall, margin):
    """A shallow groove (texels) running round a face, `margin` units in from its edges."""
    across, up = places(wide, tall)
    inside = np.minimum(wide / 2 - np.abs(across), np.minimum(up, tall - up))
    return -10 * step(.5, .15, np.abs(inside - margin))


@lru_cache(None)
def lettered(text, font, wide, tall, up):
    """A face `wide` by 51 units with `text` cut into it, its capitals `tall` units high and its middle `up` units up."""
    page = Image.new("L", (wide * FINE, 51 * FINE))
    face = ImageFont.truetype(font, int(tall * FINE * 1.45))
    ImageDraw.Draw(page).text((page.width / 2, (51 - up) * FINE), text, font=face, fill=255, anchor="mm")
    depth = np.minimum(distance_transform_edt(np.asarray(page) > 128), 13)
    return -1.9 * gaussian_filter(depth, .8) + framing(wide, 51, 2.4)


def relief(model, skin, height, low, high, side, repeats=1):
    """A carved face on the plane y = `side`, over the x and z from `low` to `high`; what stands up of it is in relief."""
    (left, foot), (right, top) = low, high
    x, z = np.linspace(left, right, int((right - left) / 1.5) + 1), np.linspace(top, foot, int((top - foot) / 1.5) + 1)
    out = np.sign(side)
    u, v = (.5 - out * (x / (right - left))) * repeats, (top - z) / (top - foot)
    rows = np.minimum((v * height.shape[0]).astype(int), height.shape[0] - 1)
    lift = gaussian_filter(height, 5)[np.ix_(rows, (u * height.shape[1]).astype(int) % height.shape[1])] / FINE * .8
    lift = np.maximum(lift, 0)
    lift[[0, -1]], lift[:, [0, -1]] = 0, 0
    points = np.dstack(np.broadcast_arrays(x, side + out * lift, z[:, None]))
    model.add(skin, sheet(points, np.dstack(np.broadcast_arrays(u, v[:, None])), flip=side > 0))


def tomb(shell, stone, letters, frieze, repeats, sides):
    """A tomb on the source's measures: a molded base with a carved front, a lettered slab and a hipped cap."""
    model = Joiner(seed=2, vary=.03)
    low, high = shell.points.min(0), shell.points.max(0)
    long, ledge, eave = high[0], low[2] + 32, high[2] - 20
    model.lay(stone, box, (-long + 1.2, -14.6, low[2]), (long - 1.2, 14.6, ledge - 4), bevel=.8)
    model.lay(stone, box, (-long, -16, low[2]), (long, 16, low[2] + 10), bevel=.9)
    for wide, bottom, top in ((0, ledge - 4.4, ledge - 1.8), (-1.6, ledge - 2, ledge)):
        model.lay(stone, box, (-long - wide, -16 - wide, bottom), (long + wide, 16 + wide, top), bevel=.9)
    body, corners = long - 10, beam(1, 1, 0)[:-1:2]
    rings = [(body + 1.4, 9.4, ledge - .4), (body + 1.4, 9.4, ledge + .8), (body, 8, ledge + 2.4), (body, 8, eave - 2.4),
             (body + 1.6, 9.6, eave - .8), (body + 1.6, 9.6, eave + .8), (body, 8, eave + 1.6),
             (body - 17.4, 1.9, high[2] - .8), (body - 18.2, 1.2, high[2])]
    loops = [np.column_stack([corners * (wide, thick), np.full(4, z)]) for wide, thick, z in rings]
    model.lay(stone, lambda seed: loft(loops, seed, turned=True, crease=25))
    for side in sides:
        relief(model, f"{stone}_letters", letters(), (-body + .6, ledge + 2.6), (body - .6, eave - 2.6), 8.05 * side)
    for side in (1, -1):
        relief(model, f"{stone}_frieze", frieze(), (-long + 1.4, low[2] + 9.8), (long - 1.4, ledge - 4.2), 14.7 * side, repeats)
    return model


RIP = partial(lettered, "RIP", "timesbd.ttf", 76, 11, 32)
OLD = partial(lettered, INSCRIPTION, "timesbd.ttf", 160, 12, 29)
SKINS = {"gray": partial(plain, GRAY, .4, 11), "green": partial(plain, GREEN, .25, 12),
         "gray_letters": partial(carved, GRAY, .4, 13, RIP, False), "green_letters": partial(carved, GREEN, .25, 14, OLD, False),
         "gray_frieze": partial(carved, GRAY, .4, 15, wings, False), "green_frieze": partial(carved, GREEN, .25, 16, acanthus, True)}
MODELS = {"ncgrav02": partial(tomb, stone="gray", letters=RIP, frieze=wings, repeats=1, sides=(1, -1)),
          "ncgrav04": partial(tomb, stone="green", letters=OLD, frieze=acanthus, repeats=4, sides=(1,))}
FAMILY = Family("graves", MODELS, SKINS, dict.fromkeys(SKINS, Look(glossiness=35, specular=.6)), reach=30.0, shade=.7,
                thin=(.6, 1.2, 1.4, 1.4))

if __name__ == "__main__":
    run(FAMILY, __doc__)
