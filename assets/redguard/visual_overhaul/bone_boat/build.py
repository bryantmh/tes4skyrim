"""Build N'Gasta's bone boat: some great beast's back laid open, its ribs for a hull, flesh between them for a deck, its neck and tail for prow and stern."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from joinery import Joiner, loft, patchy
from organic import finer, smooth, tusk
from parts import sheet
from refine import unit
from remodel import Family, Look, run
from scans import Stuff
from skins import noise, step

BONE = Stuff("Concrete034", .6, relief=2.0, contrast=1.2, gloss=.35, hue=.25)
HIDE = Stuff("Ground048", .5, relief=1.6, contrast=.9, gloss=.25, hue=.2)
#: The middle of the boat across, and where its deck lies.
MIDDLE, DECK = 6.7, -50.5
#: Each rib's place along the boat, then its bend and its tip as (out, up) on the left and on the right.
RIBS = ((-247, (-80, -48), (-112, -13.4), (80, -49), (115.8, -13.4)), (-191, (-102, -41), (-132.6, -13.4), (103, -42), (127.4, -12)), (-134, (-112, -36), (-160, 2.6), (112, -37), (147.8, 2.6)),
        (-79, (-128, -29), (-176, 9.2), (128, -31), (163.8, 9.2)), (-23, (-128, -25), (-176, 18.6), (128, -26), (163.8, 18.6)), (33, (-112, -33), (-160, 9.2), (112, -34), (153.6, 9.2)), (89, (-112, -34), (-144, 1.8), (100, -35), (131.8, 1.8)))
#: Half the hull's width along the boat, from stern to prow, and how high its keel lies.
HULL = ((-276, 14, -58), (-271, 40, -62), (-247, 52, -64), (-215, 63, -64), (-60, 64, -64), (57, 64, -64), (100, 62, -63), (118, 50, -60), (134, 30, -56), (150, 13, -50))
#: The neck and the tail: (y, z), half the thickness and half the width of the backbone there.
NECK = (((MIDDLE, 128, -46), 7, 9), ((MIDDLE, 160, -36), 7.5, 10.5), ((MIDDLE, 184, -16), 7, 11), ((MIDDLE, 197, 8), 7.5, 9), ((MIDDLE, 193, 28), 8, 10), ((MIDDLE, 186, 46), 9, 10), ((MIDDLE, 178, 62), 9, 9), ((MIDDLE, 171.5, 76), 10, 8.5))
TAIL = (((MIDDLE, -262, -55), 6.5, 8.5), ((MIDDLE, -300, -53), 6, 7.6), ((MIDDLE, -350, -45), 6, 8), ((MIDDLE, -384, -27), 4.6, 6), ((MIDDLE, -402, -13), 3, 3.6), ((MIDDLE, -417.4, -.1), .4, .4))
ACROSS = (1, 0, 0)


def backbone(model, line, count, seed, wings=(0, 0, 0), least=2.0):
    """`count` vertebrae along the curve `line`: waisted bodies with a spine and two side knobs; `wings` are the knobs' reach at the ends and the middle."""
    fine, _ = finer(line, ACROSS, 6 * count + 1)
    for number in range(count):
        part = fine[6 * number:6 * number + 6]
        if part[0][2] < least:
            tusk(model, "bone", part + fine[6 * number + 6:], 12, seed + number, .05)
            return
        body = [(spot, thick * size, wide * size, across) for (spot, thick, wide, across), size in zip(part, (.62, .98, .84, .78, .86, 1.0))]
        body.append((part[-1][0] * .75 + part[-2][0] * .25 + (part[-1][0] - part[-2][0]) * .7, part[-1][1] * .6, part[-1][2] * .6, ACROSS))
        tusk(model, "bone", body, 12, seed + number, .06)
        place, thick, wide, _ = part[2]
        way = unit(part[4][0] - part[1][0])
        up = np.cross(ACROSS, way) * (1 if line is TAIL else -1)
        reach = np.interp(number / max(count - 1, 1), (0, .55, 1), wings) + wide * .45
        for side in (-1, 1):
            out = np.array(ACROSS, float) * side
            start = place + out * wide * .55
            tusk(model, "bone", [(start, thick * .42, thick * .5, way), (start + out * reach * .55 + up * thick * .12, thick * .3, thick * .38, way), (start + out * reach + up * thick * .3, thick * .32, thick * .4, way), (start + out * (reach + thick * .3) + up * thick * .34, .3, .3, way)], 8, seed + 40 + number, .08)
        tusk(model, "bone", [(place + up * thick * .5, .32 * wide, .5 * thick, way), (place + up * thick * 1.15 - way * thick * .15, .2 * wide, .42 * thick, way), (place + up * thick * 1.55 - way * thick * .4, .1 * wide, .2 * thick, way)], 8, seed + 80 + number, .08)


