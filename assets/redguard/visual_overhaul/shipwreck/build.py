"""Build the shipwreck's two pieces: curved oak ribs with the strakes still nailed to them, every torn end splintered."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from joinery import Joiner, loft, material
from parts import resampled
from remodel import Family, Look, run
from scans import Stuff

OAK = Stuff("Wood062", .5, relief=3.6, contrast=2.1, gloss=.12, hue=.35)
#: A rib from its foot to its head as (y, z) inside and outside the hull.
INSIDE = ((-60, -92.4), (-31, -75), (0, -56), (25, -19), (35, 14), (37, 44), (37, 81))
OUTSIDE = ((-58, -94), (-12, -94), (25, -69), (50, -31), (60, 8), (62, 44), (50, 94))
#: The hull's outer line from the keel up, which the strakes lie on, and how thick they are.
HULL, THICK = ((-14, -94), (6, -82), (25, -69), (39, -51), (50, -31), (57, -8), (61, 18), (62, 44)), 11.0


def smooth(line, count):
    """`line` as `count` places on an even curve through it."""
    line = np.asarray(line, float)
    at = np.linspace(0, 1, len(line))
    fine = np.linspace(0, 1, 6 * count)
    rounded = np.column_stack([np.interp(fine, at, line[:, i]) for i in range(2)])
    kernel = np.hanning(11) / np.hanning(11).sum()
    padded = np.concatenate([np.repeat(rounded[:1], 5, 0), rounded, np.repeat(rounded[-1:], 5, 0)])
    curve = np.column_stack([np.convolve(padded[:, i], kernel, "valid") for i in range(2)])
    curve[0], curve[-1] = line[0], line[-1]
    return resampled(curve, count)


def rib(model, left, side, share=1.0):
    """A rib 25 wide from x = `left`, broken off at `share` of its length."""
    inner, outer = smooth(INSIDE, 15), smooth(OUTSIDE, 15)
    count = max(4, round(15 * share))
    loops, rng = [], model.rng
    for number, (a, b) in enumerate(zip(inner[:count], outer[:count])):
        way = (b - a) / max(np.linalg.norm(b - a), 1e-6)
        bevel = min(2.2, .18 * np.linalg.norm(b - a))
        ring = [(left + bevel, a), (left + 25 - bevel, a), (left + 25, a + way * bevel), (left + 25, b - way * bevel), (left + 25 - bevel, b), (left + bevel, b), (left, b - way * bevel), (left, a + way * bevel)]
        loops.append([(x + rng.uniform(-.5, .5), side * p[0] + rng.uniform(-.4, .4), p[1]) for x, p in ring])
    loops = np.array(loops)
    if share < 1:
        way = (loops[-1] - loops[-2]) / np.linalg.norm(loops[-1] - loops[-2], axis=1)[:, None]
        loops = np.concatenate([loops, loops[-1:] + way * rng.uniform(3, 22, (len(way), 1)) + (loops[-1].mean(0) - loops[-1]) * .22])
        splinters(model, loops[-2], way)
    model.lay("oak", loft, loops, crease=40.0, tile=150.0)


def splinters(model, ring, way):
    """Torn slivers standing on the broken end `ring`, along the grain `way`."""
    middle, long = ring.mean(0), way.mean(0) / np.linalg.norm(way.mean(0))
    for corner in ring[[0, 3, 5]]:
        base = middle + (corner - middle) * .5
        size = .3 * np.linalg.norm(ring[0] - ring[4]) ** .95
        tip = base + long * model.rng.uniform(16, 26) + (base - middle) * model.rng.uniform(-.15, .1)
        model.board("oak", base - long * 6, tip, size, size * .7, up=(1, 0, 0), bevel=.4, taper=.25, worn=.3)


def strakes(model, first, last, side, rows, torn=(False, False), reach=0.0):
    """The hull's planks `rows` (from, to) counted from the keel, from x = `first` to `last`; a torn end runs `reach` on and splinters."""
    edges = smooth(HULL, 8)
    way = np.gradient(edges, axis=0)
    into = np.column_stack([-way[:, 1], way[:, 0]]) / np.linalg.norm(way, axis=1)[:, None]
    for row in range(*rows):
        a, b = edges[row] + (edges[row + 1] - edges[row]) * .02, edges[row] + (edges[row + 1] - edges[row]) * .97
        lift = model.rng.uniform(-.8, .6)
        spots = [a - into[row] * lift, b - into[row + 1] * lift, b + into[row + 1] * THICK, a + into[row] * THICK]
        run_on = [model.rng.uniform(.35, 1.0) * reach * (1 - .55 * row / 7) if end else 0 for end in torn]
        places = np.linspace(first - run_on[0], last + run_on[1], 5)
        loops = [[(x, side * p[0] + model.rng.uniform(-.5, .5), p[1] + model.rng.uniform(-.5, .5)) for p in spots] for x in places]
        model.lay("oak", loft, np.array(loops), crease=30.0, tile=150.0)
        for end, sign, loop in ((torn[0], -1, loops[0]), (torn[1], 1, loops[-1])):
            if end:
                fray(model, np.array(loop), sign)


