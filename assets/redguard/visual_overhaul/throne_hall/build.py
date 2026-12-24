"""Build the palace's throne hall: its mosaics, marble and lion friezes, the gilded dais, the gallery's rails, the
hoist's post, the rough pit under the floor, the mosaic passages that lead in, and the
rough cellar passages below."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE.parent / "town"), str(SOURCE)]

from building import house, settled
from throne_hall import gilt
from throne_hall.lion import beast
from mold import lay_mold
import palace.build as palace
from palace_halls.pages import from_doors
import palace_stairs.build as stairs
from plated import Drawing, carve
from relief import Layer, box, carved, every, oval, stroke
from remodel import Family, Look, Model, run
from scans import Stuff
from setpiece import plain
from throne_hall import walls

MAHOGANY, IRON = Stuff("Wood067", .8, relief=2.6, contrast=1.1, gloss=.25, hue=.2, turn=90.0), Stuff("Metal023", .6, relief=1.6, contrast=.7, gloss=.45, hue=.1)
BANDS = every(*(box(-9, y - 2.3, 73, y + 2.3) for y in (11, 25, 230, 244)))
POST = (Layer(every(*(oval(x, y, 1.2) for y in (11, 25, 230, 244) for x in (8, 24, 40, 56))), 1.4, IRON, (92, 92, 94), lift=4.0, dome=5.0, wear=0), Layer(BANDS, 1.2, IRON, (72, 73, 76), lift=6.0, dome=2.0, wear=.2),
        Layer(every(*(stroke(1.2, (x, -9), (x, 265)) for x in (0, 13, 30, 47, 64))), -1.0, MAHOGANY, (16, 7, 5), lift=6.0, wear=0))


def post():
    """The hoist's boarded post under its iron bands."""
    return carved("117_6", MAHOGANY, POST, None, 8, 5.0)


LAYERS = {**walls.LAYERS, "117_6": POST}
SKINS = {**walls.SKINS, **gilt.SKINS, **{page: palace.SKINS[page] for page in ("16_9", "117_8")}, "113_6": stairs.SKINS["113_6"], "117_6": post, "110_9": partial(from_doors, "110_9"), "8dabb7": partial(plain, (141, 171, 183), "smooth", .3)}


def hall(shell, **how):
    """The hall, its marble friezes proud of the wall, the lion's body and the dome's plaster worked in the model."""
    model, shell = Model(), settled(shell)
    drawn, lions = np.isin(shell.page, tuple(LAYERS)), shell.page == "129_1"
    if drawn.any():
        carve(model, shell.pick(drawn), Drawing(LAYERS), 9.0, (6, 4, 3, 3))
    if lions.any():
        lay_mold(model, shell, "129_1", beast(), 1.5, 4.0, 24.0, .8)
    for skin, rows in house(shell.pick(~(drawn | lions)), skins=SKINS, fittings=walls.FITTINGS, deep=0.0, wear=.05, **how).rows.items():
        model.rows.setdefault(skin, []).extend(rows)
    return model


STONE, GILT = Look(True, glossiness=16, specular=.25), Look(True, glossiness=55, specular=.65)
LOOKS = {page: STONE for page in SKINS} | dict.fromkeys(gilt.SKINS, GILT) | dict.fromkeys(("129_1", *walls.FINE_TILES, "113_6", "16_9", "129_2", "129_4", *walls.FIELDS), Look(True, glossiness=60, specular=.6))
FAMILY = Family("throne_hall", {"pithroom": partial(hall, crease=14), "pithrtop": partial(hall, crease=14), "pithrpit": partial(hall, crease=30), "pithplt0": partial(hall, crease=20), "pithcol0": partial(hall, crease=50), **dict.fromkeys(("pibrthrn", "piktthrn", "pienthrn"), partial(hall, crease=14)),
                                **dict.fromkeys((*(f"picata0{number}" for number in range(7)), "picatarm"), partial(hall, crease=30))}, SKINS, LOOKS, reach=90.0, shade=.6)

if __name__ == "__main__":
    run(FAMILY, __doc__)