def rib(model, y, bend, tip, seed):
    """One rib, from the backbone over the deck's edge, broad as a blade there, up to its point."""
    side = np.sign(tip[0])
    stations = [((MIDDLE + 4 * side, y, DECK - .6), 3.2, 5.5), ((MIDDLE + 32 * side, y, DECK - 1.2), 3.0, 6.5), ((MIDDLE + 56 * side, y, DECK - 2.6), 5.5, 17), ((MIDDLE + 68 * side, y, DECK - 4.2), 6.6, 22),
                ((MIDDLE + bend[0], y, bend[1] - 1), 4.6, 13.2), ((MIDDLE + (bend[0] + tip[0]) / 2 + 3 * side, y, (bend[1] + tip[1]) / 2 - 3), 3.2, 7), ((MIDDLE + tip[0], y, tip[1]), .3, .4)]
    fine, _ = finer(stations, (0, 1, 0), 19)
    tusk(model, "bone", fine, 14, seed, .05)


def hull(model):
    """The body under the deck: hide drawn over the ribs' feet; and the deck of flesh that sags between them."""
    y = np.linspace(HULL[0][0], HULL[-1][0], 76)
    at, half, keel = np.array(HULL, float).T
    half, keel = np.interp(y, at, half), np.interp(y, at, keel)
    near = np.exp(-(np.abs(y[:, None] - [r[0] for r in RIBS]).min(1) / 13) ** 2)
    turn = np.linspace(0, np.pi, 15)
    loops = [np.column_stack([MIDDLE + w * np.cos(turn), np.full(15, along), DECK - 7 - (DECK - 7 - low) * np.sin(turn) ** .55 * (.86 + .14 * close)]) for along, w, low, close in zip(y, half, keel, near)]
    model.lay("hide", loft, np.array(loops), crease=50.0, tile=110.0)
    share = np.linspace(-1, 1, 25)
    wrinkle = noise((76, 25), (19, 4), 3, 6)
    sag = -3.4 * (1 - near)[:, None] * (1 - np.abs(share)[None] ** 3) * np.clip(np.abs(share)[None] * 5, .25, 1)
    ends = np.interp(y, (-276, -268, 132, 150), (6, 0, 0, 7))
    deck = np.dstack([MIDDLE + half[:, None] * share, np.broadcast_to(y[:, None], (76, 25)), DECK - .4 + sag + .7 * wrinkle + ends[:, None] - 7 * np.abs(share)[None] ** 10])
    rows = sheet(deck, deck[..., :2] / 120)
    rows = rows if rows[:, 5].mean() > 0 else sheet(deck[:, ::-1], deck[:, ::-1, :2] / 120)
    close = np.exp(-(np.abs(rows[:, 1:2] - [r[0] for r in RIBS]).min(1) / 12) ** 2)
    pale = np.maximum(close * .8, np.exp(-((rows[:, 0] - MIDDLE) / 13) ** 2))[:, None]
    model.add("flesh", rows, (1 - pale) * np.array((.82, .66, .62)) + pale)


