"""Build the woven things: the open, the lidded and the small basket, and the five stacked grain sacks."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from joinery import cushion, moved, turned_about, turned_over
from parts import circle, lathe, sweep
from remodel import Family, Look, Model, run
from scans import LIFT, Stuff, aged, cut
from skins import Skin, grime, noise, rope_skin

REED = Stuff("Wood068", .6, relief=.8, contrast=1.3, gloss=.2, hue=.3)
#: The sack cloth Skyrim's own sacks are sewn of, whose painted seam runs round this part of its page.
SACKING = ("textures/clutter/containers/miscbag02.dds", "textures/clutter/containers/miscbag02_n.dds")
SEAM = np.array(((.075, .0), (.93, .865)))
#: The outlines of the baskets' walls, foot to rim, as (height, radius).
TALL = ((-29, 21.6), (-28.2, 22.6), (-18, 25.2), (-6, 28.2), (6, 30.2), (18, 31), (27.5, 31))
LIDDED = ((-30, 21.6), (-29.2, 22.6), (-18, 25.4), (-6, 28.4), (6, 30.3), (16, 30.8), (25.5, 30.4))
LOW = ((-.1, 11.2), (.5, 12.4), (2.6, 15.4), (5, 17.6), (9, 19.2), (12.8, 18.9), (16.4, 17.5), (19.2, 15.2))


def wicker(paint, rows, stakes, twill=False, seed=0, size=1024):
    """A page of `rows` reeds woven over and under `stakes`; or, for a `twill`, flat splints two over and two under,
    slanting back and forth."""
    y, x = np.mgrid[:size, :size] + .5
    down, across = y / size * rows, x / size * stakes
    row, stake, rng = np.floor(down).astype(int), np.floor(across).astype(int), np.random.default_rng(seed)
    if twill:
        way = np.where(stake // (stakes // 2) % 2, 1, -1)
        over = np.clip(1.6 * np.cos(np.pi / 2 * (across - .5 + way * row) + np.pi / 4), -1, 1)
    else:
        over = np.cos(np.pi * (across - .5 + row))
    reed = .55 * np.sqrt(np.clip(1 - (2 * (down - row) - 1) ** 2, 0, 1)) + .55 * over
    post = (.48 if twill else .27)
    round_post = np.sqrt(np.clip(1 - ((across - stake - .5) / post) ** 2, 0, 1))
    upright = np.where(round_post > 0, .55 * round_post - .35 * over, -1.2)
    top = reed >= upright
    grain, lift = cut(REED, (size, size), seed, tiling=True)
    shades = 1 + .13 * rng.uniform(-1, 1, (2, max(rows, stakes)))
    tone = np.where(top[..., None], grain * shades[0][row][..., None], grain.transpose(1, 0, 2) * shades[1][stake][..., None] * .93)
    height = np.maximum(reed, upright)
    depth = np.clip((height + .5) / 1.5, 0, 1)
    color = np.array(paint) / 255 * LIFT * tone * (.24 + .86 * depth ** .8)[..., None]
    relief = 150 / rows * height + np.where(top, lift, lift.T)
    color *= (1 + .08 * noise((size, size), (4, 4), 4, seed + 1))[..., None]
    return grime(Skin(aged(color, .4 * relief, seed), relief, np.full(depth.shape, .16)), .12, seed + 2)


def wall(outline, repeats, tile, sides=26, inward=False):
    """A basket's wall turned round z, its weave `repeats` times around and once every `tile` units up."""
    rows = lathe((0, 0, 0), (0, 0, 1), outline, sides, (repeats, tile))
    return turned_over(rows) if inward else rows


def disc(height, radius, dome, tile, sides=26, down=False):
    """A round of flat weave: a basket's floor, or the top of a lid rising by `dome` to its middle."""
    share = np.array((1, .72, .4, .0008))
    rows = lathe((0, 0, 0), (0, 0, 1), np.column_stack([height + dome * (1 - share ** 2), radius * share]), sides)
    rows[:, 6:] = rows[:, :2] / tile + .5
    return turned_over(rows) if down else rows


