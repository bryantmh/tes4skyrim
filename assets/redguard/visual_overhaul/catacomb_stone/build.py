"""Build the catacombs' stone seats, bowls set in the wall under a round-worn back, and the marble pillars that bear torches."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from joinery import Joiner, loft, material, patchy
from parts import sheet, sweep
from refine import unit
from relief import evened
from remodel import Family, Look, run
from scans import Stuff, surface
from skins import noise, step

MARBLE = Stuff("Marble012", .6, relief=.7, contrast=.7, gloss=.4, hue=.2)
GRANITE = Stuff("Granite001A", .5, relief=1.6, contrast=.9, gloss=.2, hue=.2)
ROCK = Stuff("Rock030", .4, relief=2.8, contrast=1.1, gloss=.1, hue=.25)
#: One turn of the seat's key pattern, as (along, down) shares of its width and of the band.
KEY = ((0, .94), (0, .06), (.86, .06), (.86, .72), (.36, .72), (.36, .40), (.60, .40))


def bowl(turn, low, out=0.0):
    """Places on the seat's bowl: `turn` -1..1 across, `low` 0 rim..1 foot, `out` off it."""
    side, down = np.pi / 2 * np.asarray(turn, float), np.pi / 2 * np.asarray(low, float)
    way = np.stack(np.broadcast_arrays(np.cos(down) * np.cos(side), np.cos(down) * np.sin(side), -np.sin(down)), -1)
    return way * (72, 64, 64) + unit(way / (72, 64, 64)) * np.asarray(out, float)[..., None] + (-36, 0, -16)


def dish(across, along):
    """How far the stone is worn, 0..1, at shares of the worn round."""
    return np.clip(1 - np.hypot(across, along) ** 2, 0, 1) ** .6


def worn_stone(model, rows, worn):
    """Add `rows` of gray stone, darkened by hands and clothes as far as they are `worn`."""
    model.add("gray", rows, 1 - .46 * step(0, .45, worn))


def key_band(model):
    """The black band round the seat with the cream key standing in it, between cream and clay rims."""
    for first, last, skin, high in ((.31, .345, "clay", 1.0), (.345, .375, "cream", 1.4), (.625, .655, "cream", 1.4), (.655, .69, "clay", 1.0)):
        a, b = np.meshgrid(np.linspace(-1, 1, 49), np.linspace(first, last, 5))
        model.add(skin, sheet(bowl(a, b, np.array((-1.5, high, high + .2, high, -1.5))[:, None] * np.ones_like(a)), np.dstack([a * 3, b * 1.5])))
    a, b = np.meshgrid(np.linspace(-1, 1, 49), np.linspace(.37, .63, 6))
    model.add("black", sheet(bowl(a, b, np.full(a.shape, -.9)), np.dstack([a * 2, b * 2])))
    key, wide = np.array(KEY), 2 / 14
    for i in range(14):
        line = np.vstack([np.linspace(p, q, 5)[:-1] for p, q in zip(key, key[1:])] + [key[-1:]])
        at, down = -1 + wide * (i + .06 + .92 * line[:, 0]), .385 + .23 * line[:, 1]
        middle, off = bowl(at, down, np.zeros(len(at))), bowl(at, down, np.ones(len(at)))
        model.add("cream", sweep(middle, 1.0, np.array(((-1.25, -1.2), (1.25, -1.2), (1.1, .5), (-1.1, .5), (-1.25, -1.2))), (.1, 40.0), up=(off - middle).mean(0)))


def seat(shell):
    """The seat: a quarter round of stone with a key pattern round it, worn hollow, and its canted back."""
    model = Joiner(seed=4, vary=.02)
    turn, low = np.meshgrid(np.linspace(-1, 1, 49), np.r_[0, .012, np.linspace(.05, .98, 25)])
    band = (low > .335) & (low < .665)
    model.add("gray", sheet(bowl(turn, low, np.where(low < .01, -1.2, np.where(band, -1.3, 0))), np.dstack([turn * 1.4, low * 1.4])))
    key_band(model)
    share, turn = np.meshgrid(np.linspace(0, 1, 25), np.linspace(-1, 1, 49), indexing="ij")
    rim = bowl(turn, np.zeros_like(turn), np.full(turn.shape, -1.2))
    top = np.array((-36, 0, -16)) + (rim - (-36, 0, -16)) * share[..., None]
    top[..., 2] = -16 - 3.2 * dish((top[..., 0] - 2) / 32, top[..., 1] / 49)
    rows = sheet(top, top[..., :2] / 48)
    rows = rows if rows[:, 5].mean() > 0 else sheet(top[:, ::-1], top[:, ::-1, :2] / 48)
    worn_stone(model, rows, dish((rows[:, 0] - 2) / 32, rows[:, 1] / 49))
    back(model)
    return model


