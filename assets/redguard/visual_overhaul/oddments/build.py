"""Build the last small things: two bone keys, a dead rat, two dwarven water spouts, a lake bed, a railing and three beams of light."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from bones.build import BONE
from building import house
import dwarven_halls.pages as dwarven
from joinery import Joiner, loft, material, patchy
import palace.build as palace
from parts import circle, lathe, resampled, sweep
from remodel import Family, Look, run
from scans import Stuff, surface
from setpiece import add_faces

HAIR = Stuff("Grass002", .5, relief=2.0, contrast=.8, gloss=.1, hue=.0)
SKIN = Stuff("Concrete034", .7, relief=.8, contrast=.7, gloss=.3, hue=.2)
THREAD = Stuff("Fabric030", .6, relief=2.0, contrast=.8, gloss=.1, hue=.2)
STEEL = Stuff("Metal023", relief=.8, contrast=.5, gloss=.7, hue=.2)
LIGHT = Stuff("Concrete034", 2.0, relief=.1, contrast=.12, gloss=.1, hue=.0)
BED = Stuff("Rock030", 1.4, relief=5.0, contrast=.55, gloss=.2, hue=.2)
WATER = Stuff("Concrete034", 1.4, relief=1.2, contrast=.3, gloss=.8, hue=.1)


def tusks(shell):
    """The greater bone key: two curved, tapering bones, bound in black cord where each broke from its raw root."""
    model = Joiner(seed=5, vary=.06)
    for number, way in enumerate((1, -1)):
        path = resampled(np.array(((0, 0, 3.2 * way), (0, .2, 14 * way), (0, 1.2, 31 * way), (0, 4.0, 44 * way), (0, 6.4, 53 * way), (0, 5.2, 58.5 * way))), 22)
        out = np.linspace(0, 1, 22)
        wide = np.interp(out, (0, .06, .14, .5, .9, 1), (1.75, 1.95, 1.75, 1.45, .6, .05)) * (1 + .03 * np.sin(np.arange(22) * 2.3 + number))
        model.add("bone", sweep(path, wide, 12, (1.0, 40.0)))
        model.add("flesh", lathe((0, 0, 3.6 * way), (0, 0, -way), ((-1.6, 1.98), (-.4, 2.0), (.3, 1.7), (.7, .9), (.5, .02)), 12, (1.0, 10.0)))
        for start in (7.4, 12.2):
            turn = np.linspace(0, 6 * np.pi, 49)
            loop = np.column_stack([1.86 * np.cos(turn), .3 + 1.86 * np.sin(turn), way * (start + .34 * turn / np.pi / 2 * 1.6)])
            model.add("cord", sweep(loop, .3, 5, (.5, 8.0)))
    return model


def pin(shell):
    """The lesser bone key: a bone pin stained red, its point shod in steel, its head wound in green thread."""
    model = Joiner(seed=6, vary=.05)
    model.add("red bone", lathe((0, 0, 0), (0, 0, 1), ((-25.5, .52), (-12, .56), (4, .5), (18, .54), (25.5, .5), (27, .7), (30.4, .95), (31.3, .9), (31.4, .02)), 10, (1.0, 24.0)))
    model.add("steel", lathe((0, 0, 0), (0, 0, 1), ((-31.4, .02), (-28.6, .5), (-25.6, .64), (-25, .64), (-24.8, .5)), 10, (1.0, 16.0)))
    turn = np.linspace(0, 16 * np.pi, 97)
    model.add("green", sweep(np.column_stack([.62 * np.cos(turn), .62 * np.sin(turn), 24.2 + turn / (16 * np.pi) * 4.6]), .3, 5, (.5, 8.0)))
    return model


def rat(shell):
    """A dead rat lying on its belly: pointed snout, round ears, thin feet and a bare tail."""
    model = Joiner(seed=7, vary=.05)
    spine = ((-8.2, .5, -2.1), (-7, 1.7, -1.6), (-4, 3.0, -.4), (0, 3.4, .1), (4, 2.9, -.1), (6.4, 2.0, -.6), (8.6, 1.9, -.7), (10.6, 1.2, -1.4), (12.4, .55, -2.0), (13, .15, -2.1))
    loops = [np.column_stack([wide * circle(14)[:-1, 0], np.full(14, y), high + .88 * wide * circle(14)[:-1, 1]]) for y, wide, high in spine]
    model.lay("hair", loft, [np.maximum(loop, (-9, -99, -3.0)) for loop in loops], crease=80.0, tile=16)
    model.add("tail", sweep(resampled(np.array(((0, -7.6, -2.2), (.8, -10, -2.6), (-.2, -12.6, -2.7), (-1.6, -14.4, -2.7), (-1.0, -16, -2.8))), 14), np.linspace(.62, .1, 14), 7, (1.0, 6.0)))
    for side in (-1, 1):
        model.add("tail", lathe((1.35 * side, 8.6, .55), (.5 * side, .5, .7), ((-.1, .1), (0, .8), (.12, .95), (.2, .8), (.08, .1)), 10, (1.0, 6.0)))
        for y, out in ((-3.6, 3.7), (5.0, 3.0)):
            model.add("tail", sweep(resampled(np.array(((side * (out - 1.4), y, -2.2), (side * out, y + .5, -2.6), (side * (out + .6), y + 1.9, -2.8))), 6), np.linspace(.6, .22, 6), 6, (1.0, 6.0)))
        model.add("eye", lathe((.98 * side, 10.4, -.95), (side, .3, .4), ((-.2, .05), (-.1, .26), (.1, .22), (.2, .03)), 8, (1.0, 4.0)))
    return model


def bed(shell):
    """The lake's rim and bed of gray rock."""
    return house(shell, SKINS, crease=40, deep=12.0, wear=.5)


