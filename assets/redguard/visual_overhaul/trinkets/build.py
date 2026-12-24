"""Build the quest items: runes, weight, compass, Dwarven Gear, monocle, talisman, pouch, locket, silver boat, flag, flask, pail and crowbar.

Each has the form of Redguard's detailed inventory model on the measures of the one in the world, so one model serves both.
"""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from joinery import Joiner, loft, rivet, shaped, turned_over
from parts import beam, circle, lathe, resampled, sheet, sweep
from remodel import Family, Look, run
from trinkets.boat import silver_boat
from trinkets.pages import SKINS

CUBES = "textures" + chr(92) + "cubemaps" + chr(92)
#: The gauntlet rune as (across, up): four knuckles, the narrow wrist, and the points of its cuff.
GAUNTLET = ((-8.6, 9.5), (-7.6, 12.6), (-5.6, 14.2), (-4.3, 11.9), (-2.4, 14.1), (0, 11.9), (2.4, 14.2), (4.3, 11.9), (5.8, 14.0), (7.6, 12.4), (8.6, 9.0), (8.6, 2.8), (7.6, -2.4),
            (6.4, -4.6), (8.4, -5.8), (6.8, -7.2), (9.2, -13.8), (4.6, -11.6), (0, -14.2), (-4.6, -11.6), (-9.2, -14.0), (-6.8, -7.2), (-8.4, -5.8), (-6.4, -4.6), (-7.6, -2.4), (-8.6, 2.8))


def paged(rows, half, middle):
    """Rows whose upper and lower faces wear a page laid flat on them, `half` units either side of the `middle` (across, up)."""
    flat = np.abs(rows[:, 5]) > .75
    rows[flat, 6] = (rows[flat, 0] - middle[0]) / (2 * half) + .5
    rows[flat, 7] = .5 - (rows[flat, 1] - middle[1]) / (2 * half)
    return rows


def cut_stone(model, page, rows, half, middle, wear=lambda rows: rows):
    """Adds a slab: its two faces wear the carved `page`, its cut sides plain granite."""
    rows = wear(paged(rows, half, middle)).reshape(-1, 3, 8)
    flat = (np.abs(rows[..., 5]) > .75).all(1)
    sides = rows[~flat].reshape(-1, 8)
    along = np.abs(sides[:, 3]) > np.abs(sides[:, 4])
    sides[:, 6], sides[:, 7] = np.where(along, sides[:, 1], sides[:, 0]) / 28, sides[:, 2] / 28
    model.add(page, rows[flat].reshape(-1, 8))
    model.add("granite", sides)


def flipped(rows):
    """Rows turned half round in their own plane: the marks were drawn with the fingers or the point upward."""
    rows[:, [0, 1, 3, 4]] *= -1
    return rows


def gauntlet(source):
    """The rune that resembles a gauntlet, cut from a slab of granite, its fingers toward -y as the world has it."""
    model = Joiner(seed=1, vary=.03)
    cut_stone(model, "fist", shaped(GAUNTLET, -3.9, 3.9, 2, bevel=.9, crease=35.0), 14.8, (0, 0), flipped)
    return model


def kite(source):
    """The kite rune: a granite slab with a diamond cut through it and its mark below."""
    model = Joiner(seed=2, vary=.03)
    outer = np.array(((-9, -.3), (-4.5, -4.8), (0, -9.3), (4.5, -4.8), (9, -.3), (4.5, 10.2), (0, 20.7), (-4.5, 10.2)))
    inner = np.array(((-2.9, 1.4), (-1.45, -.05), (0, -1.5), (1.45, -.05), (2.9, 1.4), (1.45, 3.1), (0, 4.8), (-1.45, 3.1)))
    ring = []
    for share, high in ((0, -1.6), (.07, -2.2), (.88, -2.2), (1, -1.7), (1, 1.7), (.88, 2.2), (.07, 2.2), (0, 1.6), (0, -1.6)):
        ring.append(np.column_stack([outer * (1 - share) + inner * share, np.full(8, high)]))
    loops = np.concatenate([np.array(ring), np.array(ring)[:, :1]], 1)
    for low, high in zip(loops, loops[1:]):
        for i in range(8):
            quad = np.array([[low[i], low[i + 1]], [high[i], high[i + 1]]])
            rows = sheet(quad, quad[..., :2] / 28)
            out = (quad.mean((0, 1)) - (0, 5.7, 0)) * (1, 1, 0) if abs(quad[..., 2].mean()) < 1.0 else (0, 0, quad[..., 2].mean())
            if abs(quad[..., 2].mean()) < 1.0 and np.allclose(quad[0, 0, :2], inner[i]):
                out = np.r_[(0, 1.6) - quad.mean((0, 1))[:2], 0]
            cut_stone(model, "rune", rows if rows[0, 3:6] @ out > 0 else turned_over(rows), 15.6, (0, 5.7))
    return model


