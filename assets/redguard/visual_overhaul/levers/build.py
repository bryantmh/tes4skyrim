"""Build the levers the player pulls: the stone wall box, the club-handled wooden lever, the long tapered one, and N'Gasta's bone."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from joinery import Joiner, loft, material
from remodel import Family, Look, Model, run
from scans import Stuff, surface
from setpiece import add_faces, pushed

WOOD = Stuff("Wood062", .5, relief=1.8, contrast=1.0, gloss=.3)
#: The bone lever's sections, as (y, half width, half height).
BONE = ((-30.0, 1.0, 1.0), (-29.6, 1.35, 1.3), (-28.6, 1.6, 1.55), (-27.2, 1.45, 1.4), (-24.0, 1.12, 1.1), (-19.0, 1.0, 1.0), (-17.0, 1.1, 1.05), (-15.6, 1.5, 1.4), (-14.2, 1.95, 1.8),
        (-12.6, 2.05, 1.95), (-10.0, 1.85, 1.8), (-7.0, 1.85, 1.8), (-4.4, 2.0, 1.95), (-3.0, 1.95, 1.85), (-2.2, 1.5, 1.4), (-2.0, 1.0, .9))


def bar(model, skin, sections, sides, lump=0.0, square=2.0, seed=0, tile=24.0):
    """A handle along y through `sections` (y, half width, half height, height of its middle): round, or squarer above `square` 2."""
    turn, rng = 2 * np.pi * np.arange(sides) / sides, np.random.default_rng(seed)
    waves = [(rng.uniform(.1, .35), rng.uniform(0, 6), n) for n in (2, 3)]
    loops = []
    for y, wide, high, *middle in sections:
        round_ = [np.sign(f) * np.abs(f) ** (2 / square) for f in (np.cos(turn), np.sin(turn))]
        off = 1 + lump * sum(np.sin(n * turn + start + pitch * y) for pitch, start, n in waves)
        loops.append(np.column_stack([wide * round_[0] * off, np.full(sides, y), high * round_[1] * off + (middle[0] if middle else 0)]))
    model.add(skin, loft(np.array(loops)[::-1], seed, crease=50.0, tile=tile))


def wall_box(shell):
    """The box a lever stands in: one dark stone with a slot through it, its corners chipped and its slot worn."""
    model = Model()
    fine = shell.split(2.6).softened(2, .4, 40)
    add_faces(model, pushed(fine, shell, SKINS, {"208_10": .9}), 44, .05)
    return model


def club(shell):
    """The catacombs' lever: a shaft of worn wood swelling to a heavy grip."""
    model = Joiner(seed=2, vary=.04)
    bar(model, "wood", ((2.0, 2.9, 2.5, -.5), (2.5, 3.6, 3.1, -.5), (4.0, 3.95, 3.45, -.5), (11.0, 3.7, 3.25, -.5), (18.0, 3.95, 3.45, -.5), (20.6, 3.8, 3.3, -.45), (22.2, 2.9, 2.7, -.2),
                        (23.4, 2.1, 2.05, 0), (30.0, 1.85, 1.85, 0), (38.4, 1.95, 1.95, 0), (39.0, 1.6, 1.6, 0)), 12, .018, 2.8, 5)
    return model


def long_lever(shell):
    """The dwarven rooms' and the palace's lever: a long squared bar of oak, tapering to the hand."""
    model = Joiner(seed=3, vary=.04)
    low, high = shell.points.min(0), shell.points.max(0)
    ends = [(np.ptp(shell.points[np.abs(shell.points[:, 1] - y) < 1.0][:, axis]) / 2) for y in (low[1], high[1]) for axis in (0, 2)]
    middle = [shell.points[np.abs(shell.points[:, 1] - y) < 1.0][:, 2].mean() for y in (low[1], high[1])]
    share = np.r_[0, .012, .04, np.linspace(.12, .9, 8), .985, 1]
    ease = np.interp(share, (0, .012, .04, .985, 1), (.72, .92, 1, 1, .85))
    sections = [(low[1] + s * (high[1] - low[1]), e * (ends[0] + s * (ends[2] - ends[0])), e * (ends[1] + s * (ends[3] - ends[1])), middle[0] + s * (middle[1] - middle[0])) for s, e in zip(share, ease)]
    bar(model, "oak", sections, 12, .012, 5.0, 7)
    return model


def bone_lever(shell):
    """N'Gasta's lever: a long bone, its knuckle for a grip."""
    model = Joiner(seed=4, vary=.03)
    bar(model, "bone", [(-32.0 - y, wide, high) for y, wide, high in BONE[::-1]], 14, .03, 2.2, 9, 14.0)
    return model


SKINS = {"208_10": partial(surface, "208_10", Stuff("Rock030", relief=3.0, contrast=1.0, gloss=.2), blur=3.0, form=.5), "wood": partial(material, WOOD, (96, 74, 42), 3, 512, .35),
         "oak": partial(material, WOOD, (112, 78, 46), 5, 512, .25), "bone": partial(material, Stuff("Concrete034", .6, relief=1.0, contrast=.9, gloss=.45, hue=.25), (178, 138, 100), 7, 512, .4)}
LOOKS = dict.fromkeys(SKINS, Look(glossiness=30, specular=.4))
FAMILY = Family("levers", {"ctlev01": wall_box, "ctlev02": club, "lever": long_lever, "nclevr01": bone_lever}, SKINS, LOOKS, reach=6.0, shade=.55, thin=(.05, .8, 1.5, 2.0))

if __name__ == "__main__":
    run(FAMILY, __doc__)
