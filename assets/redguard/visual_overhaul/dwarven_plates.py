"""Dwarven plate work: beveled plates, mitered panels, slotted vents, riveted walls and red glass on the flats of a source mesh."""
import numpy as np

from joinery import loft, rivet
from parts import sweep
from refine import unit
from scans import Stuff
from skins import Skin, blend, noise, step

BRONZE = Stuff("Metal017", .5, relief=1.6, contrast=1.35, gloss=.55, hue=.35)


def shrunk(corners, by):
    """The flat convex outline `corners` ((n,3)) moved in by `by` units on every side."""
    corners = np.asarray(corners, float)
    after = np.roll(corners, -1, 0)
    ways = unit(after - corners)
    middle = corners.mean(0)
    look = unit(np.cross(corners[1] - corners[0], corners[2] - corners[1]))
    inward = np.cross(look, ways)
    inward *= np.sign((inward * (middle - corners)).sum())
    before = np.roll(inward, 1, 0)
    return corners + by * (inward + before) / (1 + (inward * before).sum(1))[:, None]


def outward(corners, center):
    """The way the outline `corners` looks, away from `center`."""
    corners = np.asarray(corners, float)
    look = unit(np.cross(corners[1] - corners[0], corners[2] - corners[1]))
    return look * np.sign(look @ (corners.mean(0) - center))


def plate(model, skin, corners, way, high, bevel=.7, low=0.0, tint=1.0):
    """A flat plate with beveled edges on the outline `corners`, standing from `low` to `high` along `way`."""
    corners = np.asarray(corners, float)
    model.lay(skin, loft, [corners + way * low, corners + way * (high - bevel), shrunk(corners, bevel) + way * high], crease=25.0, tint=tint)


def framed(model, corners, way, wide, high, skin="bronze", field="dark"):
    """A panel: a mitered frame `wide` across round the outline, a sunk dark field, and a plate standing in it."""
    inner = shrunk(corners, wide)
    corners = np.asarray(corners, float)
    plate(model, field, shrunk(corners, .3), way, .25 * high, .1)
    for i in range(len(corners)):
        j = (i + 1) % len(corners)
        plate(model, skin, [corners[i], corners[j], inner[j], inner[i]], way, high, min(.7, .3 * wide))
    plate(model, skin, shrunk(corners, 1.75 * wide), way, .85 * high, .9, tint=1.12)


def slotted(model, corners, way, wide, high):
    """A vent: a frame round a black field with upright bars before it, the last space left open."""
    corners = np.asarray(corners, float)
    inner = shrunk(corners, wide)
    plate(model, "black", shrunk(corners, .3), way, .15 * high, .1)
    for i in range(4):
        j = (i + 1) % 4
        plate(model, "bronze", [corners[i], corners[j], inner[j], inner[i]], way, high, min(.7, .3 * wide))
    for first, last in ((.04, .13), (.24, .36), (.47, .60), (.90, .97)):
        low = [inner[0] + (inner[1] - inner[0]) * share for share in (first, last)]
        top = [inner[3] + (inner[2] - inner[3]) * share for share in (last, first)]
        plate(model, "bronze", [*low, *top], way, .8 * high, .4)


def around(points, axis, center, turns):
    """The (radius, place) outline `points` at each of the `turns` round an axis: loops for `loft`."""
    others = [i for i in range(3) if i != axis]
    loops = []
    for radius, at in points:
        loop = np.empty((len(turns), 3))
        loop[:, others[0]], loop[:, others[1]] = center[0] + radius * np.cos(turns), center[1] + radius * np.sin(turns)
        loop[:, axis] = at
        loops.append(loop)
    return loops


def wall(model, low, high, center, thick=3.0):
    """One sloping side of an eye's frame: a plate between two rims, riveted, from the edge `low` to the edge `high`."""
    side = np.array([low[0], low[1], high[1], high[0]], float)
    way = outward(side, center)
    model.lay("dark", loft, [side - way * thick, side], crease=20.0)
    plate(model, "bronze", shrunk(side, 3.0), way, 1.4, .5)
    for first, second in ((side[0], side[1]), (side[3], side[2])):
        model.add("bronze", sweep(np.linspace(first, second, 4), 3.4, 8, (.4, 60.0)))
        for share in (.12, .37, .63, .88):
            spot = first + (second - first) * share
            model.add("bronze", rivet(spot + unit(side.mean(0) - (first + second) / 2) * 9 + way * 1.3, way, 2.2, 8), 1.2)
    for first, second in ((side[0], side[3]), (side[1], side[2])):
        model.add("bronze", sweep(np.linspace(first, second, 4), 3.0, 8, (.4, 60.0)))


def red_glass(size=512):
    """Thick red glass, cracked and dirty."""
    broad, cracks = noise((size, size), (4, 4), 4, 3), noise((size, size), (6, 6), 4, 8)
    crack = step(.045, .0, np.abs(cracks))
    color = np.array((.40, .022, .014)) * (1 + .26 * broad)[..., None]
    return Skin(np.clip(blend(color, (.55, .30, .26), .5 * crack), 0, 1), 2.0 * broad - 3.0 * crack, np.full((size, size), .85, np.float32))
