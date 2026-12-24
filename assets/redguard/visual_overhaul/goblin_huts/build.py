"""Build the goblins' huts and lookouts: dyed hide stretched in pole frames, bark-strip roofs, crooked green legs, ruined stone eaves, and white stone blocks."""
from dataclasses import replace
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import settled
from goblin_bridge.build import log
from joinery import Joiner, material, patchy
from parts import resampled, sweep
from relief import Layer, box, broken, carved, emboss, every, less
from remodel import Family, Look, Model, run
from scans import Stuff, surface
from setpiece import add_faces, boxed, piece

HIDE = Stuff("Ground048", .5, relief=2.4, contrast=.9, gloss=.2, hue=.15)
WOOD = Stuff("Wood062", .8, relief=2.4, contrast=1.3, gloss=.2, hue=.2)
BARK = Stuff("Bark012", .7, relief=3.0, contrast=1.0, gloss=.12, hue=.2)
ROCK = Stuff("Rock030", relief=2.4, contrast=.8, gloss=.14, hue=.1)
PALE = Stuff("Rock030", relief=2.4, contrast=.5, gloss=.14, hue=.05)
WHOLE, POLE = box(-300, -300, 600, 600), (96, 74, 32)
#: The roof page's six strips of bark (left, right, height).
STRIPS = ((-9, 20, 3.0), (21.5, 41, 5.0), (42.5, 62.5, 2.5), (64, 84, 5.5), (85.5, 105, 3.0), (106.5, 137, 4.6))
LAYERS = {
    "11_3": (Layer(less(WHOLE, box(12, 15, 115, 112)), 3.0, WOOD, POLE, 9.0, 5.0, wear=.5),),
    "11_1": (Layer(box(-300, 110, 600, 600), 3.0, WOOD, POLE, 9.0, 5.0, wear=.5),),
    "11_0": (Layer(box(-300, 235.5, 600, 600), 4.0, WOOD, POLE, 9.0, 5.0, wear=.5),),
    "11_2": tuple(Layer(box(left, -300, right, 600), high, BARK, None, 8.0, 5.0, wear=.4) for left, right, high in STRIPS),
    "178_7": (Layer(box(13, 9, 52, 53), -14.0, ROCK, (14, 15, 18), 12.0, wear=0), Layer(less(box(5, 4, 60, 61), box(7, 6, 58, 59)), -1.2, ROCK, (74, 74, 74), 6.0)),
    "178_5": (Layer(every(box(-300, 13, 600, 16.5), box(-300, 111.5, 600, 115.5)), -2.4, ROCK, (52, 52, 54), 8.0), Layer(every(box(-300, 4.5, 600, 13), box(-300, 115.5, 600, 123)), 2.2, ROCK, None, 8.0, 5.0, wear=.4))}
HOW = {"11_3": {"scale": 12, "color": (16, 84, 56), "bright": 1.35}, "11_1": {"scale": 10, "blur": 9.0, "bright": 1.2}, "11_0": {"blur": 9.0, "bright": 1.2}, "11_2": {"blur": 2.0, "bright": 1.25}, "178_5": {"form": .4}, "178_7": {"scale": 12, "color": (118, 118, 116)}}
GROUND = {"11_2": BARK, "178_7": ROCK, "178_5": ROCK}
#: The two loose frames of poles, as lines of places, and how thick they are.
FRAMES = {"cv_hous1": (((195, 220, 61), (-71, 162, -69), (-195, 159, -69)), ((195, -115, 61), (-71, -256, -44), (-161, -262, -34)), ((-88, 185, -72), (-88, -285, -46))),
          "cv_hous4": (((-237, -29, -194), (-219, -5, 97), (-219, -5, 265)), ((173, 21, -194), (173, -5, 58), (173, -5, 191)), ((-240, -5, 98), (196, -5, 57)))}
#: The white stone blocks and pillars that stand about the caverns.
BLOCKS = ("cv_a1", "cv_a21", "cv_a22", "cv_a23", "cv_a24", "cv_b1", "cv_b21", "cv_b22", "cv_b23", "cv_c1", "cv_c21", "cv_c22", "cv_c23", "cv_pilr1", "cv_pilr2", "cv_pilr3")


def cut_page(stem):
    """The texture of a carved page."""
    return carved(stem, GROUND.get(stem, HIDE), LAYERS[stem], **HOW[stem])


def carcass(shell, fineness=12.0, limit=(12, 6, 3.4, 3.4)):
    """The hide panels, boards and roofs of a hut: frames and strips stand out, plain timber is only split."""
    model, shell = Model(), settled(boxed(shell, ("061003",), "179_6"))
    for page in np.unique(shell.page):
        if page in LAYERS:
            emboss(model, shell.on(page), page, LAYERS[page], fineness, limit=limit)
        else:
            add_faces(model, shell.on(page).split(60), 40, .06)
    return model


