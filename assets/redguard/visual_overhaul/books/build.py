"""Build the rows of books on the shelves, bound one by one: rounded spines, raised bands, gilt lines and titles, cut pages."""
from functools import partial
from pathlib import Path
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter, gaussian_filter1d

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from joinery import Joiner, loft, material
from parts import beam, sheet, sweep
from remodel import Family, Look, run
from scans import Stuff
from skins import Skin, noise

LEATHER = Stuff("Leather026", .5, relief=1.3, contrast=.9, gloss=.34, hue=.25)
#: Each binding's leather color, drawn from the source's page of spines.
BINDINGS = {"brown": (70, 42, 30), "red": (76, 26, 14), "green": (22, 33, 28), "maroon": (54, 27, 21), "crimson": (62, 21, 17),
            "blue": (21, 26, 33)}
DIRT = .5
#: The titles stamped in gold, a strip of the `titles` page each: the binding they lie on, and the words.
TITLES = (("red", "REDGUARDS:  THEIR  HISTORY"), ("blue", "STROS  M'KAI"), ("red", "REDGUARDS|THEIR HISTORY & THEIR HEROES"),
          ("green", "HAMMERFELL"))
GOLD = np.array((.60, .42, .17))
#: The page of spines: (width in texels, binding, height of its raised bands as shares of the spine, title strip or None).
SPINES = ((10, "brown", (.12, .5, .9), None), (9, "red", (.08, .92), None), (9, "green", (.70, .84), None), (10, "maroon", (.1, .36, .64, .9), None),
          (9, "crimson", (.2, .5, .8), None), (7, "blue", (.16, .30), 1), (10, "red", (.07, .93), 0))
FINE = 1024


def paper(seed=5):
    """The cut edges of the pages: hundreds of leaves lying along the texture, yellowed and thumbed."""
    rng = np.random.default_rng(seed)
    leaf = gaussian_filter1d(rng.normal(size=FINE), .9, mode="wrap")
    broad = gaussian_filter1d(rng.normal(size=FINE), 7, mode="wrap")
    lines = (leaf / leaf.std() * .6 + broad / broad.std() * .5)[:, None] + .35 * noise((FINE, FINE), (64, 4), 3, seed)
    stain = noise((FINE, FINE), (5, 5), 4, seed + 1)
    tone = np.clip(1 + .085 * lines + .07 * stain, .5, 1.25)
    color = np.array((.56, .48, .35)) * tone[..., None] ** np.array((1.0, 1.15, 1.5))
    return Skin(np.clip(color, 0, 1), (1.6 * lines).astype(np.float32), np.full((FINE, FINE), .08, np.float32))


def stamped():
    """The page of titles: four strips of leather with a ruled border and lettering in worn gold leaf."""
    tall, parts = FINE // len(TITLES), []
    ink = Image.new("L", (FINE, FINE))
    draw = ImageDraw.Draw(ink)
    for number, (binding, words) in enumerate(TITLES):
        parts.append(material(LEATHER, BINDINGS[binding], number + 1, dirt=DIRT))
        top, lines = number * tall, words.split("|")
        for inset, wide in ((10, 5), (22, 2)):
            draw.rectangle((inset, top + inset, FINE - inset, top + tall - inset), outline=255, width=wide)
        for at, line in enumerate(lines):
            size = 120
            while ImageFont.truetype("timesbd.ttf", size).getlength(line) > .88 * FINE or size > (1.0 if len(lines) == 1 else .75) * tall / len(lines):
                size -= 2
            draw.text((FINE / 2, top + tall * (at + (.5 if len(lines) == 1 else .55 - .1 * at)) / len(lines)), line, font=ImageFont.truetype("timesbd.ttf", size), fill=255, anchor="mm")
    skin = Skin(*(np.concatenate([getattr(part, what)[:tall] for part in parts]) for what in ("color", "height", "gloss")))
    worn = np.clip(.95 + .55 * noise((FINE, FINE), (18, 18), 4, 8), .25, 1)
    leaf = gaussian_filter(np.asarray(ink, np.float32) / 255, .8) * worn
    skin.color = skin.color * (1 - leaf[..., None]) + GOLD * leaf[..., None] * (1 + .15 * noise((FINE, FINE), (40, 40), 3, 9))[..., None]
    skin.height = skin.height - 3.0 * gaussian_filter(np.asarray(ink, np.float32) / 255, 1.5)
    skin.gloss = np.maximum(skin.gloss, .8 * leaf).astype(np.float32)
    return skin


SKINS = {**{name: partial(material, LEATHER, paint, seed, dirt=DIRT) for seed, (name, paint) in enumerate(BINDINGS.items())},
         "gold": partial(material, Stuff("Metal022", .5, relief=.6, contrast=.5, gloss=.75, hue=.3), (122, 86, 36), 7, 256), "paper": paper, "titles": stamped}


def spine(low, high, front, rise, out=0.0, count=7):
    """Places (x, y) round the rounded back of a book from x `low` to `high`, `rise` deep, standing `out` off it."""
    turn = np.linspace(-np.pi / 2, np.pi / 2, count)
    middle, half = (low + high) / 2, (high - low) / 2
    return np.column_stack([middle + (half + out) * np.sin(turn), front + rise - (rise + out) * np.cos(turn)])


def wrapped(places, z):
    """The (x, y) `places` at height `z`."""
    return np.column_stack([places, np.full(len(places), z)])