def weight(source):
    """The Iron Weight: a cast bar with broad bevels and a forged ring in its end."""
    model = Joiner(seed=3, vary=.04)
    outline = beam(5.2, 2.3, .55)[:-1]
    loops = [[(x * s, y, z * t) for x, z in outline] for y, s, t in ((-9.9, .72, .6), (-9.2, .95, .9), (-8.6, 1, 1), (13.6, 1, 1), (14.4, .95, .9), (15, .74, .6))]
    model.add("rust", loft(np.array(loops), 1, crease=30.0, tile=20.0))
    turn = np.linspace(0, 2 * np.pi, 25)
    model.add("rust", sweep(np.column_stack([1.95 * np.sin(turn), -12.4 - 2.05 * np.cos(turn), np.zeros(25)]), .55, 8, (.2, 14.0)), .95)
    model.add("rust", lathe((0, -11.2, 0), (0, 1, 0), ((0, .75), (.3, .95), (1.2, .95), (1.7, 1.3)), 10, (.3, 14.0)))
    return model


def compass(source):
    """The Compass: a broad gold ring round a dark dial, an eight-pointed star with an arrow for north, and a blue stone."""
    model, turn = Joiner(seed=4, vary=.03), 48
    model.add("gold", lathe((0, 0, 0), (0, 0, 1), ((-2, .05), (-2, 9.0), (-1.7, 9.7), (-.9, 10.0), (.1, 10.0), (.9, 9.7), (1.5, 9.0), (1.7, 8.0), (1.55, 7.0), (1.15, 6.4), (.5, 6.15), (.05, 6.1)), turn, (4.0, 9.0)))
    model.add("dark", lathe((0, 0, 0), (0, 0, 1), ((.1, 6.2), (.12, .05)), turn))
    for way in range(8):
        angle, long, wide = np.radians(45 * way), 3.9 if way % 2 else 5.7, .95 if way % 2 else 1.15
        out, side = np.array((np.sin(angle), np.cos(angle), 0)), np.array((np.cos(angle), -np.sin(angle), 0))
        tip = [out * long, side * wide + out * 1.2, -out * .2, -side * wide + out * 1.2]
        model.add("gold", loft(np.array([[p + (0, 0, h) for p in tip] for h in (.12, .4)] + [[p * .25 + out * long * .3 + (0, 0, .95) for p in tip]]), way, crease=12.0, tile=9.0), 1.06)
    arrow = ((0, 5.9), (1.9, 3.7), (.8, 4.15), (0, 3.6), (-.8, 4.15), (-1.9, 3.7))
    model.add("gold", shaped(arrow, .15, .75, 2, bevel=.15), 1.1)
    model.add("jewel", lathe((0, 0, 0), (0, 0, 1), ((.6, 2.0), (1.2, 1.9), (1.75, 1.35), (2.0, .6), (2.05, .02)), 12))
    model.add("gold", lathe((0, 0, 0), (0, 0, 1), ((.4, 2.15), (.9, 2.4), (1.25, 2.2), (1.2, 1.85)), 24, (.6, 9.0)))
    for way in np.radians(np.arange(0, 360, 15)):
        model.add("gold", rivet((8.0 * np.cos(way), 8.0 * np.sin(way), 1.66), (0, 0, 1), .26 if round(np.degrees(way)) % 45 else .42, 8), 1.12)
    return model


