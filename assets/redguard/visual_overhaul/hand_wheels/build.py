"""Build the three hand wheels the player turns: gray stone, wood and steel, and the bronze one with a keyhole in its hub."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from joinery import Joiner, loft, material, rivet, turned_about
from parts import lathe, sweep
from remodel import Family, Look, run
from scans import Stuff

STEEL = Stuff("Metal023", .5, relief=.7, contrast=1.0, gloss=.5, hue=.3)
BRONZE = Stuff("Metal017", .5, relief=1.2, contrast=1.2, gloss=.55, hue=.35)
MARBLE = Stuff("Granite001A", .5, relief=.8, contrast=.9, gloss=.35, hue=.2)
#: The rim's outline as (depth, radius) about the axle, and the hub's; both close on themselves.
RIM = ((2.0, 22.0), (1.7, 23.5), (2.2, 24.9), (3.5, 25.4), (4.8, 24.9), (5.3, 23.5), (5.0, 22.0), (3.5, 21.4), (2.0, 22.0))
HUB = ((-3.4, .05), (-3.4, 6.9), (-4.0, 7.5), (-4.7, 7.5), (-5.2, 6.9), (-5.2, 5.4), (-4.9, 5.0), (-4.9, .05))


def spoke(model, skin, turn, boss):
    """One spoke: a plate flaring from the hub's edge back to the rim, ribbed down its middle, riveted at its foot."""
    loops = []
    for share in (0, .3, .65, 1.0):
        out, wide, y = 6.4 + 15.8 * share, 2.9 + 3.0 * share, -4.4 + 7.9 * share
        loops.append([(-wide, y - .3, out), (-wide * .9, y - .62, out), (-.9, y - .62, out), (0, y - 1.05, out), (.9, y - .62, out), (wide * .9, y - .62, out), (wide, y - .3, out), (wide * .9, y + .35, out), (-wide * .9, y + .35, out)])
    model.add(skin, turned_about(loft(np.array(loops), int(turn), crease=32.0, tile=40.0), turn, 1), 1 + model.rng.uniform(-.06, .06))
    for x in (-3.8, 3.8):
        model.add(boss, turned_about(rivet((x, 1.55, 21.0), (0, -1, 0), .8, 8), turn, 1), 1.15)


def wheel(shell, rim, plate, hub, boss, segments=0, keyhole=False):
    """A wheel about the y axis: its rim (of `segments` joined pieces, or cast whole), four spokes and a domed hub."""
    model = Joiner(seed=5, vary=.07)
    if segments:
        half = np.pi / segments
        for number in range(segments):
            turns = np.linspace(number * 2 * half + .012, (number + 1) * 2 * half - .012, 5)
            model.lay(rim, loft, np.array([[(r * np.cos(t), y, r * np.sin(t)) for y, r in RIM[:-1]] for t in turns]), crease=40.0, tile=40.0)
            for t in (turns[0] + .06, turns[-1] - .06):
                model.add(boss, rivet((23.5 * np.cos(t), 1.75, 23.5 * np.sin(t)), (0, -1, 0), .7, 8))
    else:
        model.add(rim, lathe((0, 0, 0), (0, 1, 0), RIM, 32, (3.0, 24.0)))
    for turn in (0, 90, 180, 270):
        spoke(model, plate, turn, boss)
    model.add(hub, lathe((0, 0, 0), (0, -1, 0), [(-y, r) for y, r in HUB], 20, (1.5, 24.0)))
    if keyhole:
        spots = [(1.25 * np.cos(t), 1.25 * np.sin(t) + 1.0) for t in np.radians(np.arange(-55, 236, 29))]
        shape = np.array([*spots, (-1.5, -2.8), (1.5, -2.8)])
        model.lay("dark", loft, [np.column_stack([shape[:, 0], np.full(len(shape), at), shape[:, 1]]) for at in (-5.12, -4.4)], crease=30.0)
        edge = np.column_stack([shape[:, 0] * 1.18, np.full(len(shape), -5.0), shape[:, 1] * 1.12])
        model.add(boss, sweep(np.vstack([edge, edge[:1]]), .34, 6, (.2, 12.0)))
    else:
        model.add(boss, lathe((0, 0, 0), (0, -1, 0), ((4.8, 2.8), (5.3, 2.6), (5.7, 1.6), (5.9, .05)), 12, (.5, 12.0)))
    return model


SKINS = {"gray": partial(material, MARBLE, (150, 150, 148), 1, 512), "mottled": partial(material, MARBLE, (112, 103, 94), 2, 512), "wood": partial(material, Stuff("Wood062", .4, relief=1.8, contrast=1.4, gloss=.25, hue=.2), (106, 62, 32), 3, 512),
         "steel": partial(material, STEEL, (100, 101, 103), 4, 512), "iron": partial(material, STEEL, (66, 64, 62), 5, 256), "bronze": partial(material, BRONZE, (122, 78, 22), 6, 512, .3), "worn": partial(material, BRONZE, (92, 60, 22), 7, 512, .35),
         "dark": partial(material, BRONZE, (14, 11, 8), 8, 256)}
METAL = Look(glossiness=50, specular=1.0, mirror=.5)
LOOKS = {**dict.fromkeys(("steel", "iron", "bronze", "worn"), METAL), "gray": Look(glossiness=35, specular=.5), "mottled": Look(glossiness=35, specular=.5), "wood": Look(glossiness=22, specular=.35), "dark": Look()}
MODELS = {"ncwheel": partial(wheel, rim="gray", plate="mottled", hub="gray", boss="iron"), "ts_wheel": partial(wheel, rim="wood", plate="steel", hub="steel", boss="iron", segments=8),
          "wheel": partial(wheel, rim="bronze", plate="bronze", hub="worn", boss="worn", segments=8, keyhole=True)}
FAMILY = Family("hand_wheels", MODELS, SKINS, LOOKS, reach=6.0, shade=.6, thin=(.15, .7, 1.4, 1.4))

if __name__ == "__main__":
    run(FAMILY, __doc__)
