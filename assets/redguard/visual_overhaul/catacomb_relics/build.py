"""Build the catacombs' relics: the tusked mask, the sun door and its fellows, the dial, the star plates and the spikes."""
from functools import partial
from pathlib import Path
import sys

import numpy as np
from shapely.geometry import box as rectangle

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent)]

from catacomb_relics import pages
from catacomb_relics.mask import basalt, mask
from joinery import Joiner, loft, rivet, shaped
from openings import outline_of, planked
from parts import lathe
from relief import crags, slab
from remodel import Family, Look, run
from setpiece import piece


def carved_slab(limit, fineness, shell):
    """A slab carved with this family's pages."""
    return slab(pages.LAYERS, fineness, limit, shell)


def plank_leaf(shell):
    """One leaf of the great plank door: heavy boards cut to its arch, two iron straps across both faces, bolted through."""
    model, leaf = Joiner(seed=2, vary=.14), outline_of(shell, 1)
    left, low, right, high = leaf.bounds
    rng = np.random.default_rng(int(abs(left)))
    edges = np.linspace(left, right, 8) + np.r_[0, rng.uniform(-6, 6, 6), 0]
    planked(model, "planks", leaf, edges, -28, 28, gap=.5, bevel=2.2)
    for foot, tall in ((high - 103, 50), (low + 51, 50)):
        strap = leaf.buffer(-1).intersection(rectangle(left, foot, right, foot + tall))
        near, _, far, _ = strap.intersection(rectangle(left, foot + tall - 20, right, foot + tall)).bounds
        for face in (-28, 28):
            model.lay("strap", shaped, np.array(strap.exterior.coords)[:-1], *sorted((face, face * 1.13)), 1, bevel=1.2)
            for share in (.15, .5, .85):
                spot = (near + (far - near) * share, face * 1.13, foot + tall / 2)
                model.add("iron", rivet(spot, (0, np.sign(face), 0), 13.0, 14))
    return across_y(model)


def across_y(model):
    """Planks laid with their thickness along x turned to have it along y; what was built in place stays."""
    for part in model.rows["planks"]:
        for at in (0, 3):
            part[:, at:at + 3] = part[:, [at + 1, at, at + 2]] * (1, -1, 1)
    return model


def hexagon_ring(shell):
    """The hexagonal ring: six mitered blocks of slate, their arrises knocked and their faces rough."""
    model, turn = Joiner(seed=4, vary=.12), np.radians(np.arange(7) * 60)
    way = np.column_stack([np.cos(turn), np.sin(turn) * .98])
    for number in range(6):
        a, b = way[number], way[number + 1]
        gap = (b - a) * .006
        outline = np.array([a * 39 + gap, b * 39 - gap, b * 32.2 - gap, a * 32.2 + gap])
        model.lay("slate", shaped, outline, .2 * (number % 2), 10 - .3 * (number % 3), 2, bevel=.9, tile=60.0)
    return hewn(model, "slate", .5, 9)


def hexagon_block(shell):
    """The squat hexagonal block the ring turns on: rough stone, old stains on its worn top."""
    model, turn = Joiner(seed=5), np.radians(np.arange(6) * 60)
    way = np.column_stack([np.cos(turn), .98 * np.sin(turn)])
    steps = ((38, -63), (39, -62), (38.6, -60), (33, -52), (27.6, -45), (23, -40.6), (21.6, -40))
    loops = [np.column_stack([way * r + (0, 1.6), np.full(6, z)]) for r, z in steps]
    model.lay("stained", loft, [np.concatenate([np.linspace(p, q, 5)[:-1] for p, q in zip(loop, np.roll(loop, -1, 0))]) for loop in loops], crease=35.0, tile=60.0)
    return hewn(model, "stained", 1.4, 14)


def hewn(model, skin, deep, wide):
    """The parts of one skin roughened as if struck with a point."""
    for part in model.rows[skin]:
        part[:, :3] += part[:, 3:6] * (deep * crags(part[:, :3].round(2), wide, 3))[:, None]
    return model


def pointer(shell):
    """The dial's wooden pointer: a kite of oak through a stone disc, its long end down."""
    model, turn = Joiner(seed=6), np.radians(np.arange(8) * 45)
    disc = 32 * np.column_stack([np.cos(turn), np.sin(turn)])
    model.lay("209_2", shaped, disc, .8, 4, 1, bevel=.8, tile=80.0)
    model.lay("peg", shaped, ((-16, 0), (0, -32), (16, 0), (0, 15)), 3.6, 12, 1, bevel=1.3, upright=True, tile=50.0)
    model.lay("peg", shaped, ((-9, 0), (0, -21), (9, 0), (0, 8)), -12, 4, 1, bevel=.8, upright=True, tile=50.0)
    model.add("iron", rivet((0, 12, 0), (0, 1, 0), 2.6, 12), .6)
    return model


def peg(shell):
    """The square oak peg the dial turns on, its ends dubbed off."""
    model = Joiner(seed=7)
    square = np.array(((-1, 0), (0, -1), (1, 0), (0, 1)))
    model.lay("peg", loft, [np.column_stack([square[:, 0] * s, np.full(4, y), square[:, 1] * s]) for y, s in ((-10, 2.3), (-9.4, 3), (0, 2.95), (10.2, 3), (11, 2.2))], tile=30.0)
    return model