def cog(center, axis, radius, half, teeth=6):
    """A dwarven gear wheel on `axis`: broad square teeth, a sunk web and a raised hub ring."""
    step = 2 * np.pi / teeth
    spots = [(r * np.cos(step * (i + a)), r * np.sin(step * (i + a))) for i in range(teeth) for a, r in ((-.27, .76), (-.21, 1.0), (.21, 1.0), (.27, .76))]
    others, loops = [i for i in range(3) if i != axis], []
    for high, size in ((-1, .93), (-.82, 1), (.82, 1), (1, .93)):
        loop = np.empty((len(spots), 3))
        loop[:, others], loop[:, axis] = np.array(spots) * radius * size, high * half
        loops.append(loop + center)
    return loft(np.array(loops), 3, crease=30.0, tile=26.0)


def shaft(model, center, axis, levels, sides=6):
    """A faceted shaft along `axis` through `center`, as (place, radius) levels."""
    way, turn = np.eye(3)[axis], np.arange(sides) * 2 * np.pi / sides + np.pi / 6
    first, second = np.eye(3)[(axis + 1) % 3], np.eye(3)[(axis + 2) % 3]
    ring = np.cos(turn)[:, None] * first + np.sin(turn)[:, None] * second
    model.lay("dwarven", loft, np.array([center + way * at + ring * r for at, r in levels]), crease=25.0, tile=26.0)


def gears(source):
    """The Dwarven Gear: two shafts crossing, a toothed wheel on each, a six-sided knob, points and collars."""
    model = Joiner(seed=5, vary=.07)
    across, upright = np.array((0, .9, 9.6)), np.array((-5.0, 1.2, 0))
    shaft(model, across, 0, ((-22, 3.9), (-19.5, 3.9), (-19, 3.2), (-12, 3.2), (-11.6, 3.9), (1.5, 3.9), (2, 3.2), (8.6, 3.2), (9, 4.6), (10.2, 4.6)))
    shaft(model, across, 0, ((18.2, 5.0), (19.4, 5.0), (19.8, 3.4), (20.6, 3.2), (25.8, .05)))
    model.add("dwarven", cog(across + (14.2, 0, 0), 0, 13.6, 4.2))
    shaft(model, across, 0, ((-26.1, 8.6), (-25.4, 10.6), (-22.4, 10.6), (-21.6, 8.6)))
    shaft(model, across, 0, ((-21.7, 5.4), (-20.9, 5.0), (-20.6, 3.8)))
    shaft(model, upright, 2, ((-3.2, 5.6), (-2.4, 5.4), (-2, 3.4), (1.6, 3.4), (2, 4.3), (19.6, 4.3), (20.6, 4.2), (25.3, .05)))
    shaft(model, upright, 2, ((-25.3, .05), (-20.8, 2.6), (-20.4, 4.4), (-15.4, 4.4), (-15, 3.2), (-13, 3.2), (-12.6, 5.4), (-11.4, 5.6)))
    model.add("dwarven", cog(upright + (0, 0, -7.4), 2, 14.4, 4.2))
    for way in range(6):
        a = np.radians(60 * way + 30)
        model.rivets("dwarven", [upright + (8.2 * np.cos(a), 8.2 * np.sin(a), -3.2)], (0, 0, 1), .9, 1.1)
        model.rivets("dwarven", [across + (18.4, 8.0 * np.cos(a), 8.0 * np.sin(a))], (1, 0, 0), .9, 1.1)
    return model