def tube(model, skin, radius, low, high):
    """A round beam standing on the z axis."""
    model.add(skin, lathe((0, 0, 0), (0, 0, 1), ((low, radius), (high, radius)), 18, (2.0, 200.0)))


def bolts(shell):
    """The dwarven eye's red beam, a bright heart in a clear sheath, and the four sparks it throws along the floor."""
    model = Joiner(seed=8, vary=0.0)
    tube(model, "beam", 7.4, -326, 298)
    tube(model, "heart", 3.0, -326, 298)
    add_faces(model, shell.on("46_2").split(60), 40, .0)
    return model


def shaft(shell):
    """The lighthouse's beam: a cone of light, clearer toward its rim."""
    model, ring = Joiner(seed=9, vary=0.0), circle(20)[:-1]
    for skin, share in (("shaft", 1.0), ("shaft", .6)):
        model.lay(skin, loft, [np.column_stack([np.full(20, x), share * wide * ring[:, 0], share * tall * ring[:, 1]]) for x, wide, tall in ((0, 8, 45), (1024, 16, 61), (2048, 24, 77))], crease=80.0, tile=512)
    return model


def blast(shell):
    """The bridge's burst: a round column of fire, pale at its top, in a ring of blue and yellow flashes."""
    model = Joiner(seed=10, vary=0.0)
    shell.page = np.where(shell.page == "feffc7", "46_0", shell.page)
    add_faces(model, shell.rounded(50, .85, 24, .12), 60, .0)
    return model


SKINS = {"flesh": partial(material, SKIN, (128, 40, 40), 2, 256), "bone": partial(patchy, BONE, (152, 116, 80), (((184, 150, 112), .25, .6), ((84, 62, 44), .26, .6)), 5, 512, .35, (6, 6), 1.2), "cord": partial(material, THREAD, (30, 26, 20), 3, 256), "green": partial(material, THREAD, (24, 70, 20), 4, 256), "red bone": partial(material, SKIN, (142, 32, 20), 5, 256),
         "steel": partial(material, STEEL, (150, 156, 164), 6, 256), "hair": partial(material, HAIR, (66, 63, 60), 7, 512), "tail": partial(material, SKIN, (150, 104, 88), 8, 256), "eye": partial(material, STEEL, (10, 9, 9), 9, 64),
         "3_0": partial(surface, "3_0", WATER, blur=1.4, form=.7), "3_1": dwarven.SKINS["3_1"], "05058f": partial(material, WATER, (14, 60, 96), 1, 128), "267_5": partial(surface, "267_5", BED, blur=3.0, form=.5),
         "117_8": palace.SKINS["117_8"], "8dabb7": partial(material, STEEL, (66, 26, 20), 2, 64),
         "beam": partial(material, LIGHT, (206, 22, 14), 1, 64), "heart": partial(material, LIGHT, (255, 150, 120), 2, 64), "shaft": partial(material, LIGHT, (228, 220, 120), 3, 64),
         "46_0": partial(surface, "46_0", LIGHT, blur=3.0), "46_1": partial(material, LIGHT, (40, 170, 226), 4, 64), "46_2": partial(material, LIGHT, (250, 206, 90), 5, 64)}
WET, GLOWING = Look(True, glossiness=90, specular=.9), Look(True, glossiness=5, specular=0.0, glow=1.6)
LOOKS = {"bone": Look(True, glossiness=35, specular=.4), "flesh": Look(True, glossiness=60, specular=.7), "red bone": Look(True, glossiness=45, specular=.5), "steel": Look(True, glossiness=60, specular=1.0, mirror=.4),
         "eye": Look(True, glossiness=90, specular=1.2), **dict.fromkeys(("3_0", "3_1", "05058f"), WET), **dict.fromkeys(("heart", "46_0", "46_1", "46_2"), GLOWING),
         "beam": Look(True, glossiness=5, specular=0.0, glow=1.4, solid=.4), "shaft": Look(True, glossiness=5, specular=0.0, glow=1.0, solid=.16)}
PLAIN = partial(house, skins=SKINS, deep=0.0, wear=.1)
MODELS = {"rgitem80": tusks, "rgitem81": pin, "rat": rat, "nclake01": bed, "lasra001": bolts, "beama001": shaft, "efcta001": blast, **dict.fromkeys(("dr_wa01", "dr_wa02", "railing"), PLAIN)}
FAMILY = Family("oddments", MODELS, SKINS, LOOKS, reach=8.0, shade=.4)

if __name__ == "__main__":
    run(FAMILY, __doc__)
