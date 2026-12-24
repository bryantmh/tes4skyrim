"""Build the goblin caverns' brazier of three swords, iron cages and their door and chain, rusted gate and jawbone throne."""
from functools import partial
from pathlib import Path
import sys

import numpy as np
from scipy.interpolate import PchipInterpolator

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import settled
from joinery import Joiner, loft, material, patchy, rivet
from organic import squared, through
from parts import sheet
from refine import unit
from remodel import Family, Look, run
from scans import Stuff
from setpiece import add_faces, boxed
from skins import noise

RUST = Stuff("Rust004", .35, relief=1.2, contrast=1.5, gloss=.22, hue=.6)
GILT = Stuff("Metal007", .6, relief=1.3, contrast=1.3, gloss=.55)
BONE = Stuff("Concrete034", .6, relief=1.6, contrast=1.3, gloss=.3, hue=.25)
WOOD = Stuff("Wood067", .5, relief=2.0, contrast=1.2, gloss=.2, hue=.2)
#: The brazier's swords as (point, pommel, middle of the guard, half the guard's reach).
SWORDS = (((32, 27, 42), (-40, -14.5, -41.5), (-10, 17, 0)), ((-44, 18, 42), (28.5, -23, -41.5), (-9.5, -17.5, 0)), ((4, -42, 42), (4, 42, -41.5), (19, 0, 0)))
#: The cage's bars as (x, y, foot, top, side its ridge looks to, whether the foot and the top are broken off).
BARS = ((-75, -86, -272, -15, 1, 0, 0), (-75, 86, -272, -15, -1, 0, 0), (6, -86, -272, -90, 1, 0, 1), (75, -86, -272, -15, 1, 0, 0), (75, 86, -272, -15, -1, 0, 0),
        (84, -17, -86, -15, -1, 1, 0), (84, 23, -272, -158, -1, 0, 1), (84, 41, -86, -15, 1, 1, 0))
#: The jaw from the end of its left branch to the chin: the outer and inner (x, y, z) of its upper edge, then of its lower.
JAW = (((-146, 32, 185), (-110, 32, 185), (-110, 118, 209), (-146, 118, 209)), ((-146, 65, 61), (-110, 65, 61), (-110, 127, 75), (-146, 127, 75)),
       ((-146, 82, 1), (-110, 82, 1), (-110, 135, -4), (-146, 135, -4)), ((-146, 68, -35), (-110, 68, -35), (-110, 138, -68), (-146, 138, -68)),
       ((-146, 39, -79), (-110, 39, -77), (-110, 86, -128), (-146, 86, -128)), ((-146, -13, -95), (-110, -13, -97), (-110, 1, -141), (-146, 1, -141)),
       ((-146, -52, -119), (-108, -52, -120), (-108, -37, -173), (-146, -37, -171)), ((-135, -99, -132), (-98, -64, -123), (-98, -50, -176), (-135, -85, -186)),
       ((-103, -119, -138), (-71, -74, -126), (-71, -60, -179), (-103, -104, -191)), ((-66, -130, -141), (-38, -89, -130), (-38, -75, -183), (-66, -116, -194)),
       ((-3, -136, -142), (-1, -92, -130), (-1, -78, -184), (-3, -122, -195)))