def monocle(source):
    """The Monocle: a lens in a tortoiseshell rim with a pinned lug, on a red silk ribbon with a swallowtail end."""
    model, turn, middle = Joiner(seed=6, vary=.04), np.linspace(0, 2 * np.pi, 33), np.array((-.55, 7.9, 0))
    model.add("shell", sweep(middle + np.column_stack([3.4 * np.cos(turn), 3.4 * np.sin(turn), np.zeros(33)]), 1.0, circle(8) * (.46, .5), (.3, 9.0), up=(0, 0, 1)))
    lug = ((-1.7, 5.0), (.6, 5.0), (.5, 3.9), (0, 3.4), (-1.1, 3.4), (-1.6, 3.9))
    model.add("shell", shaped(lug, -.4, .4, 2, bevel=.15))
    model.add("gold", rivet((-.55, 4.1, .4), (0, 0, 1), .28, 8))
    for sign in (-1, 1):
        glass = lathe(middle, (0, 0, sign), ((.05, 3.2), (.22, 2.2), (.32, 1.1), (.35, .02)), 24)
        glass[:, 6:] = (glass[:, :2] - middle[:2]) / 6.6 + .5
        model.add("lens", glass)
    t = np.linspace(0, 1, 23)
    path = np.column_stack([-.5 + 1.0 * t + .35 * np.sin(5 * t), 4.4 - 16.0 * t, .22 * np.sin(11 * t) * (1 - .3 * t)])
    half, tail = 1.05 + .06 * np.sin(9 * t), np.where(t > .92, (t - .92) / .08, 0)
    for sign in (1, -1):
        strip = np.stack([path + np.array((1, 0, 0)) * (s * half)[:, None] + np.array((0, 1, 0)) * (.9 * tail * (1 - 2 * abs(s)) * (abs(s) < .5))[:, None]
                          + (0, 0, .03 * sign) for s in (-1, -.5, 0, .5, 1)], 1)
        rows = sheet(strip, np.dstack(np.broadcast_arrays(np.linspace(0, .3, 5)[None], (t * 2.2)[:, None])))
        model.add("redcloth", rows if rows[:, 5].mean() * sign > 0 else turned_over(rows))
    return model


def talisman(source):
    """The Talisman of Hunding: a gold cage of three bands that swell into stars where they cross, and a sword standing through it."""
    model, turn, middle = Joiner(seed=7, vary=.03), np.linspace(0, 2 * np.pi, 97), np.array((0, 0, .55))
    share = np.abs(((turn / (np.pi / 2)) % 1) - .5) * 2
    wide = .34 + 1.25 * np.clip((share - .55) / .45, 0, 1) ** 1.6 + .42 * np.clip(1 - share / .35, 0, 1)
    ways = np.eye(3)
    for a, b in ((0, 1), (0, 2), (1, 2)):
        side = np.cross(ways[a], ways[b])
        out = np.cos(turn)[:, None] * ways[a] + np.sin(turn)[:, None] * ways[b]
        spots = ((-1, 8.72), (-1, 9.0), (-.25, 9.2), (.25, 9.2), (1, 9.0), (1, 8.72))
        points = np.stack([middle + out * r + side * (s * wide)[:, None] for s, r in spots], 1)
        for i in range(6):
            pair = points[:, [i, (i + 1) % 6]]
            rows = sheet(pair, np.dstack(np.broadcast_arrays(np.array((0, .15))[None], (turn * 1.2)[:, None])))
            face = np.einsum("ij,ij->i", rows[:, 3:6], unit_from(rows[:, :3] - middle, side, spots, i))
            model.add("gold", rows if face.mean() > 0 else turned_over(rows))
    for x, y in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        model.add("gold", lathe((9.1 * x, 9.1 * y, .55), (x, y, 0), ((-.2, .8), (.1, .75), (.5, .45), (1.3, .02)), 8, (.2, 9.0)), 1.08)
    small_sword(model)
    return model


def unit_from(places, side, spots, i):
    """The outward way at `places` on the `i`th face of the talisman's band."""
    if i in (1, 2, 3):
        return places
    return -places if i == 5 else np.tile(side * np.sign(spots[i][0]), (len(places), 1))


