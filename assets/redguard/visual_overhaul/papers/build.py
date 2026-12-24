"""Build the cartographer's maps and map scroll, and the two open books."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from joinery import Joiner, loft, material
from parts import sheet, sweep
from remodel import Family, Look, run
from scans import Stuff
from skins import Skin, noise
from papers import charts, pages

LEATHER = Stuff("Leather026", .5, relief=1.3, contrast=.9, gloss=.34, hue=.25)


def edges(size=512, seed=5):
    """The cut edges of a book's leaves, lying along the texture."""
    lines = noise((size, size), (128, 2), 2, seed, .6)
    tone = np.clip(1 + .13 * lines + .08 * noise((size, size), (5, 5), 4, seed + 1), .5, 1.25)
    return Skin(np.clip(np.array((.60, .51, .36)) * tone[..., None], 0, 1), 1.6 * lines, np.full((size, size), .08, np.float32))


def rolled(size=1024):
    """The back of a rolled map."""
    color, height = charts.paper((size, size), 41, (.84, .72, .50))
    return Skin(np.clip(color, 0, 1), height, np.full((size, size), .08, np.float32))


def map_sheet(skin, seed, shell):
    """A map lying flat, its ends lifted, its corners curled and its edges worn uneven."""
    model, rng = Joiner(seed=seed), np.random.default_rng(seed)
    x, y = np.linspace(-1, 1, 21), np.linspace(-1, 1, 15)
    across, down = np.meshgrid(x, y)
    lift = -1 + 2.1 * np.abs(across) ** 5 + .5 * np.abs(down) ** 8 + .28 * np.sin(4 * across + seed) * np.sin(3 * down + 1) * (1 - across ** 4)
    for a, b in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
        lift += rng.uniform(.6, 2.0) * np.clip(1 - np.hypot((across - a) * 1.4, down - b) / .55, 0, 1) ** 2
    worn = [np.interp(np.linspace(0, 1, n), np.linspace(0, 1, 40), rng.uniform(-.5, .2, 40)) for n in (15, 15, 21, 21)]
    wide = 64 * across + np.outer(worn[0], x == -1) * -1 + np.outer(worn[1], x == 1)
    tall = 44 * down + np.outer(y == -1, worn[2]) * -1 + np.outer(y == 1, worn[3])
    uv = np.dstack([(across + 1) / 2, (1 - down) / 2])
    model.add(skin, facing_up(np.dstack([wide, tall, np.maximum(lift, -1)]), uv))
    return model


def scroll(shell):
    """A map rolled up tight and tied with a red cord."""
    model = Joiner(seed=3)
    turns = np.linspace(0, 2 * np.pi * 3.2, 58)
    out = 3.75 - 2.5 * turns / turns[-1] + .12 * np.sin(turns * 1.7)
    flat = np.column_stack([out * np.cos(turns), .84 * out * np.sin(turns)])
    along = np.r_[0, np.cumsum(np.linalg.norm(np.diff(flat, axis=0), axis=1))] / 90
    rows, uvs = [], []
    for y, share in ((-44, 0), (-40, .05), (40, .95), (44, 1)):
        slack = 1 + (.05 if abs(y) == 44 else 0)
        slip = .5 * np.sin(turns * 1.3 + y) * (abs(y) == 44)
        rows.append(np.column_stack([flat[:, 0] * slack, y + slip, flat[:, 1] * slack]))
        uvs.append(np.column_stack([np.full(len(along), share), along]))
    model.add("back", sheet(np.array(rows), np.array(uvs)))
    for shift in (-.75, .75):
        ring = np.linspace(0, 2 * np.pi, 17)
        model.add("cord", sweep(np.column_stack([4.3 * np.cos(ring), 2 + shift + .3 * np.sin(ring), 3.65 * np.sin(ring)]), .55, 5, (.1, 40.0)))
    for way in (-1, 1):
        t = np.linspace(0, 1, 8)
        model.add("cord", sweep(np.column_stack([1.0 + way * 3.4 * t, 2 + 5.5 * t * way, 3.9 - .9 * t ** 2 + 1.4 * np.sin(np.pi * t)]), .42, 5, (.1, 40.0)))
    return model


