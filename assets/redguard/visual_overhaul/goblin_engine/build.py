"""Build the goblins' great machine: its rusted cogwheel and the three stone claws that grip it."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from joinery import Joiner, loft, patchy
from relief import crags
from remodel import Family, Look, run
from scans import Stuff

ROCK, RUST = Stuff("Rock030", .8, relief=3.0, contrast=1.2, gloss=.1, hue=.25), Stuff("Rust004", .9, relief=2.4, contrast=1.0, gloss=.25, hue=.3)
#: A claw's outline as pairs of places (out, up) on its inner and outer edge: foot, ankle, elbow, wrist and tip.
CLAW = (((154, -366), (286, -366)), ((182, -286), (242, -286)), ((-22, 230), (6, 274)), ((-226, 338), (-234, 366)), ((-286, 294), (-286, 296)))
LONG_CLAW = (((235, -366), (366, -366)), ((263, -286), (322, -286)), ((-57, 230), (-30, 274)), ((-307, 338), (-315, 366)), ((-366, 294), (-366, 296)))
#: Half a claw's width.
WIDE = 48.0
#: Where blocks end along the shaft and the arm, as shares of each.
SHAFT, ARM = (0, .27, .49, .76, 1), (0, .55, 1)


def section(pair, size=1.0):
    """The rounded square outline of a claw between the two places of `pair`, as (across, out, up)."""
    inner, outer = (np.array(spot, float) for spot in pair)
    middle, half = (inner + outer) / 2, (outer - inner) / 2 * size
    ring = np.array(((-1, -.55), (-.8, -.95), (-.3, -1.03), (.3, -1.03), (.8, -.95), (1, -.55), (1, .55), (.8, .95), (.3, 1.03), (-.3, 1.03), (-.8, .95), (-1, .55)))
    return np.column_stack([ring[:, 0] * WIDE * size, middle + ring[:, 1:] * half])


def blocks(model, first, last, cuts):
    """Rough stone blocks laid end to end from one section of a claw to the next, dark joints between them."""
    first, last = np.array(first, float), np.array(last, float)
    long = np.linalg.norm(last.mean(0) - first.mean(0))
    for low, high in zip(cuts, cuts[1:]):
        gap = 3.0 / long
        steps = np.r_[low + gap * .3, low + gap, np.linspace(low, high, 5)[1:-1], high - gap, high - gap * .3]
        sizes = np.r_[.86, .98, 1.03, 1.05, 1.02, .98, .86]
        model.lay("stone", loft, [section(first + (last - first) * t, size * model.rng.uniform(.985, 1.015)) for t, size in zip(steps, sizes)], crease=42.0, tile=110.0)
    model.lay("moss", loft, [section(first + (last - first) * t, .87) for t in (0, 1)], crease=42.0, tile=60.0)


def shards(model, first, last, count, spread, blunt=0.0):
    """A row of broken stone points across a claw, from one section toward the next, each its own length and as `blunt` as asked."""
    first, last = np.array(first, float), np.array(last, float)
    edges = np.linspace(-WIDE, WIDE, count + 1)
    for left, right in zip(edges, edges[1:]):
        middle, half, reach = (left + right) / 2, (right - left) / 2, model.rng.uniform(.72, 1.04)
        loops = []
        for t, size in ((-.06, .96), (.25, 1.04), (.6, .74 + .32 * blunt), (.88, .36 + .6 * blunt), (1, .08 + .7 * blunt)):
            pair = first + (last - first) * t * reach
            ring = section(pair, 1.0)
            core = ring[:, 1:].mean(0)
            loops.append(np.column_stack([middle * (1 + spread * t) + ring[:, 0] / WIDE * half * size, core + (ring[:, 1:] - core) * (size if t > 0 else 1)]))
        model.lay("stone", loft, loops, crease=34.0, tile=80.0)


def claw(outline, turned, shift, shell):
    """One claw: a spread foot of shards, a shaft and an arm of stone blocks, and a hooked tip of points."""
    model, (foot, ankle, elbow, wrist, tip) = Joiner(seed=4, vary=.08), (np.array(pair, float) for pair in outline)
    shards(model, ankle, foot, 4, .22, 1.0)
    blocks(model, ankle, elbow, SHAFT)
    blocks(model, elbow, wrist, ARM)
    shards(model, wrist, tip, 3, 0)
    turn = np.radians(turned)
    matrix = np.array(((np.cos(turn), -np.sin(turn), 0), (np.sin(turn), np.cos(turn), 0), (0, 0, 1)))
    for parts in model.rows.values():
        for part in parts:
            rough = crags(part[:, :3].round(1), 42, 6)
            part[:, :3] += part[:, 3:6] * (3.2 * rough)[:, None]
            part[:, :3], part[:, 3:6] = part[:, :3] @ matrix.T + shift, part[:, 3:6] @ matrix.T
    return model


def cogwheel(shell):
    """The cogwheel: a thick cast disc, a toothed ring round it, every edge eaten and rounded by rust."""
    model = Joiner(seed=5, vary=.05)
    turn = np.radians(np.arange(60) * 6.0)
    way = np.column_stack([np.sin(turn), np.cos(turn)])
    steps = ((-50, 60), (-50.4, 120), (-50, 163), (-47, 169.5), (-41, 172), (-34, 172), (34, 172), (41, 172), (47, 169.5), (50, 163), (50.4, 120), (50, 60))
    model.lay("rust", loft, [np.column_stack([way[:, 0] * r, np.full(60, y), way[:, 1] * r + 1.5]) for y, r in steps], crease=40.0, tile=170.0)
    for number in range(15):
        root, tip = np.radians(np.array((24 * number - .6, 24 * number + 12.6))), np.radians(np.array((24 * number + 3.2, 24 * number + 9.4)))
        worn = model.rng.uniform(.965, 1.0)
        loops = []
        for share, small in ((0, 1), (.35, 1), (.7, 1), (.95, .99), (1, .88)):
            left, right = root + (tip - root) * share
            radius = 166 + (241 * worn - 166) * share
            middle, half = (left + right) / 2, (right - left) / 2 * small
            ring = [(middle + half * a, 33 * b * small) for a, b in ((-1, -.82), (-.7, -1), (.7, -1), (1, -.82), (1, .82), (.7, 1), (-.7, 1), (-1, .82))]
            loops.append([(radius * np.sin(angle), y - .5, radius * np.cos(angle) + 1.5) for angle, y in ring])
        model.lay("rust", loft, np.array(loops), crease=34.0, tile=170.0)
    for part in model.rows["rust"]:
        flat = np.abs(part[:, 4]) > .75
        part[flat, 6:8] = part[flat][:, (0, 2)] / 190
        part[:, :3] += part[:, 3:6] * (1.7 * crags(part[:, :3].round(1), 60, 8))[:, None]
    return model


SKINS = {"stone": partial(patchy, ROCK, (124, 116, 92), (((74, 80, 48), .22, .7), ((150, 144, 124), .2, .4)), 1, 2048, .4), "moss": partial(patchy, ROCK, (48, 50, 26), (((26, 26, 14), .4, .6),), 2, 512, .4),
         "rust": partial(patchy, RUST, (92, 62, 56), (((128, 66, 34), .22, .6), ((44, 34, 34), .24, .7), ((96, 98, 100), .10, .5)), 3, 2048, .4)}
LOOKS = {"stone": Look(glossiness=14, specular=.2), "moss": Look(glossiness=8, specular=.08), "rust": Look(glossiness=30, specular=.5)}
MODELS = {"cv_hook1": partial(claw, LONG_CLAW, 45, (0, 0, 0)), "cv_hook2": partial(claw, CLAW, 0, (0, 0, 0)), "cv_hook3": partial(claw, CLAW, 0, (0, -218, 366)), "cv_gear1": cogwheel}
FAMILY = Family("goblin_engine", MODELS, SKINS, LOOKS, reach=50.0, shade=.6, thin=.5)

if __name__ == "__main__":
    run(FAMILY, __doc__)
