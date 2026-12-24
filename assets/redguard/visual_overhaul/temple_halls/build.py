"""Build the temple's hall and its furniture: tiled floor, fluted pillars, silver script on blue enamel, the drum of
seasons and moons under the starry dome, the altar and its lid, the candle tier and the bench."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import settled
from compose import Piece, Set, composed
from mold import lay_mold
from plated import Drawing, carve
from relief import Layer, box, carved, every, less, oval, polygon, rim, stroke, within
from remodel import Family, Look, Model, run
from scans import Stuff, surface
from scenes import ENAMEL, GILT, PHASES, SEASONS, panel, relief_of, script
from setpiece import add_faces, boxed, piece
import temple.build as temple

MARBLE = Stuff("Rock030", .8, relief=.3, contrast=.5, gloss=.6, hue=.2)
SILVER = Stuff("Metal023", .6, relief=1.0, contrast=.5, gloss=.75, hue=.1)
OAK = Stuff("Wood067", .8, relief=2.2, contrast=1.05, gloss=.2, hue=.25, turn=90.0)
NIGHT = (13, 14, 30)
LAID = {"lift": 6.0, "corner": 2.0, "bevel": 4.0, "ragged": 1.5, "gap": 2.0, "keep": .7}
#: A floor tile's red border, one stone a side, and the pale stone in its middle.
BORDER = (Piece(16, 16, 98, 34), Piece(98, 16, 114, 98), Piece(34, 98, 114, 114), Piece(16, 34, 34, 114))
RAYS = np.radians(np.arange(8) * 45)


def burst(x, y, points=28):
    """The outline of the sun in the dome's crown: short rays round it, eight of them long."""
    turn = np.linspace(0, 2 * np.pi, 2 * points + 1)[:-1]
    away = np.where(np.arange(2 * points) % 2, 27.0, 33.0)
    return every(oval(x, y, 28), *(polygon((x, y), *((x + r * np.cos(t), y + r * np.sin(t)) for r, t in zip(away[i:i + 3], turn[i:i + 3]))) for i in range(0, 2 * points, 2) if i + 2 < 2 * points))


def swirl(x, y, size):
    """The four crescents that turn round a ring."""
    crescents = []
    for t in np.radians((20, 110, 200, 290)):
        middle = (x + .16 * size * np.cos(t), y + .16 * size * np.sin(t))
        crescents.append(less(within(oval(x, y, size), polygon((x, y), *((x + 2 * size * np.cos(t + a), y + 2 * size * np.sin(t + a)) for a in (-1.35, -.45, .1)))), oval(*middle, 0.70 * size)))
    return every(*crescents)


WINDOW = box(96, 96, 160, 160)
LAYERS = {
    "192_3": (Layer(every(*(box(x - 3.6, 4, x + 3.6, 123, 3.6) for x in range(0, 65, 16))), -2.6, MARBLE, (30, 36, 42), lift=16.0, wear=0),),
    "192_9": (Layer(swirl(128, 128, 15), 2.6, SILVER, (226, 226, 230), wear=0), Layer(oval(128, 128, 11), 1.6, SILVER, (150, 150, 154), dome=8.0, wear=0),
              Layer(burst(128, 128), 1.4, SILVER, (186, 186, 190), wear=0), Layer(every(*(stroke(5 if i % 2 == 0 else 4, (128, 128), (128 + 121 * np.cos(t), 128 + 121 * np.sin(t))) for i, t in enumerate(RAYS))), 2.4, SILVER, (140, 141, 148), dome=5.0, wear=.1),
              Layer(oval(128, 128, 122), 0.0, ENAMEL, NIGHT, lift=-4.0, flat=True, wear=0)),
    "192_6": (Layer(swirl(128, 128, 15.5), -1.4, SILVER, (214, 214, 218), wear=0), Layer(less(WINDOW, box(100, 100, 156, 156)), -1.0, SILVER, (120, 120, 124), wear=0), Layer(WINDOW, -2.6, ENAMEL, NIGHT, wear=0),
              Layer(rim(box(80, 80, 176, 176), 16.5), 4.0, OAK, (84, 68, 40), lift=14.0)),
    "192_10": (Layer(oval(32, 33, 11.5), 2.6, MARBLE, (104, 106, 108), dome=12.0), Layer(rim(oval(32, 33, 14.5), 3.0), -1.4, MARBLE, (40, 42, 46), wear=0), Layer(box(6, 6, 58, 58, 2), 1.6, MARBLE, (92, 94, 98), lift=12.0))}