def small_sword(model):
    """The talisman's sword, its point upward: a ridged blade, a crossbar, a ringed grip and a round pommel."""
    blade = [[(0, .95 * s, z), (.32 * s, 0, z), (0, -.95 * s, z), (-.32 * s, 0, z)] for z, s in ((-8.7, 1), (9.0, .86), (12.2, .6), (14.4, .03))]
    model.add("gold", loft(np.array(blade), 1, crease=20.0, tile=9.0), 1.1)
    model.add("gold", sweep(np.array([(0, y, -8.75 + .10 * abs(y)) for y in (-3, -2, -1, 0, 1, 2, 3)]), (.42, .3, .34, .5, .34, .3, .42), 8, (.2, 9.0)))
    model.add("gold", lathe((0, 0, 0), (0, 0, 1), ((-14.4, .05), (-14.3, .5), (-13.9, .78), (-13.4, .74), (-13.0, .42), (-12.7, .5), (-12.2, .42), (-11.6, .56), (-11.0, .44), (-10.4, .56), (-9.8, .44), (-9.2, .6), (-8.7, .6)), 12, (.3, 9.0)))


def pouch(source):
    """The Leather Pouch: a soft flat wallet, wider at its mouth, its flap folded over and every edge sewn."""
    model, loops = Joiner(seed=8, vary=.05), []
    ring = np.array([(np.sign(c) * abs(c) ** .35, np.sign(s) * abs(s) ** .6) for c, s in circle(28)[:-1]])
    for y, wide, low, high in ((-11.4, 7.6, -1.6, 1.0), (-11.0, 8.4, -2.8, 1.8), (-8, 8.9, -3.3, 2.2), (-3, 9.4, -3.7, 2.5), (3, 10.0, -4.0, 2.8), (8.3, 10.5, -4.0, 2.7), (10.6, 9.4, -3.4, 2.3), (11.4, 8.1, -2.6, 1.5)):
        middle, half = (low + high) / 2, (high - low) / 2
        loops.append(np.column_stack([ring[:, 0] * wide, np.full(28, y), middle + ring[:, 1] * half]))
    model.add("leather", loft(np.array(loops), 1, crease=55.0, tile=24.0))
    s, t = np.linspace(-1, 1, 15), np.linspace(0, 1, 13)
    y = np.interp(t, (0, .10, .22, .9, 1), (-11.2, -11.75, -11.2, -3.5, -2.9))
    z = np.interp(t, (0, .10, .22, .5, .9, 1), (-.9, 1.4, 2.75, 3.35, 3.75, 3.55))
    wide = np.interp(t, (0, .22, .8, 1), (8.3, 8.6, 9.2, 8.2))
    faces = [np.dstack([s[None] * wide[:, None], y[:, None] + .5 * np.abs(s[None]) ** 3 * -1.0 * (t[:, None] > .9), z[:, None] - .45 * np.abs(s[None]) ** 6 + lift]) for lift in (0, .42)]
    for points, sign in zip(faces, (-1, 1)):
        rows = sheet(points, np.dstack([points[..., 0], points[..., 1] + points[..., 2]]) / 24)
        model.add("leather", rows if rows[:, 5].mean() * sign > 0 else turned_over(rows), 1.06)
    middle = (faces[0] + faces[1]) / 2
    edge = np.vstack([middle[:, 0], middle[-1, 1:-1], middle[::-1, -1]])
    model.add("leather", sweep(edge, .26, 6, (.1, 24.0)), .9)
    sewn(model, faces[1])
    return model


def sewn(model, top):
    """Two-colored stitches along the sides and lip of the pouch's flap, and round its body's mouth."""
    inner = np.vstack([top[2:, 1], top[-2, 2:-2], top[2:, -2][::-1]])
    line = resampled(inner, 73)
    for first, last in zip(line[::2], line[1::2]):
        model.add("thread", sweep(np.array([first - (0, 0, .05), (first + last) / 2 + (0, 0, .14), last - (0, 0, .05)]), .11, 5, (.1, 6.0)))
    for side in (-1, 1):
        for y in np.arange(-1.5, 9.6, 1.15):
            x = side * (np.interp(y, (-3, 3, 8.3, 11), (9.4, 10.0, 10.5, 9.1)) - 1.0)
            low, high = np.interp(y, (-3, 3, 8.3, 10.6), (-3.7, -4.0, -4.0, -3.4)), np.interp(y, (-3, 3, 8.3, 10.6), (2.5, 2.8, 2.7, 2.3))
            across = (abs(x) / (abs(x) + 1.0)) ** (1 / .35)
            z = (low + high) / 2 + (high - low) / 2 * (1 - across ** 2) ** .3
            model.add("thread", sweep(np.array([(x, y, z - .1), (x, y + .35, z + .14), (x, y + .7, z - .1)]), .11, 5, (.1, 6.0)))