def lookout(shell):
    """A lookout: its hide boxes on four crooked legs, each a knotty green trunk through the source's three-sided one."""
    legs, model = shell.on("177_0", "177_1"), Joiner(seed=4, vary=.1)
    model.rows = carcass(shell.pick(~np.isin(shell.page, ("177_0", "177_1"))), 7.0, (6, 3, 2, 2)).rows
    for leg in legs.pieces():
        spots = leg.points[np.argsort(leg.points[:, 2])].reshape(-1, 3, 3).mean(1)
        path = resampled(spots, 25)
        knots = np.abs(np.sin(np.arange(25) * np.pi / 6 + model.rng.uniform(0, 3))) ** 8
        radius = np.linspace(9.2, 7.4, 25) * (1 + .22 * knots + model.rng.uniform(-.05, .05, 25))
        radius[[0, -1]] *= .8
        path[1:-1, :2] += model.rng.uniform(-.8, .8, (23, 2))
        model.add("green", sweep(path, radius, 9, (1.0, 60.0)), model.rng.uniform(.85, 1.1))
    return model


def poles(name, shell):
    """A loose frame of hewn poles, lashed where they cross."""
    model = Joiner(seed=6, vary=.1)
    for line in FRAMES[name]:
        for start, end in zip(line, line[1:]):
            way = np.subtract(end, start) / np.linalg.norm(np.subtract(end, start))
            up = (0, 1, 0) if abs(way[2]) > .7 else (0, 0, 1)
            log(model, "pole", (start - 6 * way, end + 6 * way), 16.0, 16.0, 12, 7, up, .62)
    return model


def frame_one(shell):
    """The frame that lies on its side."""
    return poles("cv_hous1", shell)


def frame_two(shell):
    """The standing frame of two posts and a beam."""
    return poles("cv_hous4", shell)


def torn(shell):
    """A thing of one stuff, rough all over and worn along its edges."""
    return piece(settled(shell), SKINS, deep=7.0, wear=.25)


def eaves(shell):
    """The broken stone eaves: a rough slab with its row of square drain holes really sunk."""
    model = torn(shell.on("178_6"))
    emboss(model, settled(shell).on("178_7"), "178_7", LAYERS["178_7"], 8.0, limit=(8, 4, 3, 3))
    return model


def block(shell):
    """A white stone block or pillar: chipped edges, its square holes sunk and its two collars standing out."""
    shell, model = settled(boxed(shell, ("178_6",), "178_6", 200.0)), Model()
    add_faces(model, shell.on("178_6").split(12).softened(2, .3, 40), 40, .05)
    for page in np.intersect1d(shell.page, ("178_5", "178_7")):
        emboss(model, shell.on(page), page, tuple(replace(layer, height=max(layer.height, -1.2)) for layer in LAYERS[page]), 5.0, limit=(5, 2.6, 2, 2))
    return broken(model, shell.on("178_6").split(6).points, 1.6, 8.0, 8.0, 26.0)


SKINS = {**{page: partial(cut_page, page) for page in LAYERS}, "12_0": partial(surface, "12_0", ROCK, blur=4.0, scale=12), "12_1": partial(surface, "12_1", ROCK, blur=4.0, scale=12),
         "178_6": partial(surface, "178_6", PALE, blur=2.0, form=.6), "167_0": partial(surface, "167_0", HIDE, blur=4.0, form=.8),
         **{page: partial(material, WOOD, color, 3 + number) for number, (page, color) in enumerate((("179_6", (48, 37, 18)), ("179_5", (66, 51, 24)), ("179_3", (58, 48, 24))))},
         "pole": partial(patchy, WOOD, (112, 86, 32), (((58, 40, 18), .25, .7), ((140, 112, 44), .2, .5)), 7), "green": partial(patchy, BARK, (34, 92, 62), (((14, 40, 30), .3, .7), ((78, 134, 100), .16, .6)), 8, 512)}
MODELS = {"cv_stand": torn, "cv_roof": eaves, "cv_post1": lookout, "cv_post2": lookout, "cv_house": carcass, "cv_debr1": carcass, **dict.fromkeys(BLOCKS, block), "cv_hous2": torn, "cv_hous3": partial(carcass, fineness=8.0, limit=(6, 3, 2, 2)),
          "cv_hous5": partial(carcass, fineness=5.0, limit=(3, 2, 1.4, 1.4)), "cv_hous1": frame_one, "cv_hous4": frame_two}
FAMILY = Family("goblin_huts", MODELS, SKINS, dict.fromkeys(SKINS, Look(True, glossiness=16, specular=.28)), reach=40.0, shade=.6, thin=(1.6, 2, 2, 2))

if __name__ == "__main__":
    run(FAMILY, __doc__)
