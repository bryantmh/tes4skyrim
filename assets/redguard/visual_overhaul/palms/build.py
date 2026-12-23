"""Build the four palms: the source's trunk rounded and scarred, a feathered frond on every source frond."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent)]

from foliage import frond_rows, leaf_skin, leaves, stem_skin, trunk_path
from overhaul_build import source_image
from parts import lathe, resampled, sweep
from refine import crosses, unit
from remodel import Family, Look, Model, run
from skins import Skin, blend, grid, grime, noise, source_pixels, step, tint

FILL = ((32, .74, 1.35), (208, .62, 1.7))
DRY = ((58, .62), (190, .55))


def bark_skin():
    """The source's scaly bark: rows of worn leaf bases, each a fibrous lump with a pale, broken lip."""
    shape, rows, cols = (1024, 512), 8, 4
    pixels = source_pixels(source_image("351_6")).reshape(-1, 3)
    order = pixels.mean(1).argsort()
    dark, mid, pale = (pixels[order[int(a * len(order)):int(b * len(order))]].mean(0)
                       for a, b in ((0, .2), (.3, .8), (.93, 1)))
    u, v = grid(shape)
    bend = .07 * noise(shape, (rows, cols), 3, 1)
    first, second = (np.mod(u * cols + way * v * rows / 2 + bend, 1) for way in (1, -1))
    along, across = (first + 1 - second) / 2, first + second - 1
    edge = np.minimum(np.minimum(first, 1 - first), np.minimum(second, 1 - second)) * 2
    lump = step(0, .55, edge) * (.45 + .55 * along)
    lip = step(.62, .80, along) * step(.02, .14, edge) * step(.5, .1, np.abs(across))
    fiber = noise(shape, (8, 70), 4, 3, .7)
    color = blend(np.broadcast_to(dark * .8, (*shape, 3)), mid * 1.15, np.clip(lump * 1.2 + .12 * fiber, 0, 1))
    color = blend(color, pale * 1.05, np.clip(.75 * lip + .10 * fiber, 0, 1))
    skin = Skin(tint(color, 1 + .14 * fiber), 26 * lump + 8 * lip + 2.4 * fiber, .16 + .05 * fiber)
    return grime(skin, .2, 4, (.08, .09, .04))


def trunk(model, shell):
    """The source trunk as one smooth leaning column with ringed scars, a flared foot and a fibrous crown."""
    middles, radii = trunk_path(shell, "351_6")
    path = resampled(middles, 45)
    share = np.linspace(0, 1, 45)
    radius = np.interp(share, np.linspace(0, 1, len(radii)), radii) * .88
    radius = radius * (1 + .45 * np.exp(-share / .035) + .22 * np.exp(-(1 - share) / .05))
    radius *= 1 + .05 * np.where(np.arange(45) % 2, 1, -1) + .03 * np.sin(np.arange(45) * 1.9)
    model.add("bark", sweep(path, radius, 12, (1.0, 72.0)))
    way = path[-1] - path[-3]
    top = [(-2, radius[-1]), (4, radius[-1] * 1.25), (10, radius[-1] * 1.05), (16, radius[-1] * .5), (19, 0)]
    model.add("bark", lathe(path[-1], way, top, 10, (1.0, 40.0)))
    return path[-1]


def add_frond(model, leaf, count, tone, skin="leaflet", wide=1.2):
    """One frond with its stalk."""
    leaflets, stalk = frond_rows(leaf, count, wide=wide)
    model.add(skin, leaflets, tone)
    model.add("stalk", stalk, tone)


def palm(shell):
    """A whole palm: the source's fronds at full size, younger ones rising between them, a few dry ones hanging."""
    model = Model()
    crown = trunk(model, shell)
    upper = shell.on("351_10")
    upper = upper.pick(unit(crosses(upper.points, upper.faces))[:, 2] > 0)
    fronds = leaves(upper, lambda _: crown)
    for i, leaf in enumerate(fronds):
        add_frond(model, leaf, 24, .93 + .07 * np.sin(i * 2.1))
    for (turn, scale, rise), start in zip(FILL, (0, 1)):
        for leaf in fronds[start::2]:
            add_frond(model, leaf.moved(turn, scale, crown, rise), 15, 1.0)
    for (turn, scale), leaf in zip(DRY, fronds[2:]):
        hanging = leaf.moved(turn, scale, crown, .4)
        for part in (hanging.left, hanging.right, hanging.middle):
            part[:, 2] -= .9 * np.hypot(*(part[:, :2] - crown[:2]).T)
        add_frond(model, hanging, 13, .95, "leaflet_dry", .7)
    return model


def dry_skin():
    """A withered leaflet."""
    skin = leaf_skin("351_10", "blade", 5, 3, (512, 128))
    tone = skin.color.mean(-1, keepdims=True) / skin.color.mean()
    skin.color = np.array((.40, .29, .14)) * tone
    return skin


FAMILY = Family(
    "palm_remodel",
    {name: palm for name in ("palmtr01", "palmtr02", "palmtr03", "palmtr04")},
    {"bark": bark_skin, "leaflet": partial(leaf_skin, "351_10", "blade", 5, 2, (512, 128), 1.05),
     "leaflet_dry": dry_skin, "stalk": partial(stem_skin, (0x4a, 0x7a, 0x2c), 4)},
    {"bark": Look(glossiness=9, specular=.22), "leaflet": Look(True, 24, .4, 3.0), "leaflet_dry": Look(True, 9, .15, 3.0)},
    reach=45.0, shade=.6)

if __name__ == "__main__":
    run(FAMILY, __doc__)