DRAWING = Drawing(LAYERS)


def chiseled(page):
    """One carved page, looked up here so a worker can paint it."""
    ground, how = {"192_3": (MARBLE, {"blur": 5.0}), "192_9": (GILT, {"color": (150, 108, 38)}), "192_6": (temple.CLAY, {"blur": 6.0, "form": .7}), "192_10": (MARBLE, {"blur": 6.0, "scale": 16})}[page]
    return carved(page, ground, LAYERS[page], **how)


SKINS = {**{page: temple.SKINS[page] for page in ("190_1", "190_5", "190_6", "191_0", "trim")}, **{page: partial(panel, page) for page in (*SEASONS, *PHASES)}, **{page: partial(chiseled, page) for page in LAYERS},
         "192_7": partial(composed, "192_7", [Set((Piece(-20, -20, 150, 150),), temple.SANDSTONE, **{**LAID, "lift": 1.0}), Set((*BORDER, Piece(34, 34, 98, 98)), temple.SANDSTONE, **LAID)], temple.SANDSTONE, blur=5.0),
         "192_2": partial(script, ((16, 1),), 32, ((True, 2.4), (True, 29.6))), "192_1": partial(script, tuple((y, 1 - 2 * (i % 2)) for i, y in enumerate((15.6, 34.6, 54.0, 73.4, 94.0, 113.4))), 128, ((True, 2.4), (False, 2.4))),
         "192_4": partial(surface, "192_4", MARBLE, blur=2.4, form=.1), "192_8": partial(surface, "192_8", OAK, blur=2.5)}


def hall(shell):
    """The temple's hall, its pictures and carved pages standing out from the walls."""
    model, shell = Model(), settled(shell)
    drawn, scenes = np.isin(shell.page, tuple(LAYERS)), np.isin(shell.page, (*SEASONS, *PHASES))
    carve(model, shell.pick(drawn), DRAWING, 9.0, (8, 4, 3, 3))
    for page in (*SEASONS, *PHASES):
        lay_mold(model, shell, page, relief_of(page), 1.5, 4.0, 20.0, .8)
    for skin, rows in piece(shell.pick(~(drawn | scenes)), SKINS, bands=temple.BANDS[:1], deep=0.0, wear=.08).rows.items():
        model.rows.setdefault(skin, []).extend(rows)
    return model


def block(shell):
    """The altar or its lid: polished stone with its edges eased, the bosses carved."""
    model, shell = Model(), settled(shell)
    plain = shell.page != "192_10"
    add_faces(model, shell.pick(plain).split(14).softened(1, .35, 40), 40, .04)
    if (~plain).any():
        carve(model, shell.pick(~plain), DRAWING, 4.0, (3, 2, 1.5, 1.5))
    return model


def furniture(shell):
    """The bench and the candle tier: planks worn round at their edges, their hidden undersides of the same wood."""
    model = Model()
    bare = tuple(page for page in np.unique(shell.page) if page != "192_8")
    add_faces(model, (boxed(settled(shell), bare, "192_8", 128.0) if bare else settled(shell)).split(7).softened(1, .4, 40), 40, .07)
    return model


STONE, WOOD = Look(True, glossiness=16, specular=.25), Look(True, glossiness=26, specular=.4)
LOOKS = {page: STONE for page in SKINS} | {"192_8": WOOD, **dict.fromkeys(("192_4", "192_3", "192_10"), Look(True, glossiness=70, specular=.8)),
                                           **dict.fromkeys((*SEASONS, *PHASES, "192_1", "192_2", "192_9"), Look(True, glossiness=60, specular=.8))}
FAMILY = Family("temple_halls", {"tempint": hall, "altar": block, "altarlid": block, "t_tier": furniture, "t_bench": furniture}, SKINS, LOOKS, reach=90.0, shade=.6)

if __name__ == "__main__":
    run(FAMILY, __doc__)
