"""Build the palace walks: ramps between plaster walls with brick-edged pillars, blue mosaics, a stepped border and golden caps."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import settled
from parts import beam, lay_rail
from plated import Drawing, carve, halved
from relief import Layer, box, carved, every, oval, rim, star, stroke
from remodel import Family, Look, Model, run
from scans import Stuff, surface
from setpiece import add_faces, arrises

PLASTER, STONE = Stuff("PaintedPlaster006", relief=2.4, contrast=1.0, hue=.15), Stuff("Rock051", relief=1.6, contrast=.8, hue=.2)
SLAB = Stuff("Gravel023", .7, relief=3.0, contrast=1.35, hue=.8)
GOLD = Stuff("Metal007", .6, relief=2.6, contrast=1.2, gloss=.6)
TILE = Stuff("Concrete034", .6, relief=.7, contrast=.7, gloss=.5, hue=.2)
BLUE, PALE, BRICK, DARK, CAP = (92, 96, 150), (146, 112, 84), (128, 86, 50), (60, 38, 22), (72, 66, 58)


# ---------------------------------------------------------------------------
# What the walls show
# ---------------------------------------------------------------------------

def mosaics(size, *spots):
    """Blue star mosaics of half size `size`, each in a pale frame."""
    return (Layer(every(*(oval(x, y, .3 * size) for x, y in spots)), 3.4, TILE, PALE, dome=4.0),
            Layer(every(*(star(x, y, .86 * size) for x, y in spots)), 2.4, TILE, BLUE, lift=7.0, wear=.35, fade=.12),
            Layer(every(*(rim(box(x - size, y - size, x + size, y + size), .22 * size) for x, y in spots)), 1.6, TILE, PALE, lift=6.0))


def courses(*strips, tall):
    """Upright strips of bricks laid flat, each brick `tall` high: (dark joints, the bricks)."""
    joints = every(*(box(left, y - .13 * tall, right, y + .13 * tall) for left, top, right, bottom in strips for y in np.arange(top, bottom, tall)))
    return Layer(joints, .1, STONE, DARK, lift=-5.0, flat=True), Layer(every(*(box(*strip) for strip in strips)), 3.0, STONE, BRICK, lift=9.0)


def slants(wide, start, end):
    """The joints of a band of slanting bricks from `start` to `end`."""
    start, way = np.array(start, float), np.subtract(end, start)
    long = np.linalg.norm(way)
    along = way / long
    lean = .5 * wide * np.array((along[0] - along[1], along[0] + along[1]))
    middles = start + np.arange(wide / 2, long, .8 * wide)[:, None] * along
    return [stroke(.16 * wide, tuple(middle - lean), tuple(middle + lean)) for middle in middles]


def border(wide, *lines):
    """A band of slanting bricks along `lines`: (its dark joints, the band)."""
    marks = [mark for line in lines for mark in slants(wide, *line)]
    return Layer(every(*marks), .1, STONE, DARK, lift=-4.0, flat=True), Layer(every(*(stroke(wide, *line) for line in lines)), 3.6, STONE, BRICK, lift=9.0, dome=5.0)


def caps(*boxes):
    """The pillars' stone necks."""
    return Layer(every(*(box(*one) for one in boxes)), 4.4, STONE, CAP, lift=10.0)


LAYERS = {
    "65_0": (*mosaics(8.6, (227, 46), (227, 84), (227, 124), (27, 190), (27, 232)), caps((197, -9, 265, 22), (-9, 144, 56, 167)),
             *courses((198, 22, 211, 170), (244, 22, 265, 130), (-9, 167, 11, 265), (45, 167, 57, 265), tall=9), *border(11, ((57, 205), (196, 94)))),
    "65_1": (*mosaics(6.6, (154, 22), (154, 46), (241, 22), (241, 46)), caps((138, -9, 170, 10), (225, -9, 265, 10)),
             *courses((139, 10, 146, 74), (163, 10, 170, 64), (225, 10, 232, 64), (250, 10, 265, 64), tall=5), *border(6.4, ((-4, 95), (139, 37)), ((170, 35), (225, 35)))),
    "65_2": (*mosaics(6.6, (135, 20), (135, 39), (135, 57), (238, 20), (238, 39), (238, 57)), caps((118, -9, 153, 10), (220, -9, 265, 10)),
             *courses((118, 10, 125, 77), (146, 10, 153, 64), (220, 10, 227, 64), (250, 10, 265, 64), tall=5), *border(6.4, ((-4, 95), (118, 37)), ((153, 35), (220, 35)))),
    "65_4": (*mosaics(5.4, (15.5, 28), (15.5, 48)), caps((-9, -9, 41, 15)), *courses((-9, 15, 6.4, 73), (25, 15, 41, 73), tall=5)),
    "66_2": (Layer(every(stroke(3.4, (-9, 87), (40, 84), (90, 82), (137, 87)), stroke(3.0, (-9, 106), (60, 107), (137, 106))), 1.6, GOLD, None, 9.0, 5.0),)}


# ---------------------------------------------------------------------------
# Building
# ---------------------------------------------------------------------------

def walk(shell):
    """One walk: its walls carved, their copings worn round, and ribs of gold down the caps' corners."""
    model, shell = Model(), settled(shell)
    carve(model, shell.on("65_0", "65_1", "65_2", "65_4"), Drawing(LAYERS), 9.0, (8, 5, 3, 3))
    model.add("66_2", halved(shell.on("66_2").rows(30), 13.0))
    lay_rail(model, "66_2", arrises(shell, ("66_2",), 25), beam(2.6, 2.2), 12, 14)
    add_faces(model, shell.on("65_3").split(40).softened(1, .4, 40), 40)
    add_faces(model, shell.on("65_5").split(90), 40)
    return model


def drawn(page):
    """A carved page, looked up here so a worker can paint it."""
    if page == "66_2":
        return carved(page, GOLD, LAYERS[page], (206, 142, 40), form=.9, bright=1.25)
    return carved(page, PLASTER, LAYERS[page], blur=6.0, form=.2, scale=16 if page == "65_4" else 8, bright=1.35)


SKINS = {page: partial(drawn, page) for page in LAYERS} | {"65_3": partial(surface, "65_3", SLAB, blur=3.0, form=.5, scale=16), "65_5": partial(surface, "65_5", SLAB, blur=2.4, form=.7)}
FAMILY = Family("palace_walks", {"plwlkfb": walk, "plwlkrl": walk}, SKINS,
                {**{page: Look(True, glossiness=14, specular=.25) for page in SKINS}, "66_2": Look(True, glossiness=60, specular=.9, mirror=.2)}, reach=70.0, shade=.65)

if __name__ == "__main__":
    run(FAMILY, __doc__)
