"""Aloe: a rosette of thick, toothed leaves, and what is left of it once its outer leaves are cut.

The game sells its leaves and its book on Hammerfell's flora names it as healing, but no plant of it stands anywhere.
See: docs/commentary/assets_redguard_visual_overhaul.md#scenery
"""
import numpy as np

from foliage import FIBER
from parts import sheet
from refine import unit
from scans import cut
from skins import Skin, blend, grid, grime, noise, step

#: Turn from one leaf to the next, and how many leaves each plant has.
GOLDEN, LEAVES = 2.39996, {"aloe01": 26, "aloe02": 19, "aloe03": 13}
#: Length of the longest leaf, its width and thickness at the foot as shares of that.
LONG, WIDE, THICK = 34.0, .19, .085
#: Points along a leaf and around it; around, the first five lie on its hollow top.
ALONG, AROUND = 7, 9
#: Teeth on each edge, and how long the longest is.
TEETH, TOOTH = 8, 1.5
#: Of a cut plant's outer leaves this share goes, leaving stumps this long.
CUT, STUMP = .55, .2


def ring(wide, thick):
    """(AROUND, 2) offsets (across, up) of a leaf's section: hollow above, round below, closed."""
    top = np.linspace(-1, 1, 5)
    under = np.linspace(0, np.pi, AROUND - 4)[1:]
    return np.concatenate([np.column_stack([top * wide, thick * (.55 * np.abs(top) ** 1.7 - .15)]),
                           np.column_stack([np.cos(under) * wide, .4 * thick * (1 - np.sin(under)) - thick * .85 * np.sin(under)])])


def leaf(model, turn, rise, size, stumped, tint):
    """One leaf going out at `turn`, `rise` radians up at its foot, `size` long; a cut one ends in a flat stump."""
    share = np.linspace(0, STUMP if stumped else 1, ALONG)
    out, up = np.array([np.cos(turn), np.sin(turn), 0]), np.array([0, 0, 1.0])
    side = np.array([-out[1], out[0], 0])
    slope = rise + .55 * share ** 1.5 - .25 * share
    steps = np.gradient(share) * size
    line = np.cumsum((np.cos(slope)[:, None] * out + np.sin(slope)[:, None] * up) * steps[:, None], 0) - up * 1.5 + out * 1.2
    over = -np.sin(slope)[:, None] * out + np.cos(slope)[:, None] * up
    taper = np.clip(1 - share ** 1.7, .03, 1) * (1 + .12 * np.sin(share * 3))
    section = np.array([ring(size * WIDE * wide, size * THICK * (.35 + .65 * wide)) for wide in taper])
    points = line[:, None] + section[..., :1] * side + section[..., 1:] * over[:, None]
    uv = np.dstack(np.broadcast_arrays(np.linspace(0, 1, AROUND)[None], (1 - share)[:, None]))
    rows = sheet(points, uv)
    outward = (rows[:, :3] - line.mean(0)) @ over.mean(0)
    model.add("aloe", sheet(points, uv, flip=(rows[:, 3:6] @ over.mean(0) * outward).sum() < 0), tint)
    if stumped:
        middle = points[-1].mean(0)
        fan = np.array([(middle, points[-1, i], points[-1, i + 1]) for i in range(AROUND - 1)]).reshape(-1, 3)
        way = unit(np.cos(slope[-1]) * out + np.sin(slope[-1]) * up)
        model.add("aloe", np.column_stack([fan, np.tile(way, (len(fan), 1)), np.tile((.5, .55), (len(fan), 1))]), (.95, 1.0, .72))
        return
    for edge, way in ((points[:, 0], -side), (points[:, 4], side)):
        teeth(model, edge, way, size, tint)


def teeth(model, edge, way, size, tint):
    """The pale teeth along one `edge` of a leaf, pointing `way` and a little toward the tip."""
    spots = np.linspace(.1, .86, TEETH) * (len(edge) - 1)
    low = spots.astype(int)
    feet = edge[low] + (edge[np.minimum(low + 1, len(edge) - 1)] - edge[low]) * (spots - low)[:, None]
    ahead = unit(edge[-1] - edge[0])
    long = TOOTH * size / LONG * np.linspace(1, .45, TEETH)[:, None]
    corners = np.stack([feet - ahead * long * .5, feet + way * long + ahead * long * .6, feet + ahead * long * .5], 1).reshape(-1, 3)
    up = np.tile((0, 0, 1.0), (len(corners), 1))
    for turned, normal in ((corners, up), (corners.reshape(-1, 3, 3)[:, ::-1].reshape(-1, 3), up)):
        model.add("aloe", np.column_stack([turned, normal, np.tile((.02, .02), (len(turned), 1))]), np.multiply(tint, 1.1))


def plant(model, name, cut_back=False):
    """Fill `model` with the plant `name`; `cut_back` as it stands after its outer leaves were taken."""
    count, rng = LEAVES[name], np.random.default_rng(len(name) + LEAVES[name])
    for i in range(count):
        inner = i / (count - 1)
        size = LONG * (count / 26) ** .4 * (1 - .5 * inner ** 1.6) * rng.uniform(.88, 1.08)
        leaf(model, i * GOLDEN + rng.uniform(-.12, .12), .22 + 1.05 * inner ** .8, size, cut_back and inner < CUT,
             .72 + .24 * (1 - inner) + rng.uniform(-.04, .04))
    return model


def sway(rows):
    """How far the wind moves corner `rows`: only a leaf's outer end, a little."""
    return .10 * step(12, 34, np.linalg.norm(rows[:, :3], axis=1))


def skin():
    """A gray-green, waxy leaf with pale flecks, red toward the dry tip; its first and last columns are the toothed edges."""
    size = (512, 256)
    u, v = grid(size)
    tone, relief = cut(FIBER, size, 5, tiling=True)
    patch, spots = noise(size, (5, 3), 4, 7), noise(size, (46, 20), 2, 9)
    color = blend(np.broadcast_to(np.array((.25, .37, .21)), (*size, 3)), (.42, .53, .34), np.clip(.45 + .3 * patch, 0, 1))
    color = blend(color, (.66, .72, .55), .55 * step(1.1, 1.7, spots) * step(.02, .3, v))
    color = blend(color, (.46, .25, .13), .85 * step(.24, .02, v + .05 * patch))
    color = blend(color, (.74, .70, .48), .7 * np.maximum(step(.05, .01, u), step(.05, .01, np.abs(u - .5))))
    return grime(Skin(color * (1 + (tone - 1) * .5), .6 * relief + 2 * patch, np.full(size, .42) + .05 * patch), .1, 3)