def locket(source):
    """The Silver Locket, closed: two chased oval shells, a beaded seam, a hinge, and a red stone in a stepped lozenge."""
    model, turn = Joiner(seed=9, vary=.03), np.linspace(0, 2 * np.pi, 41)
    for sign in (1, -1):
        shares = ((1.0, .16), (.99, .5), (.93, .78), (.8, .98), (.6, 1.12), (.35, 1.2), (.02, 1.22))
        points = np.array([np.column_stack([3.05 * r * np.cos(turn), 4.75 * r * np.sin(turn), np.full(41, sign * h)]) for r, h in shares])
        uv = np.dstack([points[..., 0] / 6.3 + .5, .5 - points[..., 1] / 9.8])
        rows = sheet(points, uv)
        model.add("locket", rows if rows[:, 5].mean() * sign > 0 else turned_over(rows))
    model.add("silver", sweep(np.column_stack([3.0 * np.cos(turn), 4.7 * np.sin(turn), np.zeros(41)]), .20, 6, (.2, 6.0)), .85)
    for y in (-.8, 0, .8):
        model.add("silver", lathe((-3.1, y, 0), (0, 1, 0), ((-.37, .1), (-.35, .3), (.35, .3), (.37, .1)), 10, (.2, 6.0)))
    for size, high, low in ((1.0, 1.38, 1.1), (.72, 1.5, 1.2)):
        model.add("silver", loft(np.array([[(1.35 * s * size * a, 1.75 * s * size * b, h) for a, b in ((1, 0), (0, 1), (-1, 0), (0, -1))] for h, s in ((low, 1.08), (high - .08, 1), (high, .9))]), 1, crease=20.0, tile=6.0))
    model.add("ruby", loft(np.array([[(.72 * s * a, .95 * s * b, h) for a, b in ((1, 0), (0, 1), (-1, 0), (0, -1))] for h, s in ((1.45, 1), (1.62, .95), (1.85, .45))]), 1, crease=15.0, tile=4.0))
    return model


def flag(source):
    """The Flag: red cloth rippling from a round pole, laced to it in three places."""
    model = Joiner(seed=10, vary=.04)
    model.add("pole", sweep(np.array([(-.15, 0, z) for z in np.linspace(-6.7, 41.9, 7)]), .5, 10, (.15, 30.0)))
    model.add("pole", lathe((-.15, 0, 41.6), (0, 0, 1), ((-.2, .5), (0, .62), (.35, .62), (.75, .4), (1.0, .02)), 10, (.2, 30.0)), 1.05)
    across, down = np.meshgrid(np.linspace(0, 1, 33), np.linspace(0, 1, 15))
    x = -.6 - 20.3 * across
    y = (.95 * np.sin(across * 7.4 + 1.1 * down) + .35 * np.sin(across * 15 - 2 * down)) * across ** .6
    z = 42.1 - 15.7 * down - 1.0 * across * np.sin(3 * across) * (1 - down) + .25 * np.sin(across * 9) * down
    for sign in (-1, 1):
        rows = sheet(np.dstack([x, y + sign * .05, z]), np.dstack([across * 1.6, down * 1.2]))
        model.add("redcloth", rows if rows[:, 4].mean() * sign > 0 else turned_over(rows))
    for line in (np.dstack([x, y, z])[0], np.dstack([x, y, z])[-1], np.dstack([x, y, z])[:, -1]):
        model.add("redcloth", sweep(line, .13, 5, (.1, 12.0)), .85)
    turn = np.linspace(0, 4 * np.pi, 25)
    for high in (41, 34.4, 27.2):
        model.add("thread", sweep(np.column_stack([-.2 + .6 * np.cos(turn), .56 * np.sin(turn), high + .035 * turn]), .13, 5, (.1, 6.0)))
    return model