def sword(model, tip, butt, reach):
    """A crude sword standing on its pommel: a ridged blade nicked along its edges, a knobbed guard and a flared grip."""
    tip, butt, reach = (np.array(v, float) for v in (tip, butt, reach))
    way, long = unit(tip - butt), np.linalg.norm(tip - butt)
    wide = unit(reach - way * (reach @ way))
    out = np.cross(way, wide)
    place = lambda at, a, b: butt + way * at + wide * a + out * b
    places = np.r_[18, np.linspace(22, long * .83, 22), np.linspace(long * .86, long, 6)]
    loops = []
    for at in places:
        near = np.clip((long - at) / (long * .17), .02, 1)
        left, right = 5 * near - model.rng.uniform(0, .45, 2) * near
        thick = 1.5 * near ** .5
        loops.append([place(at, a, b) for a, b in ((-left, 0), (-left * .8, .6 * thick), (0, thick), (right * .8, .6 * thick), (right, 0), (right * .8, -.6 * thick), (0, -thick), (-left * .8, -.6 * thick))])
    model.lay("gold", loft, loops, crease=24.0, tile=60)
    turn = 2 * np.pi * np.arange(12) / 12
    grip = ((-.6, 4.4, 1.9), (0, 5.2, 2.5), (1.2, 5.4, 2.7), (3.4, 4.5, 2.5), (5, 3.2, 2.3), (5.6, 3.5, 2.5), (6.2, 3.1, 2.2), (8.6, 2.8, 2.1), (9.2, 3.2, 2.4), (9.8, 2.8, 2.1), (12, 2.8, 2.1), (12.6, 3.2, 2.4), (13.2, 2.8, 2.1), (19, 2.9, 2.2))
    round_ = lambda t: np.sign(t) * np.abs(t) ** .75
    model.lay("gold", loft, [[place(at, a * round_(np.cos(t)), b * round_(np.sin(t))) for t in turn] for at, a, b in grip], crease=40.0, tile=40)
    half = np.linalg.norm(reach) + 2.5
    bar = [(-1, 1.6), (-.98, 3.0), (-.9, 4.0), (-.8, 3.7), (-.74, 2.4), (-.5, 2.5), (-.3, 2.9), (-.22, 4.2), (0, 4.9)]
    bar = bar + [(-a, r) for a, r in bar[-2::-1]]
    model.lay("gold", loft, [[place(17.5 + r * np.cos(t), a * half, .85 * r * np.sin(t)) for t in turn] for a, r in bar], crease=45.0, tile=40)


def brazier(shell):
    """Three crossed swords holding a six-sided bowl, bosses round its side, hollowed for the fire."""
    model, turn = Joiner(seed=6, vary=.06), np.linspace(0, 2 * np.pi, 37)
    for one in SWORDS:
        sword(model, *one)
    edge = np.cos(np.pi / 6) / np.cos((turn + np.pi / 6) % (np.pi / 3) - np.pi / 6)
    line = ((18, .1, 0), (18, 16.5, 1), (18.8, 17.6, 1), (23, 24.5, 1), (24, 25.6, 1), (24.8, 25.2, 1), (28, 27.2, 1), (28.6, 28.4, 1), (29.8, 28.6, 1), (30.2, 27.6, 1), (29.8, 25.2, .7), (28.6, 24.2, .4), (26.6, 20, .1), (25.6, 12, 0), (25.4, .1, 0))
    spots = np.array([np.column_stack([-3.5 + (r := wide * (1 + (edge - 1) * six)) * np.cos(turn), 3 + r * np.sin(turn), np.full(37, z) + .15 * np.sin(5 * turn + z)]) for z, wide, six in line])
    spots[:, -1] = spots[:, 0]
    long = np.r_[0, np.cumsum(np.linalg.norm(np.diff(spots[:, 0], axis=0), axis=1))]
    model.add("gold", sheet(spots, np.dstack(np.broadcast_arrays(turn[None] / np.pi, long[:, None] / 60)), flip=True))
    for i in range(6):
        for share in (.25, .5, .75):
            a, b = (np.array((np.cos(k * np.pi / 3), np.sin(k * np.pi / 3))) for k in (i, i + 1))
            flat = a + (b - a) * share
            model.add("gold", rivet((-3.5 + 26.2 * flat[0], 3 + 26.2 * flat[1], 26.5), unit(np.r_[(a + b) / 2, -.45]), 1.5, 10), 1.1)
    return model


