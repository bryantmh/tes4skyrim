"""Build the crane and scaffolds outside the palace: hewn timbers, plank floors, the lift cage, the counterweight, chain and hook."""
from functools import partial
from pathlib import Path
import sys

import numpy as np
from shapely.geometry import Polygon

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from joinery import Joiner, box, loft, material, shaped
from openings import outline_of, parts_of, rectangle
from parts import lathe, resampled, sweep
from refine import Shell, crosses, unit
from remodel import Family, Look, run
from scans import Stuff, surface
from setpiece import add_faces, boxed, pushed
from timbers import decked, framed, hewn, rimmed

OAK = Stuff("Wood062", .5, relief=2.2, contrast=1.15, gloss=.18)
OLD = Stuff("Wood067", .5, relief=2.4, contrast=1.2, gloss=.14, hue=.3)
IRON = Stuff("Metal023", .5, relief=1.6, contrast=.9, gloss=.42, hue=.3)
STONE = Stuff("Rock030", relief=3.0, contrast=1.1, gloss=.14, hue=.2)
#: The forked prop's timbers: the places each runs through and its thickness there.
LIMBS = ((((0, 32, -500), (0, 46, -320)), (62, 58)), (((0, 44, -380), (-24, 62, -232), (-112, 96, 56), (-48, -48, 400)), (46, 46, 42, 36)),
         (((4, 48, -380), (24, 84, -100), (62, 158, 184), (104, 176, 296), (128, 96, 600)), (48, 46, 40, 36, 32)), (((2, 42, -390), (160, -160, 600)), (54, 34)),
         (((-60, -40, 386), (128, -160, 600)), (32, 32)), (((-40, -56, 386), (-112, 64, 512)), (32, 32)), (((-44, -36, 388), (-96, -176, 568)), (32, 32)),
         (((-58, -58, 401), (116, 188, 294)), (32, 32)), (((-124, 92, 46), (84, 170, 236)), (32, 32)))
#: The corners of a six-sided foot or tub one unit in radius, as the source turns them.
SIX = np.column_stack([np.sin(np.radians(np.arange(6) * 60)), np.cos(np.radians(np.arange(6) * 60))])


def tub(shell):
    """The mast's step: a six-sided curb of upright planks round a sunken floor, a mitered rim board on each side."""
    model = Joiner(seed=1, vary=.1)
    outer, inner = SIX * 71.5, SIX * 48.5
    for a, b, c, d in zip(outer, np.roll(outer, -1, 0), np.roll(inner, -1, 0), inner):
        way = (b - a) / 6
        for number in range(6):
            left, right = a + way * (number + .002), a + way * (number + .998)
            sunk = 1 - 4.5 / 62
            model.lay("dark", shaped, (left, right, right * sunk, left * sunk), 0, 47.6, 2, bevel=.6)
        foot, top, low, under = [np.array([(*one, z), (*two, z)]) for one, two, z in ((a * 1.012, b * 1.012, 46.5), (a * 1.012, b * 1.012, 52), (d, c, 44.4), (d, c, 38))]
        model.lay("dark", hewn, np.stack([foot, top, low, under], 1), bevel=1.0, worn=.25)
        model.lay("dark", hewn, np.array([[(*one, 32), (*one, 40), (*(one * .9), 40), (*(one * .9), 32)] for one in (d, c)]), bevel=.6, worn=.2)
    decked(model, "dark", Polygon(inner * .99), 27, 32.4, 11.0, 1, 200, seed=4)
    return model


def mast(shell):
    """The crane's mast: a tapering six-sided spar standing on a stepped foot of the same timber."""
    model = Joiner(seed=2, vary=.05)
    for sizes, bevel in ((((-288, 36), (-264, 48)), 1.4), (((-264, 48), (-256, 72)), .8), (((-256, 72), (-224, 72)), 2.4), (((-224, 71), (-216, 30)), .8)):
        (low, small), (high, large) = sizes
        rim = np.array([(low, small - bevel), (low + bevel * .6, small), (high - bevel * .6, large), (high, large - bevel)])
        model.lay("red", loft_six, rim, crease=30.0)
    places = np.linspace(-218, 288, 12)
    radius = np.interp(places, (-216, 288), (29.6, 18))
    rim = np.column_stack([np.r_[places[:-1], 286, 288], np.r_[radius[:-1], radius[-1], radius[-1] - 2]])
    model.lay("mast", hexed, rim)
    return model