def flask(source):
    """The Flask of Lillandril: a silver drop with a band of heart scrolls, a slender ringed neck, and a funnel mouth gilded inside."""
    model, sides = Joiner(seed=11, vary=.02), 32
    turned = lambda skin, line, tint=1.0, tile=(1.0, 12.0): model.add(skin, lathe((0, 0, 0), (0, 0, 1), line, sides, tile), tint)
    turned("silver", ((-16.7, .02), (-16.6, 1.9), (-16.2, 2.6), (-15.6, 3.1), (-14.0, 5.0), (-13.4, 5.6)))
    band = lathe((0, 0, 0), (0, 0, 1), ((-13.4, 5.6), (-12.6, 6.2), (-11.6, 6.35), (-10.4, 6.0), (-9.0, 5.35)), sides, (4.0, 1.0))
    band[:, 7] = (-9.0 - band[:, 2]) / 4.4
    model.add("hearts", band)
    turned("silver", ((-9.0, 5.35), (-8.8, 5.5), (-8.5, 5.35), (-6.0, 3.9), (-3.2, 2.3), (-1.2, 1.35), (-.7, 1.2), (-.5, 1.55), (-.1, 1.65), (.3, 1.5), (.45, 1.05), (4.6, .85), (9.0, .95), (9.3, 1.5), (9.8, 1.75), (10.3, 1.75), (10.8, 1.5), (11.0, 1.2)))
    turned("silver", ((11.0, 1.2), (12.2, 2.3), (14.0, 4.1), (15.8, 5.8), (16.3, 6.35), (16.6, 6.5), (16.75, 6.4), (16.7, 6.15)))
    model.add("gold", turned_over(lathe((0, 0, 0), (0, 0, 1), ((11.6, .9), (13.0, 2.4), (15.0, 4.5), (16.4, 5.95), (16.7, 6.15)), sides, (2.0, 9.0))))
    model.add("dark", lathe((0, 0, 0), (0, 0, 1), ((11.6, .95), (11.62, .02)), 16))
    return model


def pail(source, full=False):
    """The Bucket: a zinc pail with a riveted seam, rolled rim and beads, a wire bail in riveted ears, and a turned wooden grip."""
    model, sides = Joiner(seed=12, vary=.03), 32
    wall = partial(np.interp, xp=(-16.9, 7.7), fp=(7.1, 12.3))
    line = [(-16.6, .05), (-16.6, 6.8), (-16.9, 7.0), (-16.8, 7.25), (-14.6, wall(-14.6)), (-14.4, wall(-14.4) + .3), (-13.8, wall(-13.8) + .3), (-13.6, wall(-13.6)), (4.2, wall(4.2)),
            (4.4, wall(4.4) + .3), (5.0, wall(5.0) + .3), (5.2, wall(5.2)), (7.0, wall(7.0)), (7.2, wall(7.2) + .4), (7.6, wall(7.6) + .45), (7.8, wall(7.8) + .1), (7.6, wall(7.6) - .2)]
    model.add("zinc", lathe((0, 0, 0), (0, 0, 1), line, sides, (2.0, 26.0)))
    model.add("zinc", turned_over(lathe((0, 0, 0), (0, 0, 1), ((-16.2, .05), (-16.2, wall(-16.2) - .3), (7.6, wall(7.6) - .2)), sides, (2.0, 26.0))), .7)
    seam = [[(wall(z) + d, s, z) for d, s in ((-.1, -1.0), (.22, -.95), (.22, .95), (-.1, 1.0))] for z in (-16.4, -5, 7.0)]
    model.add("zinc", loft(np.array(seam), 2, crease=30.0, tile=26.0), .93)
    model.rivets("zinc", [(wall(z) + .2, 0, z) for z in np.linspace(-13, 3.4, 8)], (1, 0, .2), .38, 1.05)
    for way in (-1, 1):
        ear = ((-1.5, 4.0), (1.5, 4.0), (1.3, 7.6), (.8, 9.2), (0, 9.7), (-.8, 9.2), (-1.3, 7.6))
        low, high = sorted((way * 12.35, way * 12.0))
        model.add("zinc", shaped(ear, low, high, 1, bevel=.08), .95)
        model.rivets("zinc", [(x, way * 12.35, 5.2) for x in (-.7, .7)], (0, way, 0), .3, 1.05)
    bail = resampled(np.array([(0, -12.7, 8.4), (0, -12.2, 10.2), (0, -10.0, 13.6), (0, -5.6, 16.7), (0, 0, 17.0), (0, 5.6, 16.7), (0, 10.0, 13.6), (0, 12.2, 10.2), (0, 12.7, 8.4)]), 33)
    model.add("rust", sweep(bail, .34, 7, (.15, 14.0)))
    model.add("pole", lathe((0, 0, 17.0), (0, 1, 0), ((-5.2, .5), (-5.1, .85), (-4.6, 1.0), (-3, .95), (0, 1.1), (3, .95), (4.6, 1.0), (5.1, .85), (5.2, .5)), 12, (.3, 14.0)))
    if full:
        surface = lathe((0, 0, 0), (0, 0, 1), ((5.9, wall(5.9) - .2), (6.0, 6.0), (5.98, .05)), sides)
        surface[:, 6:] = surface[:, :2] / 24
        model.add("water", surface)
    return model