def plate(model, low, high):
    """A thick iron plate between two corners, rivets along its narrow sides."""
    model.box("rust", low, high, 0, bevel=2.2, stations=9, worn=.45, tile=150)
    low, high = np.array(low, float), np.array(high, float)
    thin = int((high - low).argmin())
    for axis in {0, 1, 2} - {thin}:
        other = 3 - thin - axis
        for spot in np.linspace(low[axis] + 13, high[axis] - 13, round((high[axis] - low[axis]) / 26)):
            for face in (0, 1):
                at = np.empty(3)
                at[axis], at[thin], at[other] = spot, (low[thin] + high[thin]) / 2, (low, high)[face][other]
                model.rivets("stud", [at], np.eye(3)[other] * (2 * face - 1), 2.6)


def cage(shell):
    """The broken cage: plates for its roof and floor, a torn back plate hanging from it, angled bars with rivets."""
    model = Joiner(seed=9, vary=.08)
    for low, high in (((-104, -96, -16), (104, 96, 0)), ((-96, -104, -288), (96, 104, -272)), ((-96, 88, -520), (96, 104, -284))):
        plate(model, low, high)
    for x, y, foot, top, look, *broken in BARS:
        bar(model, (x, y), foot, top, (0, look), broken)
    return model


def pen(near, bars, shell):
    """A whole cage from x = `near` to 96: a roof and a floor held apart by `bars`; the larger one has a plate for its back."""
    model = Joiner(seed=12, vary=.08)
    for foot in (-288, -16):
        plate(model, (near, -96, foot), (96, 96, foot + 16))
    if near == -96:
        plate(model, (80, -96, -273), (96, 96, -15))
    for spot in bars:
        bar(model, spot, -273, -15, (1, 0), (0, 0))
    return model


def cage_door(shell):
    """A cage's door: one thick riveted plate."""
    model = Joiner(seed=13, vary=.08)
    plate(model, shell.points.min(0), shell.points.max(0))
    return model


def chain(shell):
    """The chain a cage hangs by, its links forged of round iron."""
    model = Joiner(seed=14, vary=.1)
    model.chain("iron", (0, 0, -107), (0, 0, 107), 1.5, 9.0, 5.4)
    return model


def bar(model, spot, foot, top, out, broken):
    """A cage's bar at `spot`, three-sided, its ridge pointing `out`; an end that is broken off is torn and thinned."""
    out, side = np.array(out, float), np.array((abs(out[1]), abs(out[0])), float)
    section = np.array(((-9, -8.2), (-7.6, -9), (7.6, -9), (9, -8.2), (1.2, 8.6), (-1.2, 8.6))) @ np.array((side, out))
    places, loops = np.linspace(foot, top, max(4, round((top - foot) / 18))), []
    for i, z in enumerate(places):
        size, tear = 1 + model.rng.uniform(-.035, .035, (6, 1)), np.zeros(6)
        for end, torn in zip((0, len(places) - 1), broken):
            if torn and i == end:
                tear, size = np.array((6, -5, 3, -7, 8, -2)) * (1 if end else -1), size * .72
        loops.append(np.column_stack([section * size + spot, z + tear]))
    model.lay("rust", loft, loops, crease=35.0, tile=110)
    model.rivets("stud", [(*(spot - 9 * out), z) for z in np.arange(foot + 14, top - 9, 27)], (*-out, 0), 2.4)
    slope = unit(np.array((17.6, 7.8)))
    for z in np.arange(foot + 27, top - 9, 54):
        for hand in (-1, 1):
            model.rivets("stud", [(*(spot + hand * 5.1 * side), z)], (*(hand * slope[0] * side + slope[1] * out), 0), 2.0)


def front(shell, x, z):
    """The nearest y at which a line along +y through (x, z) meets `shell`, or None."""
    a, b, c = (shell.points[shell.faces[:, k]] for k in range(3))
    area = (b[:, 0] - a[:, 0]) * (c[:, 2] - a[:, 2]) - (c[:, 0] - a[:, 0]) * (b[:, 2] - a[:, 2])
    with np.errstate(divide="ignore", invalid="ignore"):
        v = ((x - a[:, 0]) * (c[:, 2] - a[:, 2]) - (c[:, 0] - a[:, 0]) * (z - a[:, 2])) / area
        w = ((b[:, 0] - a[:, 0]) * (z - a[:, 2]) - (x - a[:, 0]) * (b[:, 2] - a[:, 2])) / area
        y = a[:, 1] + v * (b[:, 1] - a[:, 1]) + w * (c[:, 1] - a[:, 1])
    hit = (np.abs(area) > 1e-6) & (v >= 0) & (w >= 0) & (v + w <= 1)
    return y[hit].min() if hit.any() else None


