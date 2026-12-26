"""The small things people wear: chains, amulets, bracelets, Basil's eyepatch and Falicia's circlet.

See: docs/commentary/assets_redguard_visual_overhaul.md#wardrobe
"""
from functools import partial

import numpy as np

from cage_sculpt import smoothstep
from grain import soft, srgb
from wardrobe import cuts
from wardrobe.cuts import WRIST
from wardrobe.figure import beside, flank, whose
from wardrobe.tailor import ahead, clothed, down_arm, lay, limb
from wardrobe.townsfolk import CLOTH, HIDE, METAL, SECOND, WOUND, brass, hide

SILVER, BONE, JADE = srgb(172, 176, 172), srgb(190, 172, 132), srgb(92, 120, 78)
RUBY, SAPPHIRE, CORD = srgb(150, 16, 18), srgb(40, 70, 150), srgb(54, 38, 26)
#: The height of the nape, and how far off the skin what goes over a coat lies.
NAPE, OVER_COAT = 109.8, 4.0
#: How many places a line round the neck has.
AROUND = 96


def crest(across, ease, soften):
    """The top of the shoulder `across` units out from the middle, `ease` clear of the skin."""
    y, z = np.meshgrid(np.arange(-8, 5, .25), np.arange(100, 122, .1), indexing="ij")
    under = beside(np.column_stack([np.full(y.size, across), y.ravel(), z.ravel()]), None, soften).reshape(y.shape) < ease
    tops = np.where(under[:, 0], z[0, np.argmin(under, axis=1)], -99)
    return np.array((across, y[tops.argmax(), 0], tops.max()))


def reached(x, z, start, way, ease, soften):
    """How far ahead (`way` 1) or behind (-1) of `start` the surface `ease` clear of the skin lies at (x, z)."""
    line = start + way * np.arange(0, 26, .05)
    under = beside(np.column_stack([np.full(len(line), x), line, np.full(len(line), z)]), None, soften) < ease
    return line[len(line) - 1 - np.argmax(under[::-1])] if under.any() else start


def round_neck(low, ease, out=1.2, nape=NAPE, curve=.5, soften=.6):
    """The closed line a chain lies on: over the `nape`, the tops of the shoulders `out` from the neck, and down the breast to `low`.

    The smaller its `curve`, the rounder it hangs; a pendant draws it to a point.
    """
    top = crest(flank(whose())[115] + out, ease, soften)
    back = [(share * top[0], nape + (top[2] - nape) * share ** 2.2) for share in np.linspace(0, 1, 24)[:-1]]
    fore = [(top[0] * share ** curve, low + (top[2] - low) * share) for share in np.linspace(1, 0, 60)[1:] ** 1.6]
    side = np.array([(x, reached(x, z, top[1], -1, ease, soften), z) for x, z in back] + [tuple(top)]
                    + [(x, reached(x, z, top[1], 1, ease, soften), z) for x, z in fore])
    line = np.vstack([side, (side[1:-1] * (-1, 1, 1))[::-1]])
    for _ in range(5):
        line = (np.roll(line, 1, 0) + 2 * line + np.roll(line, -1, 0)) / 4
    whole = np.concatenate([[0], np.cumsum(np.linalg.norm(np.roll(line, -1, 0) - line, axis=1))])
    return np.column_stack([np.interp(np.arange(AROUND) * whole[-1] / AROUND, whole, np.append(line[:, k], line[0, k])) for k in range(3)])


def lowest(line):
    """The place of a necklace's `line` that hangs lowest on the breast."""
    return line[np.argmin(line[:, 2] - .5 * line[:, 1])]


def rest(low, wide, high, thick):
    """(the middle, the rows that turn a thing with it) of a pendant of that half width and height lying on the breast under `low`."""
    ends = [low[2] - .4, low[2] - .4 - 2 * high]
    depth = [max(ahead(low[0] + x, z, thick + (.7 if whose() else .2), 1.2) for x in (-.8 * wide, 0, .8 * wide)) for z in ends]
    depth[0] = max(depth[0], low[1])
    up = np.array((0, depth[0] - depth[1], 2 * high)) / np.hypot(depth[0] - depth[1], 2 * high)
    return np.array((low[0], sum(depth) / 2, sum(ends) / 2)), np.array([(1, 0, 0), np.cross(up, (1, 0, 0)), up])