def star_lock(shell):
    """The keyhole's tile: a glazed eight-petaled star in a slate frame, its dark heart the lock."""
    model, square = Joiner(seed=8, vary=.08), np.array(((-1, -1), (1, -1), (1, 1), (-1, 1)))
    model.box("slate", (-10.4, -1.6, -10.4), (10.4, 4, 10.4), 0, bevel=.2)
    for number in range(4):
        a, b = square[number], square[(number + 1) % 4]
        model.lay("slate", shaped, (a * 12, b * 12, b * 9.2, a * 9.2), -4, 4, 1, bevel=.5, tile=40.0)
    model.box("black", (-9.3, -2.6, -9.3), (9.3, -1.4, 9.3), 0, bevel=.1)
    round_way = np.radians(np.arange(16) * 22.5 + 11.25)
    disc = np.column_stack([np.cos(round_way), np.sin(round_way)])
    lobe = ((2.6, 1.0), (4.6, 1.7), (6.0, 1.75), (6.9, 1.1), (7.2, 0), (6.9, -1.1), (6.0, -1.75), (4.6, -1.7), (2.6, -1.0))
    for number in range(8):
        turn = np.radians(45 * number)
        way, side = np.array((np.cos(turn), np.sin(turn))), np.array((-np.sin(turn), np.cos(turn)))
        share = .82 if number % 2 == 0 else 1
        model.lay("white", shaped, [(way * out + side * wide) * share for out, wide in lobe], -3.3, -2.4, 1, bevel=.3, tile=30.0)
        if number % 2 == 0:
            model.lay("gray", shaped, [way * out + side * wide for out, wide in ((6.1, 0), (7.6, 1.3), (9.1, 0), (7.6, -1.3))], -3.2, -2.4, 1, bevel=.25, tile=30.0)
        else:
            model.lay("white", shaped, [way * 11.6 + (disc[k] * 1.7) for k in range(16)], -3.2, -2.4, 1, bevel=.3, tile=30.0)
    model.lay("black", shaped, disc * 3.7, -3.6, -2.4, 1, bevel=.2, tile=30.0)
    model.lay("plum", shaped, disc * 3.0, -3.95, -2.4, 1, bevel=.5, tile=30.0)
    model.add("black", lathe((0, -3.92, .5), (0, -1, 0), ((0, 1.25), (.03, 1.2), (.04, .02)), 12))
    model.box("black", (-.6, -3.96, -2.2), (.6, -3.8, .3), 2, bevel=.02)
    return model


def spikes(shell):
    """The six iron points of the trap, standing just out of their holes, rusty and stained."""
    model = Joiner(seed=9, vary=.1)
    square = np.array(((-1, 0), (0, -1), (1, 0), (0, 1)))
    for number, (x, y) in enumerate(((-53, -1), (-28, -50), (28, -50), (53, -.5), (28, 50), (-28, 49))):
        turn = number * 1.1
        corners = square @ np.array(((np.cos(turn), -np.sin(turn)), (np.sin(turn), np.cos(turn))))
        steps = ((3.7, -64.4), (3.5, -63.4), (2.2, -61.4), (1.0, -59.6), (.12, -58.6))
        model.lay("spike", loft, [np.column_stack([corners * r + (x, y), np.full(4, z)]) for r, z in steps], crease=30.0, tile=24.0)
    return model


DRESSED = partial(piece, skins=pages.SKINS, deep=5.0, wear=.5)
COARSE, FINE = partial(carved_slab, (6, 3, 2, 2), 6.0), partial(carved_slab, (3, 1.2, .8, .8), 2.0)
MODELS = {"cthead01": mask, "cthand01": hexagon_ring, "cthand02": hexagon_block, "ctdorw01": DRESSED, "ctdoor86": DRESSED, "ctdoor73": COARSE,
          "cc#80dr4": COARSE, "cc#80dr3": COARSE, "cc#80dr1": plank_leaf, "cc#80dr2": plank_leaf, "ctdial01": pointer, "ctdial02": FINE, "ctdial03": peg,
          "ctlock01": star_lock, **dict.fromkeys(("ctpada1", "ctpad01", "ctpad02", "ctpad04", "ctpad05"), partial(carved_slab, (4, 2, 1.4, 1.4), 4.0)), "cv_trap1": spikes}
SKINS = pages.SKINS | {"mask": basalt}
STONE, METAL = Look(True, glossiness=20, specular=.35), Look(True, glossiness=40, specular=.8)
LOOKS = {**dict.fromkeys(SKINS, STONE), **dict.fromkeys(("iron", "strap", "spike"), METAL), **dict.fromkeys(("208_11", "white", "plum", "black", "gray"), Look(True, glossiness=55, specular=.6, mirror=.15)),
         "mask": Look(True, glossiness=35, specular=.6)}
FAMILY = Family("catacomb_relics", MODELS, SKINS, LOOKS, reach=24.0, shade=.55, thin=(1.2, .6, .4, .4))

if __name__ == "__main__":
    run(FAMILY, __doc__)
