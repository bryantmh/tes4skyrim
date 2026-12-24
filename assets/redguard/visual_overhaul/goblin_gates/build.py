"""Build the goblins' gates: thick planking under riveted iron straps, and the rusted plates and bars that lock them."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import settled
from joinery import Joiner, patchy
from relief import Layer, box, carved, emboss, every, oval, stroke
from remodel import Family, Look, Model, run
from scans import Stuff, surface
from setpiece import add_faces, piece

OAK, IRON = Stuff("Wood062", .8, relief=2.4, contrast=1.5, gloss=.16, hue=.25), Stuff("Metal023", .8, relief=1.8, contrast=.9, gloss=.4, hue=.4)
RUST = Stuff("Rust004", .9, relief=2.4, contrast=1.0, gloss=.25, hue=.3)
#: The studs the page draws down its strap, in its own pixels.
STUDS = tuple(((x - 600) / 1.172, (y - 600) / 1.172) for x, y in (
    (731, 606), (718, 619), (745, 619), (731, 636), (720, 654), (745, 654), (726, 681), (737, 681), (718, 708), (745, 706), (731, 727), (718, 744), (745, 744), (731, 758), (720, 771),
    (745, 769), (731, 787), (720, 804), (743, 804), (726, 831), (737, 831), (718, 858), (745, 858), (731, 875)))
SEAMS = every(*(stroke(1.6, (-20, y), (150, y + tilt)) for y, tilt in ((38, .8), (83, -.6), (121, .5), (169, -.9), (214, .7), (255.6, 0))))
LAYERS = (Layer(every(*(oval(x, y, 3.0) for x, y in STUDS)), 5.0, IRON, (128, 128, 128), 6.0, 5.0, wear=.5),
          Layer(box(96.5, -20, 128.0, 276), 2.6, IRON, (66, 54, 52), 9.0, 3.0, wear=.4), Layer(SEAMS, -2.2, OAK, (38, 20, 8), 9.0))

#: The iron strap that edges the passage's gate, and the studs driven through it.
STUDDED = (Layer(every(*(oval(x, y, 2.6) for x, y in ((1.5, 6), (11.5, 17), (9, 47), (4.5, 70), (8.5, 93), (11.5, 124)))), 3.0, IRON, (120, 114, 110), 7.0, 6.0, wear=.4),)


def planked_page():
    """The gates' face: boards laid across, dark at their seams, one strap to each width of it."""
    return carved("175_0", OAK, LAYERS, (128, 74, 32), seed=2)


def studded_page():
    """The rusted strap along the edges of the passage's gate."""
    return carved("176_1", RUST, STUDDED, scale=12, blur=2.0, seed=3)


def gate(shell):
    """A gate of planks: its faces strapped and studded, its cut edges plain timber, its locks rusted plates."""
    model, shell = Model(), settled(shell)
    if "175_0" in shell.page:
        emboss(model, shell.on("175_0"), "175_0", LAYERS, 14.0, limit=(14, 6, 3.4, 3.4))
    if "176_1" in shell.page:
        emboss(model, shell.on("176_1"), "176_1", STUDDED, 8.0, limit=(8, 4, 2.4, 2.4))
    for page in np.setdiff1d(np.unique(shell.page), ("175_0", "176_1")):
        add_faces(model, shell.on(page).split(40), 40, .05)
    return model


def rusted(shell):
    """A frame of rusted iron, its edges eaten round."""
    return piece(shell, SKINS, crease=0, deep=1.6, wear=.12)


def barred(shell):
    """The iron door: a slab of rust with its window's three riveted bars set in top and bottom."""
    model, bars = Joiner(seed=3), shell.on("176_1").points
    low, high = bars[:, 2].min(), bars[:, 2].max()
    for skin, rows in rusted(shell.pick(np.array([not on_bar(face) for face in shell.points[shell.faces]]))).rows.items():
        model.rows.setdefault(skin, []).extend(rows)
    for y in (-113, -91, -71):
        model.box("bar", (-22.6, y - 3.6, low - 2), (-15.4, y + 3.6, high + 2), 2, bevel=.8, stations=2)
        for side in (-1, 1):
            model.rivets("bar", [(-19 + side * 3.6, y + .8 * (-1) ** k, z) for k, z in enumerate(np.linspace(low + 6, high - 6, 5))], (side, 0, 0), 1.7, 1.5)
    return model


def on_bar(face):
    """Whether a face of the iron door is part of the bars or of what the source hides behind them."""
    return (face[:, 0] > -30).all() and (face[:, 0] < -8).all() and (face[:, 2] > 111).all()


SKINS = {"175_0": planked_page, "175_1": partial(surface, "175_1", OAK, scale=16), "176_1": studded_page, "176_0": partial(surface, "176_0", RUST, blur=2.0, form=.6),
         "bar": partial(patchy, IRON, (74, 60, 58), (((104, 58, 32), .3, .6),), 4, 512, .4)}
LOOKS = {**dict.fromkeys(("175_0", "175_1"), Look(True, glossiness=22, specular=.35)), **dict.fromkeys(("176_0", "176_1"), Look(True, glossiness=30, specular=.5)), "bar": Look(True, glossiness=40, specular=.8)}
MODELS = {"cv_pass": gate, **dict.fromkeys(("cv_dor01", "cv_dor02", "cv_spdr1", "cv_spdr2"), gate), "cv_dor03": rusted, "cv_dor04": rusted, "cv_dor06": barred}
FAMILY = Family("goblin_gates", MODELS, SKINS, LOOKS, reach=30.0, shade=.55, thin=(1.0, 1.4, 1.6, 1.6))

if __name__ == "__main__":
    run(FAMILY, __doc__)