def links(brush, line, size, material=METAL):
    """A chain of oval links along the closed `line`, every other one turned on its edge."""
    steps = np.linalg.norm(np.roll(line, -1, 0) - line, axis=1)
    whole = np.concatenate([[0], np.cumsum(steps)])
    count = int(whole[-1] / (1.35 * size) / 2) * 2
    spots = np.column_stack([np.interp(np.arange(count + 1) * whole[-1] / count, whole, np.append(line[:, k], line[0, k])) for k in range(3)])
    for k, (start, end) in enumerate(zip(spots, spots[1:])):
        middle, way = (start + end) / 2, (end - start) / np.linalg.norm(end - start)
        out = facing(middle)
        across = out if k % 2 else np.cross(way, out)
        ring = [middle + .95 * size * np.cos(a) * way + .55 * size * np.sin(a) * across for a in np.linspace(0, 2 * np.pi, 9)[:-1]]
        brush.tube(ring, .20 * size, k=.02, closed=True, material=material)


def gold_chain(brush):
    """Vandar's heavy gold chain, worn twice about the neck, the longer turn outside the other."""
    links(brush, round_neck(105.6, .75, .9, 111.2, .42), 1.1)
    links(brush, round_neck(101.8, .75, 2.9, 110.4, .42), 1.0)


def cord_line(brush, low, thick=.17):
    """A cord round the neck down to `low`; its line."""
    line = round_neck(low, thick + .3)
    brush.tube(line, thick, k=.05, closed=True, material=HIDE)
    return line


def shell_necklace(brush):
    """A cord with a ribbed shell and two small ones, each beside a gold bead."""
    line = cord_line(brush, 102.9)
    shell(brush, lowest(line), 1.75)
    for sign in (1, -1):
        near = line[np.argmin(np.abs(line[:, 0] - 2.6 * sign) + 99 * (line[:, 1] < 0))]
        shell(brush, near, 1.0)
        bead = line[np.argmin(np.abs(line[:, 0] - 1.5 * sign) + 99 * (line[:, 1] < 0))]
        brush.ball(bead, .5, k=.05, material=METAL)


def shell(brush, low, size):
    """A scallop shell hanging from `low`, `size` across half its width, flat on the breast."""
    middle, rows = rest(low, .9 * size, .75 * size, .25 * size)
    at = partial(placed, middle, rows)
    for turn in np.linspace(-1.05, 1.05, 7):
        tip = at(np.sin(turn) * size, .05 * size, (.6 - 1.4 * np.cos(turn)) * size)
        brush.tube((at(0, 0, .75 * size), tip), (.12 * size, .24 * size), k=.12, smooth=False, material=SECOND)
    brush.ball(at(0, 0, .8 * size), (.42 * size, .22 * size, .2 * size), k=.08, material=SECOND, rows=rows)


def placed(middle, rows, x, out, up):
    """The place `x` aside, `out` from the breast and `up` of a pendant's `middle`."""
    return middle + np.array((x, out, up)) @ rows


def ring_amulet(brush):
    """Nidal's amulet: a ring of worked silver leaves on a cord."""
    low = lowest(cord_line(brush, 100.9))
    middle, rows = rest(low, 2.0, 2.1, .45)
    at = partial(placed, middle, rows)
    ring = [at(1.75 * np.cos(a), 0, 1.75 * np.sin(a)) for a in np.linspace(0, 2 * np.pi, 21)[:-1]]
    brush.tube(ring, .42, k=.05, closed=True, material=METAL)
    for turn in np.linspace(0, 2 * np.pi, 9)[:-1]:
        way, side = np.array((np.cos(turn), 0, np.sin(turn))), np.array((-np.sin(turn), 0, np.cos(turn)))
        brush.tube([at(*spot) for spot in (1.35 * way - .5 * side, 2.0 * way + (0, .22, 0), 2.35 * way + .75 * side)], (.2, .42, .12), k=.1, material=METAL)
    brush.tube((low, at(0, 0, 1.8)), .3, k=.08, smooth=False, material=METAL)