def gate(shell):
    """The rusted gate: the source's frame, band and bars rounded and pitted, with studs along them."""
    model, shell = Joiner(seed=2, vary=.08), boxed(settled(shell), tuple(np.unique(shell.page)), "rust", 110.0)
    fine = shell.rounded(52, 1.1, 6, .15).softened(2, .4, 35)
    rough, spots = noise((256, 256), (6, 6), 2, 7), fine.points[fine.faces].reshape(-1, 3)
    at = (spots[:, ::2] * 1.5).astype(int) % 256
    add_faces(model, fine.displaced(.35 * rough[at[:, 0], at[:, 1]]), 50, .08)
    rim = np.array(((-167, -88), (-163, -14), (-145, 17), (-131, 59), (-78, 88), (-36, 59), (-20, 29), (-5, -58), (-16, -88), (-167, -88)), float)
    lines = [(a, b) for a, b in zip(rim, rim[1:])] + [(np.array((x, -80.0)), np.array((x, 80.0))) for x in (-138, -108, -78, -48)]
    for a, b in lines:
        for share in np.linspace(0, 1, max(2, round(np.linalg.norm(b - a) / 23)), endpoint=False):
            x, z = a + (b - a) * share
            y = front(shell, x, z)
            if y is not None:
                model.rivets("stud", [(x, y - .2, z)], (0, -1, 0), 2.3)
    return model


def jaw(model):
    """The jawbone: both branches and the chin as one bone, hollow-ended, with its teeth and two tusks."""
    half = np.array(JAW, float)
    whole = np.concatenate([half, half[-2::-1][:, [1, 0, 3, 2]] * (-1, 1, 1)])
    whole[len(half):] = whole[len(half):][:, [1, 0, 3, 2]]
    along = np.r_[0, np.cumsum(np.linalg.norm(np.diff(whole.mean(1), axis=0), axis=1))]
    corners = PchipInterpolator(along, whole)(np.linspace(0, along[-1], 91))
    turn, (u, v) = 2 * np.pi * np.arange(12) / 12, squared(24, .45)
    lump = noise((91, 24), (9, 4), 2, 5)
    ends = np.minimum(np.arange(91), np.arange(91)[::-1])
    size = (1 + .05 * (lump - lump.mean()) / lump.std()) * np.interp(ends, (0, 1, 2), (.8, .96, 1))[:, None]
    u, v = u[None] * size, v[None] * size
    branch = np.interp(np.abs(np.arange(91) - 45), (20, 26, 40, 43), (0, 1, 1, 0))[:, None]
    u = u * (1 - .34 * branch * np.clip(1 - 1.5 * v ** 2, 0, 1))
    loops = through(corners, u, v)
    for end in (0, -1):
        loops[end, :, 2] -= 24 * (1 - np.abs(v[end]) ** 1.5)
    model.lay("bone", loft, loops, crease=60.0, tile=230)
    ridge = corners[:, :2].mean(1)
    for i in np.linspace(30, 60, 23):
        here, ahead = (np.array([np.interp(at, np.arange(91), ridge[:, axis]) for axis in range(3)]) for at in (i, i + 1))
        if abs(abs(here[0]) - 116) > 17 or here[1] > -45:
            tooth(model, here, unit(ahead - here), model.rng.uniform(5.6, 7.2), model.rng.uniform(9, 15))
    for side in (-1, 1):
        base = np.array((side * 119.0, -78, -138))
        rings = ((0, 0, 0, 25, 18), (0, 1, 16, 23, 16), (-1, 3, 38, 18, 12.5), (-3, 5, 62, 11.5, 8), (-4.6, 5.5, 84, 5, 3.6), (-5, 5, 97, .7, .6))
        model.lay("tooth", loft, [[base + (side * x + b * np.cos(t), y + a * np.sin(t), z) for t in turn] for x, y, z, a, b in rings], crease=60.0, tile=120)