def back(model):
    """The seat's back: a slab with cut corners, leaning out at its top, its front worn round."""
    high = np.r_[-16.5, -10, np.linspace(-4, 74, 30), 77.5, 80, 80.3]
    half = np.interp(high, (-16, 15, 17, 59, 61, 80), (16.5, 47, 48, 48, 47, 17))
    front = np.interp(high, (-16, 14, 54, 58, 74, 77, 80), (-28, -27.6, -24.4, -23, -6, -5, -15))
    share, loops = np.r_[-1, np.linspace(-.965, .965, 25), 1], []
    for i, (z, wide, x) in enumerate(zip(high, half, front)):
        size = .985 if i == len(high) - 1 else 1
        y = share * wide * size
        face = np.column_stack([x - 1.6 * (np.abs(share) == 1) - 2.2 * dish(y / 43, (z - 30) / 41), y, np.full(27, z)])
        loops.append(np.vstack([face, [(-36.5, wide * size, z), (-36.5, -wide * size, z)]]))
    rows = loft(np.array(loops), 3, crease=42.0, tile=48.0)
    worn_stone(model, rows, np.where(rows[:, 3] > .3, dish(rows[:, 1] / 43, (rows[:, 2] - 30) / 41), 0))


def three_sided(out, z):
    """The pillar's outline at height `z`, standing `out` from its shaft."""
    x, edge, cut = 2 - out, 192 + out, 2.4
    slant = np.linspace((126, edge), (x + cut * 1.2, 64 + cut), 5)
    half = [*slant, (x, 64 - cut), (x, 21)]
    return [(p, q, z) for p, q in half] + [(p, -q, z) for p, q in half[::-1]]


def ground(model):
    """The rough floor the pillar stands on."""
    wave = noise((128, 128), (5, 5), 4, 3)
    x, y = np.meshgrid(np.linspace(-126, 126, 17), np.linspace(-320, 320, 33), indexing="ij")
    rough = wave[(x / 6).astype(int) % 128, (y / 6).astype(int) % 128]
    inside = (np.abs(x) < 125) & (np.abs(y) < 319)
    model.add("floor", sheet(np.dstack([x, y, -512 + np.where(inside, 1.6 * rough - 1.4, 0)]), np.dstack([y / 160, x / 160])))
    for low, high in (((-126, -320), (-126, 320)), ((-126, 320), (126, 320)), ((126, -320), (-126, -320))):
        line = np.linspace(low, high, 9)
        side = np.stack([np.column_stack([line, np.full(9, z)]) for z in (-571, -512)])
        model.add("floor", sheet(side, np.dstack(np.broadcast_arrays(np.linspace(0, 4, 9)[None], np.array((.4, 0))[:, None]))))


def pillar(shell):
    """The pillar: three sides of dark marble between a curved foot and head of a lighter one."""
    model = Joiner(seed=5, vary=.03)
    foot = ((-516, 63), (-514, 64), (-500, 64), (-498, 60), (-489, 41), (-478, 25), (-464, 13), (-455, 9), (-453, 5), (-448, 4), (-446, 0))
    shaft = tuple((z, 0) for z in np.linspace(-446, 510, 20))
    head = ((510, 0), (512, 4), (517, 5), (519, 9), (528, 14), (540, 26), (549, 42), (555, 59), (557, 64), (567, 64), (568, 62))
    for skin, line in (("light", foot), ("brown", shaft), ("light", head)):
        model.lay(skin, loft, [three_sided(out, z) for z, out in line], crease=40.0, tile=230.0, caps=(False, line is head))
    ground(model)
    return evened(model, 90.0)


SKINS = {"gray": partial(patchy, GRANITE, (120, 117, 112), (((96, 84, 66), .2, .4),), 1, 1024, .25, (5, 5), 1.6), "cream": partial(material, GRANITE, (158, 146, 128), 3, 256),
         "clay": partial(material, GRANITE, (116, 62, 34), 4, 256), "black": partial(material, GRANITE, (30, 24, 22), 5, 256), "brown": partial(surface, "214_4", MARBLE, blur=.8), "light": partial(surface, "214_5", MARBLE, blur=.8),
         "floor": partial(surface, "214_6", ROCK, blur=1.6)}
LOOKS = {**dict.fromkeys(SKINS, Look(glossiness=22, specular=.25)), **dict.fromkeys(("brown", "light"), Look(glossiness=60, specular=.6)), "floor": Look(glossiness=12, specular=.12)}
FAMILY = Family("catacomb_stone", {"cc#80a": seat, "cc#80pil": pillar}, SKINS, LOOKS, reach=30.0, shade=.6, thin=(.4, .8, 1.6, 1.8))

if __name__ == "__main__":
    run(FAMILY, __doc__)