def medallion(brush):
    """Voa's medallion: a pale round stone in a thin gold rim on a chain that lies wide over the shoulders, on his cape."""
    line = round_neck(99.0, 4.4, 8.4 if whose() else 6.4, 108.2, soften=2.4)
    lift = .9 * whose() * (smoothstep(-1, -4, line[:, 1]) - smoothstep(109, 104, line[:, 2]) * smoothstep(1, 4, line[:, 1]))
    line += np.array([facing(spot) for spot in line]) * lift[:, None]
    links(brush, line, .8)
    middle, rows = rest(lowest(line), 2.5, 2.8, 3.4 if whose() else 4.2)
    at = partial(placed, middle, rows)
    brush.ball(middle, (2.5, .62, 2.8), k=.05, material=SECOND, rows=rows)
    brush.tube([at(2.5 * np.cos(a), 0, 2.8 * np.sin(a)) for a in np.linspace(0, 2 * np.pi, 25)[:-1]], .32, k=.05, closed=True, material=METAL)


def office_chain(brush):
    """Richton's chain of office: broad gold medals, and on the breast a red stone in an eight-pointed setting."""
    line = round_neck(97.4, OVER_COAT, 8.4 if whose() else 6.4, 108.2, soften=2.4)
    for k, spot in enumerate(line[::6]):
        out = facing(spot)
        brush.ball(spot, (1.55, .5, 1.55), k=.05, material=METAL, rows=turned(out))
        brush.ball(spot + .32 * out, (.75, .4, .75), k=.05, material=METAL, rows=turned(out))
        for near, after in zip(line[6 * k:6 * k + 6:2], np.vstack([line, line[:1]])[6 * k + 2:6 * k + 8:2]):
            brush.tube((near, after), .32, k=.05, smooth=False, material=METAL)
    middle, rows = rest(lowest(line), 3.0, 2.8, OVER_COAT - (.3 if whose() else -.5))
    at = partial(placed, middle, rows)
    for turn in np.linspace(0, 2 * np.pi, 9)[:-1]:
        far = 3.6 if round(turn / (np.pi / 4)) % 2 == 0 else 2.7
        brush.tube((middle, at(far * np.cos(turn), 0, far * np.sin(turn))), (1.15, .18), k=.15, smooth=False, material=METAL)
    brush.ball(middle, (2.2, .75, 2.2), k=.1, material=METAL, rows=rows)
    brush.ball(at(0, .55, 0), (1.2, .7, 1.6), k=.04, material=WOUND, rows=rows)


def facing(spot):
    """The way out of the body at a place on or near its skin."""
    step = .3 * np.eye(3)
    way = beside(spot + step, None, 2.4) - beside(spot - step, None, 2.4)
    return way / np.linalg.norm(way)


def turned(way):
    """The rows that face an ellipsoid along `way`."""
    side = np.cross((0, 0, 1), way)
    side /= np.linalg.norm(side)
    return np.array([side, way, np.cross(side, way)])


def bracelets(brush):
    """A broad gold bracelet on either wrist, with a beaded edge."""
    points = brush.points
    place, _ = down_arm(points)
    axis = limb("arm")
    way = (axis[2] - axis[1]) / np.linalg.norm(axis[2] - axis[1])
    inside = cuts.sleeve(points, WRIST - 3.0, WRIST - .9)
    rim = .16 * np.exp(-((np.abs(place - WRIST + 1.95) - .85) / .16) ** 2) + .06 * np.cos(place * 9)
    lay(brush, inside, .95 + rim, thick=.55, soften=1.2, material=METAL)
    side = np.cross(way, (0, 1, 0))
    for turn in np.linspace(0, 2 * np.pi, 13)[:-1]:
        out = np.cos(turn) * side / np.linalg.norm(side) + np.sin(turn) * np.cross(side, way) / np.linalg.norm(side)
        line = axis[1] + way * (np.linalg.norm(axis[2] - axis[1]) - 1.95) + np.linspace(.5, 8, 200)[:, None] * out
        spot = line[np.argmax(beside(line, None, 1.2) > 1.02)]
        for sign in (1, -1):
            brush.ball(spot * (sign, 1, 1), .30, k=.08, material=METAL)


