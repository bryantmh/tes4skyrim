"""Build the small carried things: the Ring of Invisibility, Voa's Ring, aloe, Canah Feather, bandages and the Starstone."""
from pathlib import Path
import sys

import numpy as np
from shapely import constrained_delaunay_triangles
from shapely.geometry import Polygon

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from charms.pages import SKINS
from joinery import Joiner, half_round, loft, turned_over
from parts import beam, lathe, sheet, sweep
from refine import flat_cross
from remodel import Family, Look, Model, run

CUBES = "textures" + chr(92) + "cubemaps" + chr(92)
#: Half of the crown cut in Voa's Ring, as (across, up) from its middle: the band's lower and upper edges, then its points.
CROWN = ((0, -.33), (.24, -.30), (.46, -.22), (.50, -.10), (.72, .17), (.47, .06), (.42, .30), (.27, .10), (.17, .40), (.09, .13), (0, .52))
#: The seal of Voa's Ring, as (across, up).
SEAL = ((-1.08, .10), (-.98, .42), (-.62, .62), (0, .80), (.62, .62), (.98, .42), (1.08, .10), (.92, -.42), (.52, -.72), (-.52, -.72), (-.92, -.42))
#: The feather's half width at places along it, from the quill's end of the vane to its point.
VANE = ((5.6, 4.2, 2.4, .4, -2.0, -4.4, -6.4, -8.0), (.10, .72, 1.18, 1.46, 1.58, 1.34, .84, .05))


def hoop(model, skin, middle, profile, count=48):
    """A closed ring about the z axis: `profile` is its section as (height, radius) steps, outside then inside."""
    model.add(skin, lathe((*middle, 0), (0, 0, 1), (*profile, profile[0]), count, (6.0, 1.5)))


def unseen(source):
    """The Ring of Invisibility: a plain gold band, and a clear blue stone caught in four curling silver claws."""
    model = Joiner(seed=1, vary=.02)
    hoop(model, "gold", (0, .4), ((-.13, 1.07), (-.05, 1.10), (.05, 1.10), (.13, 1.07), (.19, 1.0), (.14, .965), (0, .955), (-.14, .965), (-.19, 1.0)))
    out, stone = np.array((0, -1.0, 0)), np.array((.12, -1.02, 0))
    model.add("sky", lathe(stone, out, [(-.44 * np.cos(t), max(.44 * np.sin(t), .004)) for t in np.linspace(.6, np.pi, 11)], 20, (1.0, 1.4)))
    model.add("silver", lathe((.06, -.62, 0), out, ((-.05, .12), (.02, .27), (.09, .30), (.16, .42), (.20, .42), (.20, .36), (.14, .02)), 24, (2.0, 1.5)))
    for start in np.arange(4) * np.pi / 2:
        turn = start + np.linspace(0, 1.75, 11)
        far = np.interp(np.linspace(0, 1, 11), (0, .3, .65, 1), (.36, .54, .53, .40))
        path = np.column_stack([stone[0] + far * np.cos(turn), np.interp(np.linspace(0, 1, 11), (0, .5, 1), (-.74, -.98, -1.32)), far * np.sin(turn)])
        model.add("silver", sweep(path, np.interp(np.linspace(0, 1, 11), (0, .3, .8, 1), (.9, 1.2, .8, .1)), beam(.05, .10, .8), (.4, 1.5), np.array((.3, -1.0, 0))))
    return model


def filled(rings, level, hollow=()):
    """Triangles over flat (across, up) outlines at x = `level`, facing +x, leaving out `hollow`."""
    whole = constrained_delaunay_triangles(Polygon(rings, [hollow] if len(hollow) else []))
    corners = np.array([one.exterior.coords[:3] for one in whole.geoms])
    turned = flat_cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]) < 0
    corners[turned] = corners[turned][:, ::-1]
    flat = corners.reshape(-1, 2)
    return np.column_stack([np.full(len(flat), level), flat, np.tile((1.0, 0, 0), (len(flat), 1)), flat / 1.5])


def walled(ring, low, high):
    """Upright walls round a closed (across, up) outline between x = `low` and `high`, facing outward for one drawn leftward."""
    out, far = [], 0.0
    for start, end in zip(ring, np.roll(ring, -1, 0)):
        quad = np.array([[(low, *start), (low, *end)], [(high, *start), (high, *end)]])
        size = np.linalg.norm(end - start)
        rows = sheet(quad, np.array([[(far, low), (far + size, low)], [(far, high), (far + size, high)]]) / 1.5)
        far += size
        way = np.array((0, end[1] - start[1], start[0] - end[0]))
        out.append(rows if rows[0, 3:6] @ way > 0 else turned_over(rows))
    return np.concatenate(out)