def fray(model, loop, sign):
    """A strake's torn end: four splinters of uneven length along its width."""
    for share in (.12, .37, .62, .88):
        low, high = loop[0] + (loop[1] - loop[0]) * share, loop[3] + (loop[2] - loop[3]) * share
        base, wide = (low + high) / 2, np.linalg.norm(loop[1] - loop[0]) * .27
        tip = base + (sign * model.rng.uniform(1.5, 13), 0, 0)
        model.board("oak", base - (sign * 5, 0, 0), tip, wide, THICK * .8, up=high - low, bevel=.5, taper=.62, worn=.6)


def nailed(model, left, side, rows):
    """Two iron nail heads where each strake of `rows` crosses the rib at `left`."""
    edges = smooth(HULL, 8)
    for row in range(*rows):
        a, b = edges[row], edges[row + 1]
        out = np.array((b[1] - a[1], a[0] - b[0])) / np.linalg.norm(b - a)
        for share, x in ((.3, 8), (.7, 17)):
            spot = a + (b - a) * share + out * .8
            model.rivets("iron", [(left + x, side * spot[0], spot[1])], (0, side * out[0], out[1]), 1.5)


def ribs(shell):
    """Three ribs, two of them snapped, a corner of the planking left on the tallest."""
    model = Joiner(seed=3, vary=.1)
    for left, share in ((-168, 1.0), (-6, .74), (144, .46)):
        rib(model, left, -1, share)
    strakes(model, -168, -140, -1, (0, 4), (False, True), 42)
    nailed(model, -168, -1, (0, 4))
    return model


def hull(shell):
    """A length of the ship's side: three whole ribs, planked full height to the second and low after it."""
    model = Joiner(seed=7, vary=.1)
    for left in (-156, 6, 156):
        rib(model, left, 1)
    strakes(model, -156, 18, 1, (0, 4), (True, False), 24)
    strakes(model, -156, 18, 1, (4, 7))
    strakes(model, 18.4, 178, 1, (0, 4))
    for left, rows in ((-156, (0, 7)), (6, (0, 7)), (156, (0, 4))):
        nailed(model, left, 1, rows)
    return model


SKINS = {"oak": partial(material, OAK, (98, 74, 46), 1), "iron": partial(material, Stuff("Rust004", .5, relief=1.2, gloss=.2), (62, 44, 32), 2, 256)}
LOOKS = {"oak": Look(glossiness=12, specular=.15), "iron": Look(glossiness=20, specular=.4)}
FAMILY = Family("shipwreck", {"shipwrk1": ribs, "shipwrk2": hull}, SKINS, LOOKS, reach=40.0, shade=.65, thin=(1.2, 2.0, 3.0, 3.0))

if __name__ == "__main__":
    run(FAMILY, __doc__)