def eyepatch(brush):
    """A black leather patch over the left eye, on a strap round the head."""
    points = brush.points
    x, y, z = points.T
    band = np.maximum(np.abs(z - 125.0 - .32 * x) - .45, np.where(z < 114, 9.0, -9))
    near = beside(points, None, .5) + .4
    lay(brush, band, 1.15, material=HIDE, skin=near)
    patch = np.maximum(np.hypot((x + 2.9) / 1.75, (z - 124.2) / 1.55) - 1, 2 - y)
    lay(brush, patch, 1.2 + .35 * smoothstep(0, -1, patch) + .08 * smoothstep(-.25, -.12, patch), material=HIDE, skin=near)


def circlet(brush):
    """Falicia's circlet: a band of twisted silver that dips at the brow about a blue stone between two leaves."""
    points = brush.points
    x, y, z = points.T
    level = 127.6 - 1.9 * np.exp(-(x / 2.0) ** 2) * (y > 0)
    ring = np.maximum(np.abs(z - level) - .32, np.where(z < 114, 9.0, -9))
    lay(brush, ring, 1.25 + .10 * np.sin((x + y + 3 * z) * 5), material=METAL, skin=beside(points, None, .6) + .35)
    front = np.column_stack([np.zeros(200), np.linspace(3, 12, 200), np.full(200, 125.4)])
    spot = front[np.argmax(beside(front, None, 1.2) > .7)]
    brush.ball(spot, (.85, .42, 1.15), k=.05, material=METAL)
    brush.ball(spot + (0, .32, 0), (.52, .4, .78), k=.03, material=WOUND)
    for sign in (1, -1):
        brush.tube((spot + (.6 * sign, 0, .3), spot + (1.7 * sign, .05, 1.0), spot + (2.7 * sign, -.35, .9)), (.22, .42, .1), k=.1, material=METAL)
        brush.tube((spot + (.5 * sign, 0, -.3), spot + (1.2 * sign, 0, -.7), spot + (1.7 * sign, -.15, -.5)), (.18, .3, .08), k=.1, material=METAL)


def stone_paint(points, material):
    """(red, green, blue, gloss) of Voa's medallion: bone gone green in patches, and gold."""
    rows = clothed(points, material, (hide(BONE, 1450, SECOND, .5), brass(1451)))
    green = .7 * (np.abs(material - SECOND) < .12) * smoothstep(-.1, .5, soft(points, 1.4, 1452, 3))
    rows[:, :3] = rows[:, :3] * (1 - green[:, None]) + JADE * green[:, None]
    return rows


def jewel(color, value=WOUND):
    """A polished stone's row for `clothed`."""
    return value, "metal", color, .98, 1460, None


GOLD_CHAIN, SHELLS, RING_AMULET, MEDALLION, OFFICE, BRACELETS, EYEPATCH, CIRCLET = (
    (gold_chain,), (shell_necklace,), (ring_amulet,), (medallion,), (office_chain,), (bracelets,), (eyepatch,), (circlet,))
PAINTS = {
    "gold": partial(clothed, looks=(brass(1400), jewel(RUBY))),
    "shells": partial(clothed, looks=(hide(BONE, 1410, SECOND, .45), hide(CORD, 1411), brass(1412))),
    "silver": partial(clothed, looks=(brass(1420, SILVER), hide(CORD, 1421), jewel(SAPPHIRE))),
    "stone": stone_paint,
    "patch": partial(clothed, looks=(hide(srgb(30, 26, 25), 1430), hide(srgb(30, 26, 25), 1431, CLOTH))),
}