def crowbar(source):
    """The Crow Bar: a rusted eight-sided bar, its ends bent opposite ways and drawn out into split claws."""
    model = Joiner(seed=13, vary=.05)
    model.add("rust", sweep(resampled(np.array([(-13.6, -4.0, 0), (-11.6, -1.4, 0), (-9.4, -.1, 0), (0, 0, 0), (9.4, .1, 0), (11.6, 1.4, 0), (13.6, 4.0, 0)]), 21), 1.0, 1.25 * beam(1, 1, .55), (.4, 18.0), up=(0, 0, 1)))
    for way in (-1, 1):
        for side in (-1, 1):
            prong = [((12.9, 3.1), .75, 1.25), ((14.0, 4.4), .62, 1.1), ((15.0, 5.3), .42, .8), ((16.0, 6.0), .1, .5)]
            loops = [[(way * (x + a * .6), way * (y - a * .75), side * (.95 + .12 * i) + b * wide * .62) for a, b in ((-thick, -1), (thick, -1), (thick, 1), (-thick, 1))]
                     for i, ((x, y), thick, wide) in enumerate(prong)]
            model.add("rust", loft(np.array(loops), 4, crease=35.0, tile=18.0), .95)
    return model


SILVER = Look(glossiness=85, specular=1.2, mirror=1.0, cube=CUBES + "ore_silver_e.dds")
GLASS, METAL = Look(glossiness=150, specular=1.7, mirror=.9, cube=CUBES + "shinyglass_e.dds"), Look(glossiness=45, specular=.8, mirror=.3, cube=CUBES + "ore_iron_e.dds")
LOOKS = {**{skin: Look(glossiness=22, specular=.35) for skin in SKINS}, **{skin: SILVER for skin in ("silver", "locket", "hearts")}, **{skin: GLASS for skin in ("water", "lens", "jewel", "ruby")},
         "gold": Look(glossiness=75, specular=1.1, mirror=.9, cube=CUBES + "ore_gold_e.dds"), "dwarven": Look(glossiness=45, specular=.8, mirror=.45), "zinc": Look(glossiness=55, specular=.9, mirror=.4, cube=CUBES + "ore_steel_e.dds"),
         "rust": METAL, "dark": METAL, "shell": Look(glossiness=90, specular=1.0)}
MODELS = {"xcrowrun": gauntlet, "xrune": kite, "xweight": weight, "gr_comp": compass, "xcog": gears, "xeyeglas": monocle, "xhunding": talisman, "xpouch": pouch, "xlocket": locket, "xship": silver_boat,
          "xflag": flag, "xflask": flask, "xbuckete": pail, "rgitem33": partial(pail, full=True), "rgitem14": crowbar}
FAMILY = Family("trinkets", MODELS, SKINS, LOOKS, reach=5.0, shade=.55, thin=(.12, .6, 1.5, 2.0))

if __name__ == "__main__":
    run(FAMILY, __doc__)