def loft_six(rim, seed, crease):
    """A six-sided plate through the (z, radius) `rim`, its grain level."""
    return loft([[(*(spot * size), z) for spot in SIX] for z, size in rim], seed, turned=True, crease=crease)


def hexed(rim, seed):
    """A six-sided spar through the (z, radius) `rim`: chamfered arrises, sides a little uneven, its grain upright."""
    rng, loops = np.random.default_rng(seed), []
    for z, size in rim:
        corners, after = SIX * size, np.roll(SIX, -1, 0) * size
        ring = np.stack([corners + (after - corners) * .1, corners + (after - corners) * .9], 1).reshape(-1, 2)
        loops.append(np.column_stack([ring * (1 + rng.uniform(-.012, .012, (12, 1))), np.full(12, z)]))
    return loft(loops, seed, crease=25.0)


def block(low, high):
    """A plain box of the weights' stone."""
    spots = np.array([[(low, high)[i >> axis & 1][axis] for axis in range(3)] for i in range(8)], float)
    faces = np.array([(0, 2, 1), (1, 2, 3), (4, 5, 6), (5, 7, 6), (0, 1, 4), (1, 5, 4), (2, 6, 3), (3, 6, 7), (0, 4, 2), (2, 4, 6), (1, 3, 5), (3, 7, 5)])
    return boxed(Shell(spots, faces, np.zeros((12, 3, 2)), np.full(12, "127_4")), ["127_4"], "127_4", 128.0)


def weight(shell, size=2.0, wear=.5):
    """A block of the source's own stone: chipped arrises and a rough face."""
    fine = shell.split(16).softened(2, wear, 40)
    return pushed(fine, shell, SKINS, {"127_4": size})


def boom(shell):
    """The crane's arm: two tapering beams in an iron strap, their feet let into the counterweight."""
    model = Joiner(seed=3, vary=.05)
    add_faces(model, weight(shell.on("127_4"), 3.0), 44, .05)
    for side in (-1, 1):
        rings = [[(side * x, y, z) for x, z in ((far, -tall), (far, tall), (near, tall), (near, -tall))]
                 for y, far, near, tall in ((-134, 56, 24, 23), (40, 56, 24, 22), (64, 48, 24, 21), (256, 34, 14, 19), (640, 12, 4, 16))]
        model.lay("pale", hewn, np.array(rings, float), bevel=2.4, worn=.35)
    strap = np.array([(-54, 52, 0), (-54, 52, 23), (54, 52, 23), (54, 52, -23), (-54, 52, -23), (-54, 52, 0)], float)
    for start, end in zip(strap, strap[1:]):
        flat = start[2] == end[2]
        model.lay("iron", box, np.minimum(start, end) - (1.6 if flat else 1.0, 12, .9), np.maximum(start, end) + (1.6 if flat else 1.0, 12, .9), 0 if flat else 2, bevel=.5, worn=.1)
    for z in (-1, 1):
        model.rivets("iron", [(x, y, z * 23.9) for x in (-40, 40) for y in (46, 58)], (0, 0, z), 2.0)
    return model


def hook(shell):
    """The crane's chain, the iron block it is made fast to, and the forged hook under it."""
    model = Joiner(seed=4, vary=.03)
    model.chain("iron", (0, 0, -57), (0, 0, 8), 1.15, 5.4, 3.3)
    model.add("iron", lathe((0, 0, 0), (0, 0, 1), ((-72, 0), (-72, 4.6), (-71, 5.4), (-66, 8.6), (-64.8, 9.4), (-63.2, 9.4), (-62, 8.6), (-57, 5.4), (-56, 4.6), (-56, 0)), 6, (.6, 40.0)))
    line = np.array([(0, 0, -70), (0, .4, -74), (0, 6, -80), (0, 13, -87), (0, 14.4, -93), (0, 10, -100.5), (0, 2, -104.4), (0, -6, -102), (0, -11.6, -96), (0, -14.6, -88.5)], float)
    path = resampled(line, 25)
    share = np.linspace(0, 1, 25)
    model.add("iron", sweep(path, np.interp(share, (0, .1, .5, .8, .96, 1), (3.0, 3.4, 4.6, 3.6, 1.5, .5)), 10, (.5, 40.0), (1, 0, 0)))
    return model