def braid(height, radius, thick, plaits):
    """A plaited border lying round a basket."""
    ring = circle(plaits * 2)
    turn = np.linspace(0, 2 * np.pi, len(ring))
    path = np.column_stack([ring * (radius + .22 * thick * np.sin(plaits * turn))[:, None], height + .18 * thick * np.cos(plaits * turn)])
    return sweep(path, thick * (1 + .12 * np.cos(plaits * turn)), 6, (1.0, 2 * np.pi * radius / plaits * 2), up=(0, 0, 1))


def basket(shell, outline, weave, repeats, tile, floor, borders):
    """An open basket: a double wall, a woven floor and plaited borders."""
    model = Model()
    inner = np.array(outline, float) - (0, 1.3)
    inner = inner[inner[:, 0] > floor]
    model.add(weave, wall(outline, repeats, tile))
    model.add(weave, wall(inner, repeats, tile, inward=True), .72)
    model.add(weave, disc(floor, np.interp(floor, *np.array(outline).T) - 1, 0, tile), .62)
    model.add(weave, disc(outline[0][0] + .3, outline[0][1], 0, tile, down=True), .6)
    for height, radius, thick, plaits in borders:
        model.add("braid", braid(height, radius, thick, plaits))
    return model


def lidded(shell):
    """The herringbone basket under its own lid, with a plaited rim, a domed top and a looped grip."""
    model = basket(shell, LIDDED, "twill", 4, 48, -28, ((-29.2, 22.2, 1.3, 30), (25.6, 30.4, 1.2, 36)))
    model.add("twill", wall(((26.4, 31.3), (26.5, 31.9), (29.2, 31.9), (30.4, 31.2)), 4, 48))
    model.add("twill", disc(30.4, 31.2, 2.2, 48))
    model.add("braid", braid(30.2, 31.2, 1.25, 36))
    turn = np.linspace(-.15, np.pi + .15, 11)
    model.add("braid", sweep(np.column_stack([6 * np.cos(turn), 0 * turn, 32.2 + 4.4 * np.sin(turn)]), .95, 7, (1.0, 9.0)))
    return model


def sack(model, height, seed):
    """One full sack lying flat at `height`, a little turned and out of line."""
    rng = np.random.default_rng(seed)
    rows = cushion((29.5, 46.5), 9.8, 8.4, seed)
    rows[:, 6:] = SEAM[0] + rows[:, 6:] * (SEAM[1] - SEAM[0])
    model.add("sacking", moved(turned_about(rows, rng.uniform(-3, 3)), (*rng.uniform(-1.4, 1.4, 2), height)), 1 + rng.uniform(-.08, .06))


def sacks(shell):
    """Five full sacks of grain, one on another."""
    model, low = Model(), shell.points[:, 2].min()
    for number in range(5):
        sack(model, low + 8 + 16.6 * number, 40 + number)
    return model


SKINS = {"reed": partial(wicker, (186, 128, 58), 12, 12, seed=1), "fine": partial(wicker, (158, 100, 38), 14, 16, seed=2),
         "twill": partial(wicker, (194, 146, 108), 16, 16, True, 3),
         "braid": partial(rope_skin, 256, 2, (.66, .46, .24), (.13, .075, .03), 4)}
LOOKS = {"sacking": Look(glossiness=30, specular=.3, files=SACKING)} | dict.fromkeys(SKINS, Look(glossiness=25, specular=.35))
MODELS = {"basket01": partial(basket, outline=TALL, weave="reed", repeats=4, tile=48, floor=-17,
                              borders=((-28, 22.4, 1.4, 30), (28, 30.6, 1.7, 40))),
          "basket02": lidded,
          "avk_bskt": partial(basket, outline=LOW, weave="fine", repeats=3, tile=30, floor=3.5,
                              borders=((.7, 12, .9, 24), (19.4, 14.9, 1.15, 28))),
          "grainstk": sacks}
FAMILY = Family("woven", MODELS, SKINS, LOOKS, reach=24.0, shade=.75, thin=(.7, 1.6, 1.0, 1.0))

if __name__ == "__main__":
    run(FAMILY, __doc__)