def blade(model, stations, seed):
    """A broad flat bone, a shoulder blade or a fluke, through (place, half thickness, half width, way across)."""
    places = np.array([station[0] for station in stations], float)
    ways = np.array([station[3] for station in stations], float)
    at = np.r_[0, np.cumsum(np.linalg.norm(np.diff(places, axis=0), axis=1))]
    fine = np.linspace(0, at[-1], 15)
    curve, across = (np.column_stack([smooth(at, values[:, axis], fine) for axis in range(3)]) for values in (places, ways))
    sizes = [np.interp(fine, at, [station[k] for station in stations]) for k in (1, 2)]
    tusk(model, "bone", list(zip(curve, *sizes, across)), 16, seed, .05)


def boat(shell):
    """The whole boat."""
    model = Joiner(seed=51, vary=.05)
    hull(model)
    for number, (y, *sides) in enumerate(RIBS):
        rib(model, y, *sides[:2], 200 + number)
        rib(model, y, *sides[2:], 220 + number)
    backbone(model, (((MIDDLE, -262, DECK + 1), 4.6, 7.5), ((MIDDLE, -60, DECK + 1), 5.2, 8.4), ((MIDDLE, 128, DECK + 1.5), 4.6, 8)), 21, 300)
    for line in (NECK, TAIL):
        cord, _ = finer(line, ACROSS, 30)
        tusk(model, "hide", [(spot, .62 * thick, .62 * wide, way) for spot, thick, wide, way in cord], 10, 390)
    backbone(model, NECK, 11, 400, (2, 11, 1))
    backbone(model, TAIL, 9, 500, (1, 1, 0))
    for side in (-1, 1):
        wing = (((MIDDLE + 4 * side, 163, -32), 5.5, 14, (0, .5, .8)), ((MIDDLE + 26 * side, 163, -30), 5, 15, (0, .55, .8)), ((MIDDLE + 48 * side, 161, -24), 4, 12, (0, .5, .85)), ((MIDDLE + 68 * side, 155, -14), 2.4, 6, (0, .4, .9)), ((MIDDLE + 81 * side, 149, -6), .3, .4, (0, .4, .9)))
        blade(model, wing, 600 + side)
        fluke = (((MIDDLE + 3 * side, -366, -38), 3.6, 9, (0, 1, -.45)), ((MIDDLE + 14 * side, -370, -33), 3.4, 15, (0, 1, -.5)), ((MIDDLE + 26 * side, -372, -25), 2.8, 17, (0, 1, -.4)), ((MIDDLE + 36 * side, -368, -16), 2, 13, (0, 1, -.2)), ((MIDDLE + 42 * side, -364, -9), .4, 5, (0, 1, -.1)))
        blade(model, fluke, 610 + side)
    return model


def flesh(size=1024):
    """Raw flesh drawn tight: muscle fibers across the boat, pale sinew and dark wet hollows."""
    skin = patchy(HIDE, (196, 104, 80), (((220, 156, 126), .28, .6), ((136, 56, 38), .22, .55)), 7, size, .1, (9, 5), .8)
    fibers = noise((size, size), (90, 5), 3, 12)
    skin.color = np.clip(skin.color * (1 + .10 * fibers)[..., None], 0, 1)
    skin.height = .5 * skin.height + 1.8 * fibers
    skin.gloss = np.clip(.62 + .16 * step(-.5, .8, fibers), 0, 1).astype(np.float32)
    return skin


SKINS = {"bone": partial(patchy, BONE, (178, 146, 108), (((206, 178, 142), .25, .6), ((104, 72, 46), .24, .65), ((168, 104, 84), .12, .4)), 5, 1024, .35, (6, 6), 1.2),
         "hide": partial(patchy, HIDE, (100, 76, 48), (((66, 48, 32), .3, .6), ((138, 104, 70), .2, .5)), 6, 1024, .3, (6, 6), 1.0), "flesh": flesh}
LOOKS = {"bone": Look(glossiness=35, specular=.4), "hide": Look(glossiness=25, specular=.3), "flesh": Look(glossiness=70, specular=.9)}
FAMILY = Family("bone_boat", {"ncboat": boat}, SKINS, LOOKS, reach=34.0, shade=.7, thin=.2)

if __name__ == "__main__":
    run(FAMILY, __doc__)
