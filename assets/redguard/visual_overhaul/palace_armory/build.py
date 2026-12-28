"""Build the palace armory: its plank walls between posts, the brick forge and flue, the weapon rack and the swinging arm."""
from dataclasses import replace
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import house, settled
from catacomb_rooms.pages import borrowed
from compose import Piece, Set, composed
from jail.pages import stained
from palace_halls.pages import FITTINGS as HALLS, SKINS as HALL_SKINS
from palace_kitchen.pages import SKINS as KITCHEN
from plated import Drawing, carve
from relief import Layer, box, carved, every, rim
from remodel import Family, Look, Model, run
from scans import Stuff, surface

BRICK = Stuff("Rock051", .5, relief=3.4, contrast=1.1, gloss=.1, hue=.25)
MORTAR = Stuff("Ground048", .5, relief=2.6, contrast=1.0, gloss=.05, hue=.2)
IRON = Stuff("Metal023", .6, relief=1.6, contrast=.7, gloss=.4, hue=.1)
LAID = {"corner": 4.0, "ragged": 3.5, "bevel": 7.0, "gap": 9.0, "lift": 12.0, "keep": .7, "hewn": 5.0}
#: Where the bricks of each course end on the brick pages, in source pixels.
COURSES = {"127_8": ((26, 51, 77, 102), (42, 67.5, 94, 119.5), (23.5, 51, 77, 102), (8, 34, 60, 86, 111), (25, 51, 77, 101.5), (17.5, 43, 69, 94, 120), (25.5, 51, 76, 102.5), (8.5, 34, 60, 86, 111)),
           "127_9": ((24, 50), (18, 43), (24, 51), (7, 34, 58)), "127_7": ((18.5, 38, 57, 75, 95, 114), (12, 32, 51, 70, 90, 110), (18.5, 38, 57, 76, 95, 114), (6, 25, 45, 63, 82, 102, 121)) * 4}
WIDTHS = {"127_8": 128, "127_9": 64, "127_7": 128}


def bricks(page):
    """Every brick of a page, course by course."""
    wide, laid = WIDTHS[page], []
    for number, ends in enumerate(COURSES[page]):
        around = (ends[-1] - wide, *ends, ends[0] + wide)
        laid += [Piece(left, 16 * number + .4, right, 16 * number + 16) for left, right in zip(around[:-1], around[1:])]
    return tuple(laid)


def brickwork(page):
    """A wall of rough brick, with the soot the source shows on it."""
    return stained(composed(page, [Set(bricks(page), BRICK, **LAID)], MORTAR, scale=16 if page == "127_9" else 8, blur=5.0, fill=(14, 9, 7)), page, page)


def joints(page):
    """The seams between a page's bricks."""
    courses = COURSES[page]
    return every(*(box(-9, 16 * row - .8, WIDTHS[page] + 9, 16 * row + .8) for row in range(len(courses) + 1)), *(box(x - .8, 16 * row, x + .8, 16 * row + 16) for row, ends in enumerate(courses) for x in ends))


HATCH = (Layer(rim(box(0, 0, 16, 16), 3), 1.0, IRON, (214, 214, 210), lift=6.0), Layer(box(3, 3, 13, 13), -2.0, IRON, (8, 14, 16), lift=4.0))
LAYERS = {**{page: (Layer(joints(page), -1.4, MORTAR),) for page in ("127_7", "127_8")}, "213_7": HATCH}


def hatch():
    """The small barred opening: a pale frame round the dark."""
    return carved("213_7", IRON, HATCH, (20, 20, 20), 32, 3.0)


#: The planked wall with its rails alone standing proud; its many planks stay in the texture.
RAILED = replace(HALLS["127_0"], parts=HALLS["127_0"].parts[1:])
SKINS = {**{page: partial(brickwork, page) for page in COURSES}, "213_7": hatch, "127_0": HALL_SKINS["127_0"], **{page: KITCHEN[page] for page in ("127_2", "125_6", "117_8")}, **{page: partial(borrowed, "town/pages.py", page) for page in ("132_1", "133_6")},
         "127_10": partial(surface, "127_10", MORTAR, scale=16, blur=2.0), "117_3": partial(surface, "117_3", MORTAR, blur=3.0)}


def room(shell, crease=14):
    """The armory or a part of it: brick joints cut in the model, planks, rails and doors standing proud."""
    model, shell = Model(), settled(shell)
    drawn = np.isin(shell.page, tuple(LAYERS))
    if drawn.any():
        carve(model, shell.pick(drawn), Drawing(LAYERS), 14.0, (8, 4, 3, 3))
    if not drawn.all():
        for skin, rows in house(shell.pick(~drawn), skins=SKINS, fittings={"127_0": RAILED}, crease=crease, deep=0.0, wear=.15).rows.items():
            model.rows.setdefault(skin, []).extend(rows)
    return model


STONE, WOOD = Look(True, glossiness=14, specular=.2), Look(True, glossiness=28, specular=.4)
LOOKS = {page: STONE for page in SKINS} | dict.fromkeys(("127_0", "127_2", "125_6", "117_8", "132_1", "133_6"), WOOD)
FAMILY = Family("palace_armory", dict.fromkeys(("piarmory", "ar_forge", "pifrshft", "ar_rack", "piswgarm"), room), SKINS, LOOKS, reach=90.0, shade=.6)

if __name__ == "__main__":
    run(FAMILY, __doc__)