def open_book(leaves, boards, ends, place, spreads, shell):
    """An open book. `leaves` and `boards` are its section, (across, height) places from the left edge to the right; `ends` its top and foot.

    `place`(across, down, height) puts it in the model, and `spreads` are (skin, first place, last place, u there, u there).
    """
    model = Joiner(seed=6)
    top, foot = ends
    leaves, boards = np.array(leaves, float), np.array(boards, float)

    def put(section, down):
        """The section's places at `down`."""
        return place(section[:, 0], np.full(len(section), float(down)), section[:, 1])
    for skin, first, last, start, end in spreads:
        section = leaves[first:last + 1]
        share = np.interp(section[:, 0], section[[0, -1], 0], (start, end))
        downs = np.linspace(0, 1, 4)
        rows = np.array([put(section, top + (foot - top) * t) for t in downs])
        model.add(skin, facing_up(rows, np.dstack(np.broadcast_arrays(share[None], downs[:, None]))))
        lifted = section + np.column_stack([0 * share, .07 + .55 * np.abs(np.linspace(0, 1, len(section)) - (start == .5 or start > end)) ** 3])
        shrunk = np.array([put(lifted, top + (foot - top) * t) for t in (.004, .5, .996)])
        model.add(skin, facing_up(shrunk, np.dstack(np.broadcast_arrays(share[None], np.array((0, .5, 1))[:, None]))))
    inner = boards.copy()
    floor = np.column_stack([leaves[:, 0], np.interp(leaves[:, 0], inner[:, 0], inner[:, 1])])
    for down in (top, foot):
        rows = np.array([put(floor + (leaves - floor) * t, down) for t in (0, 1)])
        model.add("edges", outward(rows, np.dstack(np.broadcast_arrays(leaves[None, :, 0] / 40, np.array((0, .22))[:, None])), place(0, down, 0) - place(0, (top + foot) / 2, 0)))
    for side in (0, -1):
        rows = np.array([[place(at[side, 0], down, at[side, 1]) for down in np.linspace(top, foot, 4)] for at in (floor, leaves)])
        model.add("edges", outward(rows, np.dstack(np.broadcast_arrays(np.linspace(0, .8, 4)[None], np.array((0, .22))[:, None])), place(leaves[side, 0], 0, 0) - place(0, 0, 0)))
    cover(model, inner, top, foot, place)
    return model


def cover(model, section, top, foot, place):
    """The two leather boards and the spine under the leaves, 1.1 thick, standing out all round."""
    out = np.sign(foot - top) * 1.6
    shifted = section - (0, 1.1)
    loops = []
    for down, ease in ((top - out, .35), (top - out + .35 * np.sign(out), 0), (foot + out - .35 * np.sign(out), 0), (foot + out, .35)):
        ring = np.vstack([section - (0, ease), (shifted + (0, ease))[::-1]])
        loops.append(place(ring[:, 0], np.full(len(ring), float(down)), ring[:, 1]))
    model.add("leather", loft(np.array(loops), 5, crease=40.0, tile=40.0))


def facing_up(rows, uv):
    """A sheet turned to face up."""
    return outward(rows, uv, np.array((0, 0, 1.0)))


def outward(rows, uv, way):
    """A sheet turned to face `way`."""
    out = sheet(rows, uv)
    return out if (out[:, 3:6] @ way).sum() > 0 else sheet(rows, uv, flip=True)


def lying(across, down, height):
    """The herbal's place: read from +y, its left page toward +x."""
    return np.stack(np.broadcast_arrays(-np.asarray(across, float), down, height), -1)


def facing(across, down, height):
    """The spell book's place: read from +x, its left page toward -y."""
    return np.stack(np.broadcast_arrays(down, across, height), -1)


HERBAL_LEAVES = ((-32.3, -2.6), (-30.4, .1), (-27.4, 1.9), (-22, 3.2), (-15.4, 3.7), (-9, 3.4), (-4, 2.4), (-1.2, 1.2), (0, .3), (1.2, 1.2), (4, 2.4), (9, 3.4),
                 (15.4, 3.7), (22, 3.2), (27.4, 1.9), (30.4, .1), (32.3, -2.6))
HERBAL_BOARDS = ((-34.5, -2.7), (-1.5, -2.7), (1.5, -2.7), (34.5, -2.7))
SPELL_LEAVES = ((-21.4, 7.9), (-19, 7.6), (-14, 6.1), (-8, 3.9), (-3.4, 1.6), (-1, -.1), (0, -1.2), (1, -.1), (3.4, 1.6), (8, 3.7), (14, 5.7), (19, 7.0), (21.4, 7.2))
SPELL_BOARDS = ((-24.6, 3.0), (-1.6, -6.4), (1.6, -6.4), (24.6, 3.0))
MODELS = {"cg_map": partial(map_sheet, "summurset", 1), "cg_map1": partial(map_sheet, "hammerfell", 2), "cg_map2": partial(map_sheet, "isles", 5), "cg_roll": scroll,
          "opnbook": partial(open_book, HERBAL_LEAVES, HERBAL_BOARDS, (-16, 16), lying, (("herbal", 0, 8, 0, 1), ("root", 8, 16, 0, 1))),
          "mg_book": partial(open_book, SPELL_LEAVES, SPELL_BOARDS, (-20, 26), facing, (("grimoire", 0, 6, 0, .5), ("grimoire", 6, 12, .5, 1)))}
SKINS = {"summurset": partial(charts.chart, charts.SUMMURSET), "hammerfell": partial(charts.chart, charts.HAMMERFELL), "isles": partial(charts.isles, "61_12"), "back": rolled,
         "herbal": pages.herbal, "root": pages.dragons_tongue, "grimoire": pages.grimoire, "edges": edges,
         "leather": partial(material, LEATHER, (84, 22, 14), 4, dirt=.4),
         "cord": partial(material, Stuff("Fabric030", .5, relief=1.2, contrast=.8, gloss=.1), (96, 22, 18), 5, 256)}
FAMILY = Family("papers", MODELS, SKINS, {**{skin: Look(True, glossiness=10, specular=.12) for skin in SKINS}, "leather": Look(True, glossiness=30, specular=.5)},
                reach=8.0, shade=.55, thin=.3)

if __name__ == "__main__":
    run(FAMILY, __doc__)
