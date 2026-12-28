"""Build the pike planted along the roads: a hewn shaft, a broad head with cross fins, and nailed langets, rusted and bloodstained."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from joinery import Joiner, loft, material, rivet
from parts import lathe, sweep
from remodel import Family, Look, run
from scans import Stuff
from skins import noise, step

ASH, STEEL = Stuff("Wood062", .7, relief=2.6, contrast=1.0, gloss=.12), Stuff("Metal023", .6, relief=1.8, contrast=.9, gloss=.6, hue=.4)


def stained(size=512):
    """Old steel, bright where it is ground, brown with rust, and dark with dried blood in runs."""
    skin = material(STEEL, (92, 89, 85), 2, size, dirt=.2)
    rust = step(-.1, 1.0, noise((size, size), (6, 6), 5, 3, .6))[..., None]
    blood = step(.35, .9, noise((size, size), (3, 9), 4, 4, .55))[..., None]
    rough = 1 + .25 * noise((size, size), (40, 40), 3, 5)[..., None]
    skin.color = skin.color * (1 - .75 * rust) + np.array((.33, .17, .08)) * rough * .75 * rust
    skin.color = skin.color * (1 - .8 * blood) + np.array((.20, .045, .03)) * rough * .8 * blood
    skin.gloss = (skin.gloss * (1 - .75 * np.maximum(rust, blood)[..., 0])).astype(np.float32)
    return skin


def blade(low, high, wide, thick):
    """A broad blade from z `low` to `high` along x: shoulders at its foot, a ridge down both faces, drawn to its point."""
    loops = []
    for share, across, ridge in ((0, .34, 1.0), (.06, .72, 1.0), (.12, 1.0, .95), (.3, .86, .85), (.55, .60, .7), (.8, .32, .45), (.94, .12, .2), (1, .015, .03)):
        x, y = wide * across, thick * ridge
        ring = [(x, 0), (.5 * x, .42 * y), (0, y), (-.5 * x, .42 * y), (-x, 0), (-.5 * x, -.42 * y), (0, -y), (.5 * x, -.42 * y)]
        loops.append([(a, b, low + share * (high - low)) for a, b in ring])
    return loft(np.array(loops), 3, crease=24.0, tile=30.0)


def pike(shell):
    """The pike on the source's measures: 192 tall, its head broadest at z 78."""
    model, rng = Joiner(seed=1), np.random.default_rng(4)
    heights = np.array([-96, -80, -62, -44, -26, -8, 10, 28, 46, 60, 66])
    path = np.column_stack([rng.uniform(-.22, .22, 11), rng.uniform(-.22, .22, 11), heights])
    path[[0, -1], :2] = 0
    model.add("ash", sweep(path, np.interp(heights, (-96, -60, 66), (1.75, 1.95, 1.6)), 8, (.35, 60.0)))
    model.add("steel", lathe((0, 0, 0), (0, 0, 1), ((58, 1.72), (58.2, 2.15), (59.8, 2.2), (60.2, 1.95), (70, 1.75), (73, 1.5), (74, 1.95), (75.4, 2.0), (76.2, 1.6), (84, .9)), 10, (.3, 40.0)))
    model.add("steel", blade(76.0, 96, 4.8, 1.3))
    fins = blade(77.0, 92, 2.7, .7)
    fins[:, [0, 1, 3, 4]] = np.column_stack([-fins[:, 1], fins[:, 0], -fins[:, 4], fins[:, 3]])
    model.add("steel", fins)
    for way in (-1, 1):
        model.add("steel", loft(np.array([[(way * (1.7 + d), y * .5, 44 + z) for d, y, z in ((0, -1, k), (.35, -1, k), (.35, 1, k), (0, 1, k))] for k in (0, 7, 15)]), 6, tile=30.0))
        for z in (46, 52):
            model.add("steel", rivet((way * 2.0, 0, z), (way, 0, 0), .42))
    coil = np.linspace(0, 2 * np.pi * 4, 41)
    model.add("cord", sweep(np.column_stack([1.98 * np.cos(coil), 1.98 * np.sin(coil), 54.6 + coil / coil[-1] * 2.8]), .38, 5, (.1, 20.0)))
    return model


SKINS = {"ash": partial(material, ASH, (62, 52, 38), 1, 512), "steel": stained,
         "cord": partial(material, Stuff("Fabric030", .5, relief=1.2, contrast=.8, gloss=.1), (74, 56, 38), 5, 256)}
FAMILY = Family("pikes", {"rdpike": pike}, SKINS, {"ash": Look(glossiness=14, specular=.2), "steel": Look(glossiness=60, specular=1.0), "cord": Look(glossiness=10, specular=.1)},
                reach=5.0, shade=.55, thin=.4)

if __name__ == "__main__":
    run(FAMILY, __doc__)
