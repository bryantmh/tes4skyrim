"""Build the woven things: the open, the lidded and the small basket, the grain sacks and the patterned carpet."""
from functools import partial
from pathlib import Path
import sys

import cv2
import numpy as np
from scipy.ndimage import gaussian_filter

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from joinery import cushion, moved, turned_about, turned_over
from overhaul_build import source_image
from parts import circle, lathe, sheet, sweep
from remodel import Family, Look, Model, run
from scans import LIFT, Stuff, aged, cut
from skins import Skin, grime, noise, rope_skin, source_pixels

REED = Stuff("Wood068", .6, relief=.8, contrast=1.3, gloss=.2, hue=.3)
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
    model.add("sacking", moved(turned_about(rows, rng.uniform(-3, 3)), (*rng.uniform(-1.4, 1.4, 2), height)), 1 + rng.uniform(-.08, .06))


def sacks(shell):
    """Five full sacks of grain, one on another."""
    model, low = Model(), shell.points[:, 2].min()
    for number in range(5):
        sack(model, low + 8 + 16.6 * number, 40 + number)
    return model


def leaning(shell):
    """Six full sacks stood on end in a row, each leaning back on the next."""
    model = Model()
    for number, y in enumerate((44, 28, 11, -5, -21, -36)):
        rng, one = np.random.default_rng(60 + number), Model()
        sack(one, 0, 60 + number)
        lean = np.interp(number, (0, 5), (78, 66)) + rng.uniform(-1.5, 1.5)
        rows = one.rows["sacking"][0]
        rows[:, :8] = moved(turned_about(rows[:, :8] * ((.98, 1, 1.0) + (1,) * 5), lean, 0), (rng.uniform(-3, 3) - 4 + 1.2 * number, y + 9, -2 - .8 * number))
        model.rows.setdefault("sacking", []).append(rows)
    return model


def burlap(size=1024):
    """Coarse sack cloth, dusty and creased, darker toward a hem whipped with twine."""
    y, x = np.mgrid[:size, :size] / size
    warp, weft = (at * 120 + .30 * noise((size, size), (14, 14), 4, seed) for at, seed in ((x, 31), (y, 32)))
    over = np.sin(np.pi * warp) * np.sin(np.pi * weft) > 0
    thread = np.where(over, np.abs(np.sin(np.pi * warp)), np.abs(np.sin(np.pi * weft))) ** .7
    slub = np.where(over, noise((size, size), (9, 120), 3, 33), noise((size, size), (120, 9), 3, 34))
    height = 4 * thread + .7 * slub
    side, end = np.minimum(x, 1 - x), np.minimum(y, 1 - y)
    rim, along = np.minimum(side, end), np.where(side < end, y, x)
    slant = np.abs(((along * 34 + rim * 26) % 1) - .5) * 2
    twine = np.clip(1.5 - 5 * slant, 0, 1) * (rim < .036) * (rim > .010)
    creases = noise((size, size), (6, 9), 4, 7, .55)
    dust = np.clip(noise((size, size), (5, 5), 5, 35, .6), -1, 1)[..., None]
    color = np.array((.70, .475, .30)) * (1 + dust * np.array((.06, .09, .12))) * (.62 + .46 * thread + .07 * slub + .10 * creases - .38 * np.exp(-rim / .03))[..., None]
    color = color * (1 - twine[..., None]) + np.array((.46, .35, .20)) * twine[..., None]
    return Skin(np.clip(color, 0, 1), height + 5 * creases + 7 * twine - 5 * np.exp(-((rim - .023) / .012) ** 2), np.full((size, size), .05, np.float32))