def crowned(source):
    """Voa's Ring: a heavy gold signet, its shoulders widening to a many-sided seal with a crown cut deep in it."""
    model, turn = Joiner(seed=2, vary=.02), np.linspace(0, 2 * np.pi, 57)
    near = np.exp(-np.abs(np.angle(np.exp(1j * turn)) / .72) ** 2.6)
    section = np.array(((-.86, 1.36), (-.5, 1.44), (0, 1.47), (.5, 1.44), (.86, 1.36), (1.0, 1.26), (.8, 1.20), (0, 1.18), (-.8, 1.20), (-1.0, 1.26), (-.86, 1.36)))
    half = .40 + .30 * near
    points = np.array([np.column_stack([radius * np.cos(turn), radius * np.sin(turn), half * share]) for share, radius in section])
    flat = np.minimum(points[..., 0], 1.38)
    points[..., 0] = np.where(near > .4, flat, points[..., 0])
    rows = sheet(points, np.dstack(np.broadcast_arrays(turn[None] * .9, np.arange(11)[:, None] / 8)))
    core = rows[:, :2] / np.linalg.norm(rows[:, :2], axis=1)[:, None] * 1.32
    model.add("gold", rows if (rows[:, 3:5] * (rows[:, :2] - core)).sum() > 0 else turned_over(rows))
    seal = np.array(SEAL)[::-1]
    inner, right = seal * .93, np.array(CROWN)
    crown = np.vstack([right, right[-2:0:-1] * (-1, 1)])
    bevel = np.array([np.column_stack([np.full(len(ring), x), ring]) for ring, x in ((np.vstack([seal, seal[:1]]), 1.47), (np.vstack([inner, inner[:1]]), 1.53))])
    rim = sheet(bevel, bevel[..., 1:] / 1.5)
    model.add("gold", rim if rim[:, 3].mean() > 0 else turned_over(rim))
    model.add("gold", walled(seal, 1.24, 1.47))
    model.add("gold", turned_over(filled(seal, 1.24)))
    model.add("gold", filled(inner, 1.53, crown))
    model.add("gold", turned_over(walled(crown, 1.42, 1.53)), .55)
    model.add("struck", filled(crown, 1.42))
    return model


def aloe(source):
    """A cut leaf of aloe: thick and hollowed along its face, thorned down both edges, wet at the cut."""
    model, places = Joiner(seed=3, vary=.04), np.r_[np.linspace(10, -6, 13), -7.6, -8.8, -9.6, -10]
    turn = np.linspace(0, 2 * np.pi, 21)[:-1]
    wide = np.interp(places, (-10, -9, -6, 0, 10), (.05, .30, .72, 1.25, 1.82))
    loops = []
    for y, a in zip(places, wide):
        up = np.sin(turn) * np.where(np.sin(turn) > 0, .22, .62) + .62 * np.cos(turn) ** 2 - .25
        loops.append(np.column_stack([a * np.cos(turn) + .10 * np.sin(y * .45), np.full(20, y), a * up + .0035 * y * y - .10]))
    model.add("aloe", loft(np.array(loops), 0, caps=(False, True), crease=70.0, tile=10.0))
    cut = np.array(loops[0])
    middle = cut.mean(0)
    rings = np.array([np.vstack([cut, cut[:1]]) * share + middle * (1 - share) + (0, back, 0) for share, back in ((1, 0), (.90, .03), (.84, -.06), (.02, .02))])
    rows = sheet(rings, (rings[..., [0, 2]] - middle[[0, 2]]) / 4.2 + .5)
    model.add("gel", rows if rows[:, 4].mean() > 0 else turned_over(rows))
    for number, y in enumerate(np.linspace(9.2, -9.0, 19)):
        a, rise = np.interp(y, places[::-1], wide[::-1]), .0035 * y * y - .10
        for side in (-1, 1):
            root = np.array((side * a * .97 + .10 * np.sin(y * .45), y + .2 * side, a * .37 + rise))
            size = .10 + .02 * (number % 3)
            model.add("thorn", lathe(root, (side, -.55, .15), ((-.05, size), (.12, size * .6), (.34 + .04 * (number % 2), .008)), 5, (.5, 1.0)))
    return half_round(model)


def feather(source):
    """The Canah Feather: a horny quill and a vane of barbs in slanting tufts, yellow at its point, then red, then blue."""
    model, rng = Joiner(seed=4, vary=.05), np.random.default_rng(4)
    line = np.column_stack([np.interp(np.linspace(8, -8, 25), (-8, 0, 8), (.55, -.12, -.45)), np.linspace(8, -8, 25), .30 * np.cos(np.linspace(-1.5, 1.5, 25)) - .12])
    model.add("quill", sweep(line, np.interp(line[:, 1], (-8, -4, 4, 6, 7.6, 8), (.012, .04, .085, .10, .085, .02)), 6, (.4, 5.0)))
    spine = lambda y: np.stack([np.interp(y, line[::-1, 1], line[::-1, axis]) for axis in (0, 2)], -1)
    for side in (-1, 1):
        cuts = np.linspace(5.6, -7.0, 15) + rng.uniform(-.22, .22, 15)
        for high, low in zip(cuts, cuts[1:]):
            t, s = np.meshgrid(np.linspace(0, 1, 5), np.linspace(0, 1, 5), indexing="ij")
            root = high + (low - high) * t
            wide = np.interp(root, VANE[0][::-1], VANE[1][::-1]) * (1 - .10 * rng.random() * (np.abs(t - .5) * 2) ** 3)
            y = np.maximum(root - .95 * wide * s ** 1.4 + .07 * (.5 - t) * s, -8.0)
            place = spine(root)
            points = np.stack([place[..., 0] + side * wide * np.sin(s * 1.45), y, place[..., 1] + .03 + .16 * wide * np.sin(s * 2.4) - .10 * wide * s ** 2 + rng.uniform(-.03, .03) * s], -1)
            uv = np.stack([.5 + side * .5 * s * wide / 1.6, (8 - root) / 16], -1)
            rows = sheet(points, uv)
            model.add("plume", rows if rows[:, 5].mean() > 0 else turned_over(rows))
    return half_round(model)