def tooth(model, spot, way, half, high):
    """A worn molar at `spot`, `half` across along `way`: a waisted crown with a hollow top."""
    side, turn = unit(np.cross(way, (0, 0, 1))), 2 * np.pi * np.arange(10) / 10
    x, y = (half * np.sign(t) * np.abs(t) ** .7 for t in (np.cos(turn), 1.25 * np.sin(turn)))
    lean = model.rng.uniform(-.14, .14, 2)
    rings = ((-8, .8), (0, .82), (high * .55, 1.05), (high * .9, .98), (high, .8), (high - 1.6, .35))
    model.lay("tooth", loft, [spot + np.array((0, 0, z)) + (way * lean[0] + side * lean[1]) * z + s * (x[:, None] * way + y[:, None] * side) for z, s in rings], crease=50.0, tile=90)


def throne(shell):
    """A giant jawbone standing on a floor of rough boards."""
    model = Joiner(seed=11, vary=.1)
    for i in range(8):
        low, high = 1 + 17.9 * i, 1 + 17.9 * (i + 1) - .8
        left, right, worn = model.rng.uniform(0, (4, 4, .6))
        model.box("wood", (-154 + left, low, -151), (154 - right, high, -143 - worn), 0, bevel=1.3, stations=7, worn=.5)
    jaw(model)
    return model


SKINS = {"iron": partial(patchy, RUST, (66, 60, 58), (((98, 54, 30), .2, .6),), 6, 256, .2), "rust": partial(patchy, RUST, (88, 62, 52), (((108, 56, 28), .22, .7), ((44, 36, 34), .3, .85), ((96, 94, 90), .1, .6)), 1, 1024, .15, (4, 4)), "stud": partial(material, RUST, (128, 116, 104), 2, 256), "gold": partial(patchy, GILT, (168, 110, 26), (((84, 50, 14), .34, .75), ((44, 28, 12), .14, .8), ((206, 158, 52), .14, .6)), 3, 1024, .3, (7, 7), 1.5),
         "bone": partial(patchy, BONE, (178, 160, 122), (((112, 86, 64), .34, .6), ((44, 36, 34), .15, .75)), 4, 2048, .4, (6, 8), 1.7), "tooth": partial(patchy, BONE, (186, 170, 132), (((104, 80, 56), .3, .5),), 5, 512, .3, (3, 3), 1.6), "wood": partial(material, WOOD, (74, 38, 26), 6)}
IRON, DULL = Look(True, glossiness=22, specular=.45), Look(glossiness=26, specular=.25)
LOOKS = {"rust": IRON, "iron": IRON, "stud": IRON, "gold": Look(True, glossiness=50, specular=1.0, mirror=.5), "bone": DULL, "tooth": Look(glossiness=40, specular=.4), "wood": Look(glossiness=16, specular=.2)}
MODELS = {"cv_brazr": brazier, "cv_cage2": cage, "cv_cage3": partial(pen, -96, ((-78, -28), (-78, 24), (-76, -82), (-76, 82), (-18, -82), (-18, 82), (40, -82), (40, 82))),
          "newcage": partial(pen, -80, ((-60, -82), (-60, 82), (56, -82), (56, 82))), "cv_cageb": cage_door, "cv_cgchn": chain, "cv_dor05": gate, "cv_skul2": throne}
FAMILY = Family("goblin_pieces", MODELS, SKINS, LOOKS, reach=30.0, shade=.6, thin=(.25, .8, 1.6, 1.6))

if __name__ == "__main__":
    run(FAMILY, __doc__)