def knotted(stem, size=2048):
    """A knotted carpet: one quarter of the source's drawing mirrored about both its middles, set in a few wools, worn in patches."""
    pixels = source_pixels(source_image(stem))
    quarter = pixels[:pixels.shape[0] // 2, :pixels.shape[1] // 2]
    whole = np.concatenate([quarter, quarter[::-1]])
    whole = np.concatenate([whole, whole[:, ::-1]], 1).astype(np.float32)
    drawn = np.dstack([cv2.resize(gaussian_filter(whole[..., i], .55), (size, size), interpolation=cv2.INTER_CUBIC) for i in range(3)])
    wools = cv2.kmeans(whole.reshape(-1, 3), 9, None, (3, 60, .001), 4, cv2.KMEANS_PP_CENTERS)[2]
    near = np.stack([((drawn - wool) ** 2).sum(-1) for wool in wools], -1)
    share = np.exp(-(near - near.min(-1, keepdims=True)) / .0012)
    color = (share / share.sum(-1, keepdims=True)) @ wools
    down, across = np.mgrid[:size, :size] * np.pi / 5.0
    pile = np.abs(np.sin(down)) ** .5 * np.abs(np.sin(across / 1.6)) ** .5
    fade, light = noise((size, size), (40, 40), 4, 21), color.mean(-1)
    worn = .35 * np.clip(noise((size, size), (4, 6), 5, 22, .6) - .5, 0, 1)[..., None]
    color = color * (.72 + .36 * pile + .10 * fade)[..., None]
    color = color * (1 - worn) + color.mean(-1, keepdims=True) * np.array((1.12, 1.0, .85)) * worn
    return Skin(np.clip(color, 0, 1), 2.0 * pile + 5 * light / light.max(), np.full((size, size), .04, np.float32))


def rug(shell):
    """The carpet: thick wool lying a little uneven on the floor, its edge standing its own thickness high."""
    model, (x, y) = Model(), np.meshgrid(np.linspace(-1, 1, 33), np.linspace(-1, 1, 17), indexing="ij")
    ridge = .8 * np.exp(-((x * .9 + y * .35 - .55) / .07) ** 2) * (1 - y ** 2)
    lie = .9 + .35 * np.sin(5 * x + 2 * y) * np.sin(3 * y - 2 * x + 1) + ridge
    points = np.dstack([x * 127.4 + .5 * np.sin(7 * y) * x, y * 63.4 + .5 * np.sin(9 * x) * y, lie])
    uv = np.dstack([(x + 1) / 2, (1 - y) / 2])
    model.add("carpet", sheet(points, uv))
    for edge in (np.s_[:, 0], np.s_[::-1, -1], np.s_[-1, :], np.s_[0, ::-1]):
        line, spot = points[edge], uv[edge]
        model.add("carpet", sheet(np.stack([line * (1, 1, 0), line], 1), np.stack([spot, spot * .992 + .004], 1)), .7)
    return model


SKINS = {"reed": partial(wicker, (186, 128, 58), 12, 12, seed=1), "fine": partial(wicker, (158, 100, 38), 14, 16, seed=2),
         "twill": partial(wicker, (194, 146, 108), 16, 16, True, 3),
         "braid": partial(rope_skin, 256, 2, (.66, .46, .24), (.13, .075, .03), 4),
         "sacking": burlap, "carpet": partial(knotted, "99_3")}
LOOKS = dict.fromkeys(SKINS, Look(glossiness=25, specular=.35)) | dict.fromkeys(("sacking", "carpet"), Look(glossiness=8, specular=.06))
MODELS = {"basket01": partial(basket, outline=TALL, weave="reed", repeats=4, tile=48, floor=-17,
                              borders=((-28, 22.4, 1.4, 30), (28, 30.6, 1.7, 40))),
          "basket02": lidded,
          "avk_bskt": partial(basket, outline=LOW, weave="fine", repeats=3, tile=30, floor=3.5,
                              borders=((.7, 12, .9, 24), (19.4, 14.9, 1.15, 28))),
          "grainstk": sacks, "grainst1": leaning, "mkcarp1": rug}
FAMILY = Family("woven", MODELS, SKINS, LOOKS, reach=24.0, shade=.75, thin=(.7, 1.6, 1.0, 1.0))

if __name__ == "__main__":
    run(FAMILY, __doc__)
