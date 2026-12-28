"""Build the small vessels: the two silver jars, the wine bottle and the staved tankard of ale."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from joinery import Joiner, banded, head, hoop, material, moved, staves
from parts import circle, lathe, sweep
from remodel import Family, Look, Model, run
from scans import Stuff
from skins import Skin, noise, step
from tes4_export.redguard_swaps import TEX_DIR

#: Where the silver page has its zigzag frieze, turned lines and plain metal, down from the top.
FRIEZE, LINES, PLAIN = (.081, .003), (.41, .36), (.72, .47)
SILVER = Look(files=(f"{TEX_DIR}/katariahclutter01_afb2ba.dds", "textures/clutter/sovngardeclutter01_n.dds"),
              glossiness=70, specular=1.0, mirror=1.5, cube="textures" + chr(92) + "cubemaps" + chr(92) + "ore_silver_e.dds")
#: The tall jar's outline, foot to mouth and down inside, as (height, radius) strips.
JAR = [(((-7.7, .02), (-7.8, 3.4), (-8, 3.7), (-7.95, 4.5), (-7.5, 4.65), (-7.1, 4.35)), LINES),
       (((-7.1, 4.35), (-6.2, 5.5), (-5, 6.6), (-3.4, 7.45), (-1.6, 7.9), (.1, 8.0)), PLAIN),
       (((.1, 8.0), (.2, 8.3), (.6, 8.3), (.7, 8.02)), LINES),
       (((.7, 8.02), (1.7, 7.95), (2.8, 7.6), (3.7, 7.0)), FRIEZE),
       (((3.7, 7.0), (4.0, 7.05), (4.3, 6.75), (4.2, 6.45)), LINES),
       (((4.2, 6.45), (5.0, 5.3), (5.5, 4.3), (5.9, 3.85)), PLAIN),
       (((5.9, 3.85), (6.1, 4.1), (6.4, 4.05), (6.5, 3.75), (7.2, 3.8), (7.6, 4.35), (7.9, 4.5), (8, 4.25), (7.8, 3.75)), LINES),
       (((7.8, 3.75), (6.8, 3.35), (5.6, 3.6), (4, 5.6), (1, 7.0), (-3, 6.7), (-6, 4), (-6.4, .02)), PLAIN)]
#: The squat jar and, a hair above it, its peaked lid.
POT = [(((-7.7, .02), (-7.8, 4.9), (-8, 5.2), (-7.95, 6.0), (-7.5, 6.1), (-7.2, 5.85)), LINES),
       (((-7.2, 5.85), (-6.2, 6.9), (-5, 7.6), (-3.6, 7.95)), PLAIN),
       (((-3.6, 7.95), (-3.5, 8.2), (-3.1, 8.2), (-3.0, 8.02)), LINES),
       (((-3.0, 8.02), (-1.6, 8.1), (-.2, 8.0), (.9, 7.75)), FRIEZE),
       (((.9, 7.75), (1.1, 7.9), (1.4, 7.8), (1.5, 7.5)), LINES),
       (((1.5, 7.5), (2.6, 7.1), (3.6, 6.8), (4.3, 6.8)), PLAIN),
       (((4.3, 6.8), (4.6, 7.1), (4.8, 7.0), (4.8, 6.2)), LINES)]
LID = [(((4.7, 6.2), (4.9, 6.9), (5.0, 7.6), (5.4, 8.0), (5.8, 8.0), (6.0, 7.7)), LINES),
       (((6.0, 7.7), (6.5, 6.4), (6.9, 5.0), (7.2, 3.4), (7.4, 1.9)), PLAIN),
       (((7.4, 1.9), (7.55, 1.7), (7.7, 1.1), (8.0, .8), (8.3, .9), (8.7, 1.25), (9.2, 1.2), (9.6, .75), (9.75, .02)), LINES)]
BOTTLE = ((-14.2, .02), (-14.4, 2.6), (-15.6, 4.6), (-16, 5.3), (-15.9, 5.9), (-15.3, 6.25), (-13.5, 6.3), (-6, 6.25), (0, 6.3),
          (1.2, 6.1), (2.3, 5.4), (3.2, 4.4), (4.1, 3.3), (5.2, 2.6), (6.6, 2.2), (9.0, 2.05), (9.3, 2.1), (9.5, 2.55),
          (10.1, 2.6), (10.4, 2.15), (11.1, 2.1), (11.3, 1.9), (11.2, 1.55))
CORK = ((10.6, 1.55), (11.6, 1.6), (12.2, 1.55), (12.4, 1.35), (12.4, .02))
#: The tankard's middle, away from the origin its handle has.
CUP = (-8.35, 0.0, 0.0)
OAK, WILLOW = Stuff("Wood067", .34, relief=1.4, contrast=.9, gloss=.22), Stuff("Wood066", .34, relief=1.2, contrast=.8, gloss=.2)


def jar(shell):
    """The tall silver jar: a turned foot, a chased frieze round its shoulder and an open, rolled mouth."""
    model = Model()
    model.add("silver", banded(JAR, 20))
    return model


def lidded_jar(shell):
    """The squat silver jar under a peaked lid with a turned knob."""
    model = Model()
    for part in (POT, LID):
        model.add("silver", banded(part, 20))
    return model


def bottle(shell):
    """A blown wine bottle: a pushed-up foot, a string ring below the lip and a driven cork."""
    model = Model()
    model.add("glass", lathe((0, 0, 0), (0, 0, 1), BOTTLE, 20, (1.0, 28.0)))
    model.add("cork", lathe((0, 0, 0), (0, 0, 1), CORK, 12, (.3, 24.0)))
    return model


def tankard(shell):
    """A coopered tankard: ten staves under two split-willow hoops, a pegged handle, and ale to the brim."""
    model = Joiner(seed=5)
    outside = ((-5.7, 4.75), (0, 4.6), (6.2, 4.4), (6.5, 4.25))
    for rows, tint in staves(outside, 10, .75, 5, .16):
        model.add("oak", moved(rows, CUP), tint)
    for low, high in ((-5.5, -4.1), (4.3, 5.7)):
        model.add("willow", moved(hoop(outside, high, low, .35, 24.0), CUP), 1.0)
    for rows, tint in head(3.95, -5.4, -4.7, 3, 7):
        model.add("oak", moved(rows, CUP), tint)
    rim = circle(20) * 3.72
    model.add("ale", lathe((CUP[0], 0, 4.86), (0, 0, 1), ((-.06, 3.75), (.05, 3.5), (.0, 2.2), (.03, .02)), 20, (1.0, 8.0)))
    model.add("ale", moved(sweep(np.column_stack([rim, np.full(len(rim), 4.88)]), .16, 5, (.2, 8.0)), CUP), 1.25)
    model.board("willow", (-.1, 0, -4.3), (-.1, 0, 4.6), 1.7, 1.25, up=(1, 0, 0), bevel=.35, stations=1)
    for z in (-3.7, 3.9):
        model.board("oak", (-4.2, 0, z), (.1, 0, z), 1.5, 1.05, bevel=.22)
        model.rivets("willow", [(.55, 0, z)], (1, 0, 0), .32)
    return model


def bottle_glass(size=512):
    """Dark green glass, streaked where it was drawn out, with a few seeds and a film of dust."""
    streak, cloud = noise((size, size), (3, 24), 3, 2), noise((size, size), (5, 5), 4, 3)
    seed = step(1.35, 1.75, noise((size, size), (60, 60), 1, 4))
    color = np.array((.035, .215, .042)) * (1 + .16 * streak + .18 * cloud)[..., None]
    dust = .10 * np.clip(cloud + .2, 0, 1)
    color = color * (1 - dust[..., None]) + np.array((.30, .29, .22)) * dust[..., None] + .10 * seed[..., None]
    return Skin(np.clip(color, 0, 1), .6 * streak + .8 * seed, np.clip(.9 - 2.5 * dust, .3, 1))


def ale(size=256):
    """Ale with a thin, broken scum of foam."""
    cloud = noise((size, size), (4, 4), 5, 6)
    foam = step(.35, .8, noise((size, size), (9, 9), 4, 7))
    color = np.array((.66, .45, .09)) * (1 + .15 * cloud)[..., None]
    color += (np.array((.80, .72, .50)) - color) * (.75 * foam)[..., None]
    return Skin(np.clip(color, 0, 1), 2.5 * foam + .4 * noise((size, size), (40, 40), 2, 8) * foam, .85 - .6 * foam)


SKINS = {"glass": bottle_glass, "ale": ale, "oak": partial(material, OAK, (98, 52, 35), 1, 512),
         "willow": partial(material, WILLOW, (122, 84, 52), 2, 512),
         "cork": partial(material, Stuff("Rock030", .5, relief=1.2, contrast=.6, gloss=.08), (150, 112, 72), 3, 256)}
LOOKS = {"silver": SILVER, "ale": Look(glossiness=80, specular=1.0),
         "glass": Look(glossiness=140, specular=1.6, mirror=.9, cube="textures" + chr(92) + "cubemaps" + chr(92) + "shinyglass_e.dds")}
MODELS = {"ss_obj02": jar, "ss_obj06": lidded_jar, "tv_bottl": bottle, "tv_bmugg": tankard}
FAMILY = Family("tableware", MODELS, SKINS, LOOKS, reach=9.0, shade=.6, thin=(.25, 1.0, 2.0, 2.0))

if __name__ == "__main__":
    run(FAMILY, __doc__)
