"""Build the wreck in the goblin caverns: a hull of split strakes under a heavy rail, its log ceiling, and the planks torn off it."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import settled
from plated import Drawing, carve
from relief import Layer, box, broken, carved, polygon
from remodel import Family, Look, Model, run
from scans import Stuff, surface
from setpiece import add_faces

OAK = Stuff("Wood062", .8, relief=3.2, contrast=1.5, gloss=.14, hue=.2)
ROTTEN = Stuff("Wood067", .8, relief=3.6, contrast=1.5, gloss=.1, hue=.2)


def strakes(*edges, high=4.0):
    """Planks lying between `edges` down the page, each standing off the wall a little more or less than the next."""
    return tuple(Layer(box(-40, top + .7, 168, foot - .7, 1.0), high + 1.3 * (-1) ** number + .4 * (number % 3), OAK, None, 9.0, 4.0, wear=.45) for number, (top, foot) in enumerate(zip(edges, edges[1:])))


def rotten(*line):
    """The part of the lowest plank whose face has split away along `line`."""
    return Layer(polygon((-40, line[0][1]), *line, (168, line[-1][1]), (168, 300), (-40, 300)), .8, ROTTEN, None, lift=1.0, wear=.1)


LAYERS = {"179_0": (Layer(box(-40, 6, 168, 37.5, 2), 13.0, OAK, None, 10.0, 16.0, wear=.5), rotten((10, 237), (40, 236), (70, 234), (78, 229), (88, 232), (106, 231), (115, 239)), *strakes(39, 78, 113.5, 149.5, 184.5, 220, 300)),
          "179_1": (Layer(box(-40, -20, 168, 23, 2), 13.0, OAK, None, 10.0, 16.0, wear=.5), rotten((10, 109), (40, 108), (70, 106), (78, 101), (88, 104), (106, 103), (115, 111)), *strakes(24, 56.5, 92, 170)),
          "179_2": tuple(Layer(box(-40, top + .8, 168, foot - .8, 3), high, OAK, None, 10.0, 18.0, wear=.4) for top, foot, high in ((-9, 16, 8), (16, 33, 5), (33, 51, 9), (51, 62.6, 4), (62.6, 80, 7), (80, 96, 5), (96, 112.6, 8), (112.6, 140, 8)))}
DRAWING = Drawing(LAYERS, {})
ENDS = ("179_3", "179_4", "179_5", "179_6")


def wreck(shell, fineness=14.0, torn=3.0):
    """A piece of the hull: its strakes, rail and logs stand apart, and its broken ends are splintered."""
    model, shell = Model(), settled(shell)
    faced = np.isin(shell.page, tuple(LAYERS))
    if faced.any():
        carve(model, shell.pick(faced), DRAWING, fineness, tuple(fineness * share for share in (.8, .4, .25, .25)))
    if not faced.all():
        add_faces(model, shell.pick(~faced).split(3 * fineness).softened(2, .3, 40), 40, .08)
    ends = shell.pick(~faced)
    return broken(model, ends.split(1.5 * fineness).points, torn, 2.2 * fineness, 1.6 * fineness, 6 * fineness) if len(ends.faces) else model


def hull_page(page):
    """A page of the hull's planks."""
    return carved(f"redcave/{page}", ROTTEN, LAYERS[page], scale=10, blur=2.2, form=.4, seed=len(LAYERS[page]))


SKINS = {**{page: partial(hull_page, page) for page in LAYERS}, **{page: partial(surface, f"redcave/{page}", OAK, scale, 2.0, form=.8) for page, scale in zip(ENDS, (16, 10, 8, 8))}}
MODELS = {**dict.fromkeys(("cv_ship1", "cv_ship2", "cv_ship3"), wreck), "cv_ship4": partial(wreck, fineness=6.0, torn=1.2), **dict.fromkeys(("cv_ship5", "cv_ship6", "cv_debr2", "cv_debr3"), partial(wreck, fineness=6.0, torn=1.5))}
FAMILY = Family("goblin_wreck", MODELS, SKINS, dict.fromkeys(SKINS, Look(True, glossiness=18, specular=.3)), reach=50.0, shade=.6, thin=(3, 2.4, 2, 2))

if __name__ == "__main__":
    run(FAMILY, __doc__)