def bandage(shell):
    """A linen bandage tied in a loop: the source's own folds and knot, rounded, creased and softened."""
    model = Model()
    fine = shell.rounded(crease=55.0, pull=.8, longest=.85).softened(2, .4, 40.0)
    for page, skin in (("373_0", "gauze"), ("373_1", "blood")):
        part = fine.on(page)
        if len(part.faces):
            model.add(skin, part.rows(62.0))
    return model


def starstone(source):
    """The Starstone: a pillow of black sky iron, scratched all over with white marks."""
    model, middle, half = Joiner(seed=6, vary=0), np.array((.7, -.55, .62)), np.array((9.3, 11.3, 3.9))
    around, up = np.meshgrid(np.linspace(0, 2 * np.pi, 57), np.r_[np.linspace(-1, -.62, 5), np.linspace(-.45, .45, 6), np.linspace(.62, 1, 5)] * np.pi / 2)
    power = lambda v, p: np.sign(v) * np.abs(v) ** p
    way = np.stack([power(np.cos(up), .62) * power(np.cos(around), .66), power(np.cos(up), .62) * power(np.sin(around), .66), power(np.sin(up), .72)], -1)
    dents = sum(np.sin(way @ np.array(k) + phase) for k, phase in (((3.1, 1.7, 2.0), .4), ((-2.2, 3.7, 1.1), 1.9), ((4.3, -3.1, 2.6), 3.3), ((-6.1, 5.2, 3.0), .8), ((7.5, 6.4, -4.2), 2.2)))
    points = middle + way * half * (1 + .020 * dents)[..., None]
    points[..., 2] = np.maximum(points[..., 2], -3.2)
    rows = sheet(points, np.zeros((*points.shape[:2], 2)))
    rows = (rows if np.einsum("ij,ij->", rows[:, 3:6], rows[:, :3] - middle) > 0 else turned_over(rows)).reshape(-1, 3, 8)
    flat = np.abs(rows[..., 5].mean(1)) > .62
    top, side = rows[flat].copy(), rows[~flat].copy()
    top[..., 6:] = (top[..., :2] - middle[:2]) / 24 * (1, -1) + .5
    turn = np.arctan2((side[..., 1] - middle[1]) / half[1], (side[..., 0] - middle[0]) / half[0]) / (2 * np.pi)
    turn = turn[:, :1] + np.mod(turn - turn[:, :1] + .5, 1) - .5
    side[..., 6], side[..., 7] = turn, .5 - (side[..., 2] - middle[2]) / 10
    model.add("marks", top.reshape(-1, 8))
    model.add("edge", side.reshape(-1, 8))
    return model


GOLD, SILVER = Look(glossiness=75, specular=1.1, mirror=.9, cube=CUBES + "ore_gold_e.dds"), Look(glossiness=85, specular=1.2, mirror=.9, cube=CUBES + "ore_silver_e.dds")
STONE, LINEN = Look(glossiness=45, specular=.7, mirror=.18, cube=CUBES + "ore_steel_e.dds"), Look(True, glossiness=8, specular=.08)
LOOKS = {"gold": GOLD, "struck": GOLD, "silver": SILVER, "sky": Look(glossiness=120, specular=1.6, mirror=.5, cube=CUBES + "shinyglass_e.dds", glow=.2), "aloe": Look(glossiness=45, specular=.6), "gel": Look(glossiness=100, specular=1.2),
         "thorn": Look(glossiness=30, specular=.4), "quill": Look(glossiness=50, specular=.6), "plume": Look(True, glossiness=25, specular=.35, through=.25), "gauze": LINEN, "blood": LINEN, "marks": STONE, "edge": STONE}
MODELS = {"rgitem05": unseen, "rgitem06": crowned, "rgitem44": aloe, "rgitem54": feather, "rgitem68": bandage, "rgitem69": bandage, "xstarrok": starstone}
FAMILY = Family("charms", MODELS, SKINS, LOOKS, reach=1.5, shade=.5, thin=.02)

if __name__ == "__main__":
    run(FAMILY, __doc__)