def book(model, low, high, front, back, floor, top, binding, bands, title=None, cover=None):
    """One book standing between x `low` and `high`, its spine at y = `front`, with `bands` at shares of its height."""
    wide, thick = high - low, .42
    rise = min(.32 * wide, 2.0)
    joint = front + rise
    shade, tall = 1 + model.rng.uniform(-.14, .14), top - floor
    outer = [(low, back), (low, joint + 1.5), (low + .3, joint + .7), *spine(low, high, front, rise), (high - .3, joint + .7), (high, joint + 1.5), (high, back)]
    inner = [(high - thick, back), (high - thick, joint + .5), (low + thick, joint + .5), (low + thick, back)]
    model.count += 1
    model.add(binding, loft([wrapped(np.array(outer + inner), z) for z in (floor, top)], model.count, crease=50.0, tile=40.0), shade)
    left, right, end = low + thick - .05, high - thick + .05, back - .55
    leaves = np.array([(left, joint + .4), (right, joint + .4), (right, end), ((left + right) / 2, end - .06 * wide), (left, end)])
    model.add("paper", loft([wrapped(leaves, z) for z in (floor + .45, top - .5)], model.count, crease=30.0, tile=17.0), 1 + model.rng.uniform(-.16, .08))
    for share in bands:
        z = floor + share * tall
        model.add(binding, sweep(wrapped(spine(low, high, front, rise, .1), z), 1.0, beam(.5, .42, .2), (.1, 40.0), (0, 0, 1)), shade * .94)
        for side in (-1.0, 1.0):
            gilt(model, spine(low, high, front, rise, .05), z + side, .17)
    if title is not None:
        ends = floor + tall * np.array((bands[-1] if bands[-1] < .5 else bands[0], .95 if bands[-1] < .5 else bands[-1])) + (1.5, -1.5)
        stamp(model, wrapped(spine(low, high, front, rise, .06), 0)[1:-1], ends, title, shade)
    if cover is not None:
        side, across = np.array([(high + .05, y, 0) for y in (front + rise + 2.6, back - 1.2)]), floor + tall * np.array((.52, .82))
        lines = np.array([[(x, y, z) for x, y, _ in side] for z in across[::-1]])
        model.add("titles", sheet(lines, strip(np.linspace(0, 1, 2)[None], np.array((0, 1))[:, None], cover)), shade)


def strip(u, v, number):
    """The uvs of title strip `number` at shares `u` along and `v` down it."""
    u, v = np.broadcast_arrays(u, (number + v) / len(TITLES))
    return np.dstack([u, v])


def gilt(model, places, z, half):
    """A line of gold leaf round a spine."""
    rows = np.array([wrapped(places, z + half), wrapped(places, z - half)])
    model.add("gold", sheet(rows, np.dstack(np.broadcast_arrays(np.linspace(0, .3, len(places))[None], np.array((0, .02))[:, None]))))


def stamp(model, places, ends, number, shade):
    """Title strip `number` running down a spine between the heights `ends`."""
    rows = np.array([places + (0, 0, z) for z in ends[::-1]])
    around = np.linspace(1, 0, len(places))[None]
    model.add("titles", sheet(rows, strip(np.array((0, 1))[:, None], around, number)), shade)


def row(model, low, high, front, back, floor, top, spines, cover=None):
    """Books filling x `low` to `high` with `spines`, no two quite of a height; the last shows title `cover` on its side."""
    edges = low + np.r_[0, np.cumsum([one[0] for one in spines])] / sum(one[0] for one in spines) * (high - low)
    for number, (left, right, (_, binding, bands, title)) in enumerate(zip(edges, edges[1:], spines)):
        last = number in (0, len(spines) - 1)
        lower, near, short = model.rng.uniform(0, (.05, .8, .9) if last else (2.4, 1.0, 1.6))
        book(model, left + .04, right - .04, front + near, back - short, floor, top - lower, binding, bands, title, cover if number == len(spines) - 1 else None)


BROWN, RED, GREEN, MAROON, CRIMSON, BLUE, HISTORY = SPINES


def four(shell):
    """Four books side by side."""
    model = Joiner(seed=1)
    row(model, -12, 12, -16, 16, -16, 16, (MAROON, GREEN, RED, BROWN))
    return model


def fallen(shell):
    """One green book lying with its spine down."""
    model = Joiner(seed=2)
    book(model, -4, 4, -12, 12, -16, 16, "green", (.12, .3), 3)
    for part in (rows for each in model.rows.values() for rows in each):
        for first in (0, 3):
            part[:, first + 1], part[:, first + 2] = -part[:, first + 2].copy(), part[:, first + 1].copy()
    return model


def three(shell):
    """Three tall books and a small green one."""
    model = Joiner(seed=3)
    book(model, -14, -6.05, -8, 16, -16, 11, "green", (.72, .86))
    row(model, -6, 14, -16, 16, -16, 16, (RED, GREEN, MAROON))
    return model


def mixed(shell):
    """A small brown book, a tall green one drawn forward, and a row of seven."""
    model = Joiner(seed=4)
    book(model, -28, -20.05, -8, 16, -16, 8, "brown", (.1, .5, .9))
    book(model, -20, -12.05, -16, 16, -16, 16, "green", (.1, .9), 3)
    row(model, -12, 28, -8, 16, -16, 12, SPINES, 2)
    return model


def long_row(shell):
    """Fourteen books, the last with its title on the side."""
    model = Joiner(seed=5)
    row(model, -52, 52, -16, 16, -16, 16, SPINES * 2, 2)
    return model


FAMILY = Family("books", {"books01": four, "books02": fallen, "books03": three, "books04": mixed, "books05": long_row}, SKINS,
                {**dict.fromkeys(BINDINGS, Look(True, glossiness=30, specular=.5)), "titles": Look(True, glossiness=45, specular=.8),
                 "gold": Look(True, glossiness=50, specular=1.0, mirror=.25), "paper": Look(True, glossiness=10, specular=.15)}, reach=8.0, shade=.6)

if __name__ == "__main__":
    run(FAMILY, __doc__)