def hung_weight(shell):
    """The block that is lifted: stone, slung by four chains from staples to one ring."""
    model = Joiner(seed=5, vary=.03)
    add_faces(model, weight(block((-64, -64, -107), (64, 64, -43)), .4, .12), 44, .05)
    turn = np.linspace(0, 2 * np.pi, 25)
    model.add("iron", sweep(np.column_stack([9 * np.cos(turn), 0 * turn, 9 * np.sin(turn)]), 1.9, 8, (.4, 40.0)))
    for x, y in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        foot, side = np.array((58.0 * x, 58.0 * y, -42)), np.array((y, x, 0.0))
        model.chain("iron", foot + (0, 0, 1.6), (1.2 * x, 1.2 * y, -10.6), .85, 3.9, 2.4)
        bend = np.linspace(0, np.pi, 8)
        model.add("iron", sweep(np.array([foot + side * 3.2 * np.cos(a) + (0, 0, 3.6 * np.sin(a) - 1.5) for a in bend]), 1.0, 6, (.2, 40.0)))
    return model


def flat_floor(shell, page="129_0"):
    """(the faces of `shell` that are not its floor, the floor's outline, its underside and its top)."""
    part = np.isin(shell.page, page)
    looks = unit(crosses(shell.points, shell.faces))
    level = part & (np.abs(looks[:, 2]) > .95)
    heights = shell.points[shell.faces[level]][:, :, 2]
    tops = shell.points[shell.faces[part & (looks[:, 2] > .95)]][:, :, 2].mean(1)
    return shell.pick(~part), outline_of(shell.pick(level), 2), heights.min(), tops.min()


def curbs(shell, floor, page="129_0"):
    """The outlines of the timbers standing on the floor's edge, seen from above."""
    tops = shell.points[shell.faces][:, :, 2]
    raised = (shell.page == page) & (tops.min(1) > floor + 40) & (unit(crosses(shell.points, shell.faces))[:, 2] > .3)
    return outline_of(shell.pick(raised), 2) if raised.any() else Polygon()


def limb(path, sizes, seed=0, **how):
    """A squared timber following the bent `path`, `sizes` thick at each of its places."""
    path = np.asarray(path, float)
    side = unit(np.cross(path[-1] - path[0], (0, 1, 0)))
    ahead = unit(np.gradient(path, axis=0))
    up = np.cross(side, ahead)
    across = np.cross(ahead, unit(up))
    corner = np.array([(-1, -1), (1, -1), (1, 1), (-1, 1)]) / 2
    rings = path[:, None] + np.reshape(sizes, (-1, 1, 1)) * (corner[None, :, :1] * across[:, None] + corner[None, :, 1:] * unit(up)[:, None])
    return hewn(rings, seed, **how)


def prop(shell):
    """The forked prop: a trunk on a spreading foot, three limbs growing out of it, and the braces lashed between them."""
    model = Joiner(seed=11, vary=.1)
    foot = [[(x, y + 32, z) for x, y in ((-a, -a), (a, -a), (a, a), (-a, a))] for a, z in ((96, -640), (64, -560), (40, -500), (33, -470))]
    model.lay("post", hewn, np.array(foot, float), bevel=4.0)
    for path, sizes in LIMBS:
        model.lay("post" if sizes[0] > 34 else "brace", limb, path, sizes, bevel=3.0)
    return model


def scaffold(shell):
    """A tower or trestle: every timber hewn."""
    model = Joiner(seed=6, vary=.12)
    for page, skin in (("129_0", "post"), ("127_1", "brace")):
        if page in shell.page:
            framed(model, skin, shell.on(page), .97)
    return model


def platform(shell, along=0):
    """A floor of planks under a frame of timbers."""
    model = Joiner(seed=7, vary=.12)
    frame, shape, low, high = flat_floor(shell)
    framed(model, "brace", frame)
    decked(model, "post", shape, high - 9, high, 26.0, along, 260.0, seed=2)
    curb = curbs(shell, high)
    rimmed(model, "post", (shape if curb.is_empty else curb.union(shape)).buffer(-1.5, join_style=2), low, high - 9)
    for ring in parts_of(curb.buffer(-.5, join_style=2)):
        model.lay("post", shaped, ring, high - 9, high + 71, 2, bevel=2.0)
    return model


