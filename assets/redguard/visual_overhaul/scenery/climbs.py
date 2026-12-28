"""Boulders set as steps up the banks of the moat's canyon, so that a player who falls in can hop out.

`moat_lines.json` says where each flight starts. See: docs/commentary/assets_redguard_visual_overhaul.md#climbs
"""
import numpy as np
from scipy import ndimage
import shapely

from refine import unit
from scenery import cliffs, moat

#: Skyrim's single boulders, and the sizes they may have here.
BOULDERS, SCALES = "rockl", (.55, .7, .85, 1.0, 1.2, 1.45, 1.7)
#: How far under the water the first step lies, a step's rise, and its length along the bank; a player jumps 76 units high.
FIRST, RISE, ALONG = 14.0, 46.0, 88.0
#: How far a step's middle stands out from the bank, and the half width of its level top, which nothing may cover.
OUT, HALF = 40.0, 40.0
#: How far out from the banks a step may show over the water, which is 376 units wide.
OPEN = 165.0
#: How far up a face must point to stand on it, the share of a step that must, and how uneven it may be.
STAND, SHARE, UNEVEN = .72, .8, 16.0
#: How far over the upper of two steps a boulder may rise between them.
LIP = 10.0
#: Units between the points measured on a boulder's top, and how many turns are tried.
FINE, TURNS = 12.0, 16
#: The slope of land that a player walks up: a flight ends where all that is left is no steeper.
WALKED = .8


def spots(heights):
    """[(n, 3) middles of the steps of one flight], from the water to the land above the bank."""
    out, low = [], moat.bed(heights)
    depths = np.arange(-120.0, 900.0, 8.0)
    for shore, corner, off, way in moat.LINES["climbs"]:
        line = moat.shores(0.0)[shore]
        along, flight = line.along[corner] + off, []
        level = moat.land_at(low, line.run(along, along + 2).points[:1])[0] + moat.WATER - FIRST
        while True:
            run = line.run(along, along + 2)
            places = run.points[0] + run.back[0] * depths[:, None]
            land = moat.land_at(heights, places)
            last, at = (int(np.argmax(land >= one)) for one in (level - RISE, level))
            if land[at] < level or (land[last + 3:-47] - land[last:-50]).max() / 24 < WALKED:
                break
            flight.append((*(places[at] - run.back[0] * OUT), level))
            along, level = along + way * ALONG, level + RISE
        out.append(np.array(flight))
    return out


def ways(heights):
    """(n, 3) points over every flight, a hop's width wide: nothing may rise through them."""
    share, around = np.linspace(0, 1, 6)[:, None], np.linspace(0, 2 * np.pi, 9)[:-1]
    middles = np.concatenate([a + (b - a) * share for flight in spots(heights) for a, b in zip(flight[:-1], flight[1:])])
    ring = np.column_stack([np.cos(around), np.sin(around), np.zeros(8)]) * HALF
    return np.concatenate([middles, *(middles + one for one in ring)])


def tops(name, scale):
    """[(x, y, z)] on the boulder `name`, in its own units, where a step's width of it is level and open; the best first."""
    tris = cliffs.triangles(name) * scale
    normal = unit(np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]))[:, 2]
    low, high = tris.min((0, 1)), tris.max((0, 1))
    shape = tuple(((high - low)[:2] / FINE).astype(int) + 1)
    top, level = np.full(shape, -1e6), np.zeros(shape)
    for stands in (False, True):
        points = cliffs.spread(tris[(normal > STAND) == stands], FINE / 2)
        at = tuple(((points[:, :2] - low[:2]) / FINE).astype(int).T)
        new = np.full(shape, -1e6)
        np.maximum.at(new, at, points[:, 2])
        level[new > top] = stands
        top = np.maximum(top, new)
    reach = int(HALF / FINE)
    disk = np.hypot(*np.mgrid[-reach:reach + 1, -reach:reach + 1]) <= reach + .3
    share = ndimage.convolve(level, disk / disk.sum(), mode="constant")
    middle = ndimage.median_filter(top, footprint=disk, mode="nearest")
    rough = ndimage.maximum_filter(top, footprint=disk, mode="nearest") - middle
    good = np.argwhere((share >= SHARE) & (rough < UNEVEN) & (middle > -1e5))
    order = np.argsort(-share[tuple(good.T)] + rough[tuple(good.T)] / 60)[:3]
    return [np.array([*(low[:2] + (good[i] + .5) * FINE), middle[tuple(good[i])]]) for i in order]


def laid(heights, names):
    """[(name, place, turn, scale)] of the boulders under every step: of those that fit there, one of a size drawn by lot."""
    names, rng = [name for name in names if name.startswith(BOULDERS)], np.random.default_rng(1998)
    stones = [(name, scale, top) for name in names for scale in SCALES for top in tops(name, scale)]
    shapes = {name: (cliffs.rim_of(cliffs.triangles(name)), cliffs.spread(cliffs.triangles(name), 24.0)) for name in names}
    out = []
    for number, flight in enumerate(spots(heights)):
        last, clear = "", way_up(flight)
        for k, spot in enumerate(flight):
            found = [one for stone in stones for one in fits(heights, stone, shapes[stone[0]], spot, clear)]
            if not found:
                raise ValueError(f"no boulder fits step {k} of flight {number}, at {spot.round().tolist()}")
            wanted, chance = rng.uniform(*SCALES[::len(SCALES) - 1]), rng.uniform(0, .25, len(found))
            off = [abs(one[3] - wanted) + (.5 if one[0] == last else 0) for one in found]
            last = found[int(np.argmin(off + chance))][0]
            out.append(found[int(np.argmin(off + chance))])
    return out


def way_up(flight):
    """[(x, y, height)] that nothing may rise over: at the steps of a flight, and between them."""
    between = [(*(a + (b - a) * share)[:2], b[2] + LIP) for a, b in zip(flight[:-1], flight[1:]) for share in (.25, .5, .75)]
    return np.array([*((x, y, z + UNEVEN) for x, y, z in flight), *between])


def fits(heights, stone, shape, spot, clear):
    """[(name, place, turn, scale)] of the ways one boulder's top can be the step at `spot`: with its open side in the land,
    and nothing of it over the way that must be `clear` or out in the open water."""
    name, scale, top = stone
    out, open_water, water = [], moat.channel().buffer(-OPEN), clear[0, 2] - UNEVEN + FIRST
    for turn in np.linspace(0, 2 * np.pi, TURNS, endpoint=False):
        at = spot - cliffs.turned(top[None], turn)[0]
        rim = cliffs.turned(shape[0], turn) * scale + at
        if len(rim) and (moat.land_at(heights, rim[:, :2]) - rim[:, 2]).min() < cliffs.UNDER:
            continue
        skin = cliffs.turned(shape[1], turn) * scale + at
        if any((skin[np.hypot(*(skin - one)[:, :2].T) < HALF, 2] > one[2]).any() for one in clear):
            continue
        up = skin[skin[:, 2] > water]
        if not shapely.contains_xy(open_water, up[:, 0], up[:, 1]).any():
            out.append((name, at, turn, scale))
    return out
