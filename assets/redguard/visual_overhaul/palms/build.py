"""Build the four palms: the source's trunk rounded and scarred, a feathered frond on every source frond."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent)]

from foliage import blade_skin, frond_rows, greens, leaves, stem_skin, trunk_path
from overhaul_build import source_image
from parts import lathe, resampled, sweep
from refine import crosses, unit
from remodel import Family, Look, Model, run
from scans import Stuff, cut
from skins import Skin, blend, grid, grime, noise, source_pixels, step

#: Cracked bark for the leaf bases.
BARK = Stuff("Bark012", .8, relief=2.2, contrast=1.15, hue=.35)
#: The source's flat stalk color.
STALK = np.array((0x4a, 0x7a, 0x2c)) / 255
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
    bend = .07 * noise(shape, (rows, cols), 3, 1) + .02 * noise(shape, (40, 30), 3, 2)
    first, second = (np.mod(u * cols + way * v * rows / 2 + bend, 1) for way in (1, -1))
    along, across = (first + 1 - second) / 2, first + second - 1
    edge = np.minimum(np.minimum(first, 1 - first), np.minimum(second, 1 - second)) * 2
    lump = step(0, .55, edge) * (.45 + .55 * along)
    lip = step(.62, .80, along) * step(.02, .14, edge) * step(.5, .1, np.abs(across))
    tone, relief = cut(BARK, shape, 3, tiling=True)
    frayed = np.clip(lip * (.75 + .28 * relief), 0, 1)
    color = blend(np.broadcast_to(dark * .8, (*shape, 3)), mid * 1.1, np.clip(lump * 1.15 + .06 * relief, 0, 1))
    color = blend(color, pale * .95, .55 * frayed) * tone
    skin = Skin(color, 24 * lump + 6 * frayed + relief, .14 + .02 * relief)
    return grime(skin, .3, 4, (.08, .09, .04))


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
    stalk[:, 3:6] = leaf.way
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


def wind(rows):
    """How far the fronds sway: nothing at the crown, more and more toward their tips."""
    crown = rows["bark"][rows["bark"][:, 2].argmax(), :3]
    away = {skin: np.linalg.norm(part[:, :3] - crown, axis=1) for skin, part in rows.items() if skin != "bark"}
    longest = max(part.max() for part in away.values())
    return {skin: np.clip((part / longest - .08) / .92, 0, 1) ** 1.4 for skin, part in away.items()}


def leaflet_skin(withered=0.0):
    """A leaflet in the source frond's greens, brought toward its stalk's; or one withered to straw."""
    dark, bright = (.45 * green + .55 * STALK * green.mean() / STALK.mean() for green in greens("351_10", .42))
    return blade_skin(dark, bright, 2, withered=withered)


FAMILY = Family(
    "palm_remodel",
    {name: palm for name in ("palmtr01", "palmtr02", "palmtr03", "palmtr04")},
    {"bark": bark_skin, "leaflet": leaflet_skin, "leaflet_dry": partial(leaflet_skin, 1.0), "stalk": partial(stem_skin, STALK * 255, 4, .35)},
    {"bark": Look(glossiness=9, specular=.22), "leaflet": Look(True, 24, .4, 3.0), "leaflet_dry": Look(True, 9, .15, 3.0)},
    reach=45.0, shade=.6, wind=wind)

if __name__ == "__main__":
    run(FAMILY, __doc__)