def cage(shell):
    """The lift: a tub of old planks between corner posts bent in to one block, with rails nailed across."""
    model, rails = Joiner(seed=8, vary=.12), shell.on("132_0")
    framed(model, "red", rails.pick(rails.points[rails.faces][:, :, 2].min(1) < 150))
    model.box("red", (-17, -17, 159), (17, 17, 176), 0, bevel=1.6)
    for x, y in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
        rings = [[(x * (a - 16 * i), y * (b - 16 * j), z) for i, j in ((0, 0), (1, 0), (1, 1), (0, 1))] for a, b, z in ((128, 120, -176), (128, 120, -30), (112, 104, 64), (16, 16, 166))]
        model.lay("old", hewn, np.array(rings, float), bevel=1.4, worn=.4)
    decked(model, "old", rectangle(-126, -118, 126, 118), -176, -161, 22.0, 0, 300.0, seed=1)
    looks = unit(crosses(shell.points, shell.faces))
    for axis, half in ((1, 120), (0, 128)):
        for side in (-1, 1):
            on = np.abs(shell.points[shell.faces][:, :, axis] - side * half).max(1) < 1
            across = 248 - half - 15
            wall = outline_of(shell.pick((looks[:, axis] * side > .95) & on & (shell.page == "125_6")), axis).intersection(rectangle(-across, -174, across, 0))
            boards(model, wall, axis, side * (half - 7))
    return model


def boards(model, wall, axis, middle):
    """Level boards filling the outline `wall` on the side of the cage at `middle` on `axis`."""
    low, high = wall.bounds[1], wall.bounds[3]
    edges = np.linspace(low, high, round((high - low) / 21) + 1)
    for bottom, top in zip(edges, edges[1:]):
        lean = model.rng.uniform(-.8, .8)
        for ring in parts_of(wall.intersection(rectangle(-200, bottom + .4, 200, top - .4))):
            model.lay("old", shaped, ring, middle - 3.4 + lean, middle + 3.4 + lean, axis, bevel=.8)


def ramp(shell):
    """The sagging gangway: planks across three bearers, worn round at their edges."""
    model = Joiner(seed=9, vary=.13)
    x = np.unique(shell.points[:, 0])
    low, high = (np.array([pick(shell.points[shell.points[:, 0] == at, 2]) for at in x]) for pick in (np.min, np.max))
    for y in (-88, 0, 88):
        rings = np.array([[(at, y - 9, under), (at, y + 9, under), (at, y + 9, over - 7), (at, y - 9, over - 7)] for at, under, over in zip(x, low, high)])
        model.lay("dark", hewn, rings, bevel=1.4)
    edges = np.linspace(x[0], x[-1], 24)
    for left, right in zip(edges, edges[1:]):
        middle, reach = (left + right) / 2, model.rng.uniform(-3, 0, 2)
        up = np.interp(middle, x, high)
        slope = (np.interp(right, x, high) - np.interp(left, x, high)) / (right - left)
        model.board("plank", (middle, -128 - reach[0], up - 3.6), (middle, 128 + reach[1], up - 3.6), right - left - .7, 7, up=(-slope, 0, 1), bevel=1.0, stations=3)
        model.rivets("iron", [(middle + s * 3.4, y, up + s * 3.4 * slope) for y in (-88, 0, 88) for s in (-1, 1)], (-slope, 0, 1), 1.0)
    return model


SKINS = {"127_4": partial(surface, "127_4", STONE, blur=3.0, form=.7), "iron": partial(material, IRON, (44, 44, 47), 3, 512, .3),
         "dark": partial(material, OLD, (52, 29, 21), 4, 1024, .3), "red": partial(material, OAK, (88, 48, 31), 5, 1024, .3),
         "mast": partial(material, OAK, (98, 54, 32), 6, 1024, .25), "pale": partial(material, OAK, (134, 101, 66), 7, 1024, .25),
         "post": partial(material, OAK, (84, 45, 30), 8, 1024, .3), "brace": partial(material, OAK, (92, 43, 23), 9, 1024, .25),
         "old": partial(material, OLD, (62, 54, 35), 10, 1024, .4), "plank": partial(material, OAK, (72, 38, 26), 11, 1024, .3)}
LOOKS = dict.fromkeys(SKINS, Look(glossiness=22, specular=.25)) | {"iron": Look(glossiness=50, specular=.8)}
WORKS = {"pelever0": tub, "pelever1": mast, "pelever2": boom, "pelever3": hook, "pelever4": hung_weight, "pelift02": platform,
         "pelift03": cage, "pelift04": prop, "pelift05": platform, "pelift06": ramp, **dict.fromkeys(("pelift00", "pelift01", "pelift07"), scaffold)}
FAMILY = Family("palace_lift", WORKS, SKINS, LOOKS, reach=40.0, shade=.6)

if __name__ == "__main__":
    run(FAMILY, __doc__)
