"""Build the hermit's shack: weathered lapped boards, a plank floor and ceiling, a broken shingle roof, its awning, and what is left of the glass."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import Courses, Fitting, house
from compose import Piece, Set, composed
from joinery import Joiner, material, shaped
from parts import beam, lay_rail
from refine import crosses, unit
from remodel import Family, Look, run
from scans import Stuff
from setpiece import add_faces, arrises, boxed
from timbers import framed

GRAY = Stuff("Wood062", relief=3.4, contrast=1.7, gloss=.12, hue=.25)
DARK = Stuff("Wood067", relief=2.0, contrast=1.1, gloss=.14, hue=.25)
SOOT = Stuff("Concrete034", relief=1.2, contrast=.8, gloss=.06)
PLANK = {"lift": 9.0, "corner": 2.5, "bevel": 4.0, "ragged": 1.8, "gap": 3.4, "keep": .5, "vary": .2}
#: The boards of the walls, of the floor and ceiling, and the shingles of the roof, in source texels.
CLAPBOARDS = tuple(Piece(-1, top, 257, low) for top, low in ((-50, 28), (28, 70), (70, 115), (115, 152), (152, 206), (206, 284)))
PLANKS = tuple(Piece(left, -1, right, 129) for left, right in ((-9, 19), (19, 44), (44, 69), (69, 93), (93, 119), (119, 147)))
SHINGLES = (*(Piece(left, 2, right, 65) for left, right in ((-47, 30), (30, 81), (81, 158))), *(Piece(left, 65, right, 130) for left, right in ((-15, 51), (51, 113), (113, 179))))
FITTINGS = {"330_0": Fitting(0.0, ((CLAPBOARDS[::2], 3.6), (CLAPBOARDS[1::2], 2.0))), "330_1": Fitting(0.0, ((PLANKS[::2], 1.6), (PLANKS[1::2], 1.1)))}
ROOF = {"330_2": Courses((.01, .515), (.185, .235, .4, .64, .89), 5.0, 0.0, 5.0)}
SKINS = {
    "330_0": partial(composed, "330_0", [Set(CLAPBOARDS, GRAY, **PLANK)], SOOT, fill=(14, 11, 7), blur=5.0),
    "330_1": partial(composed, "330_1", [Set(PLANKS, DARK, **PLANK)], SOOT, fill=(10, 6, 4), blur=5.0),
    "330_2": partial(composed, "330_2", [Set(SHINGLES, DARK, **{**PLANK, "grain": 90.0})], SOOT, fill=(12, 6, 5), blur=5.0),
    "post": partial(material, GRAY, (78, 59, 35), seed=6), "beam": partial(material, DARK, (50, 33, 24), seed=3), "glass": partial(material, Stuff("Metal023", relief=.15, contrast=.4, gloss=.85, hue=.1), (150, 160, 166), seed=4, size=256)}


def shards(model, shell):
    """The jagged glass still standing in each window, as thin panes in place of the source's flat cutouts."""
    for piece in shell.pieces():
        size = np.ptp(piece.points, axis=0)
        thin = int(size.argmin())
        if size[thin] > 1:
            continue
        flat, at = np.delete(piece.points, thin, 1), piece.points[0, thin]
        order = [flat[flat[:, 1].argmin()] * 0 + (flat[:, 0].max(), flat[:, 1].min() - .5), (flat[:, 0].min(), flat[:, 1].min() - .5)]
        crest = flat[flat[:, 1] > flat[:, 1].min() + 1]
        model.lay("glass", shaped, np.vstack([order, crest[crest[:, 0].argsort()]]), at - .5, at + .5, thin, bevel=.12)


def shack(shell):
    """The whole shack, inside and out."""
    model = Joiner(seed=5)
    shards(model, shell.on("330_4"))
    framed(model, "beam", shell.on("330_3"), bevel=1.2, worn=.5)
    upright = [line for line in arrises(shell, ("330_0",)) if np.ptp(line[:, 2]) > 3 * np.ptp(line[:, :2], axis=0).max()]
    lay_rail(model, "post", upright, beam(3.6, 3.6), 24, 40)
    edge = (shell.page == "330_2") & (unit(crosses(shell.points, shell.faces))[:, 2] < .4)
    add_faces(model, boxed(shell.pick(edge), ("330_2",), "beam", 150.0).split(30))
    body = house(shell.pick(~edge & np.isin(shell.page, ("330_0", "330_1", "330_2"))), SKINS, roofs=ROOF, fittings=FITTINGS, deep=0.0, wear=.1)
    for skin, parts in body.rows.items():
        model.rows.setdefault(skin, []).extend(parts)
    return model


FAMILY = Family("hermit_shack", {"shack01": shack}, SKINS,
                {**{page: Look(True, glossiness=10, specular=.15) for page in SKINS}, "glass": Look(True, glossiness=70, specular=1.2)}, reach=40.0, shade=.8)

if __name__ == "__main__":
    run(FAMILY, __doc__)
