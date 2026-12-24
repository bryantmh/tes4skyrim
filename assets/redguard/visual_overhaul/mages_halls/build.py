"""Build the Mages Guild's halls, their gallery rails and doors, and the splinters the forced door loses."""
from dataclasses import replace
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE.parent / "town")]

from building import fit, house, settled
from mages_halls import pages
from mold import lay_mold
from parts import sheet
from refine import crosses
from remodel import Family, Look, Model, run
from setpiece import add_faces, boxed

#: The carved panels: each page's mold and how far a source pixel of it stands out.
CARVED = {"182_0": (pages.ROSETTE, .9), "182_7": (pages.BRIARS, .6), "51_4": (pages.GARLAND, .7)}
RUGS = ("51_5", "51_6")


def placed(shell, page):
    """What turns the page's own places (0..1 across and down) into world ones, from the faces that show it."""
    part = shell.on(page)
    spots = part.uv.reshape(-1, 2)
    return np.linalg.lstsq(np.column_stack([spots, np.ones(len(spots))]), part.points[part.faces].reshape(-1, 3), rcond=None)[0]


def rug(model, shell, page):
    """A rug lying on the floor, thick, a little rucked, its edge down on the tiles."""
    if page == "51_5":
        turn, away = np.linspace(0, 2 * np.pi, 73), np.array((.01, .1, .2, .3, .4, .432, .445))
        spots = .5 + np.dstack([np.outer(away, np.cos(turn)), np.outer(away, np.sin(turn))])
        high = np.array((1.7, 1.7, 1.7, 1.7, 1.7, 1.3, .1))[:, None] * np.ones(73)
    else:
        down, across = np.meshgrid((.035, .045, *np.linspace(.08, .92, 13), .955, .965), (.018, .035, *np.linspace(.08, .92, 17), .955, .972), indexing="ij")
        spots, high = np.dstack([across, down]), np.full(down.shape, 1.7)
        high[2:-2, 2:-2] += .5 * np.sin(9 * across + 3 * down)[2:-2, 2:-2]
        high[[0, -1]], high[:, [0, -1]] = .1, .1
    points = np.dstack([spots, np.ones(high.shape)]) @ placed(shell, page)
    points[..., 2] += high
    middle = points[2, 2:5], points[3, 2]
    model.add(page, sheet(points, spots, flip=np.cross(middle[0][1] - middle[0][0], middle[1] - middle[0][0])[2] > 0))


def halls(shell):
    """The guild's halls: walls block by block, friezes and roundel standing out, windows and door set in, rugs laid."""
    model, carved = Model(), np.isin(shell.page, tuple(CARVED))
    for page in RUGS:
        rug(model, shell, page)
    walls = boxed(boxed(shell.pick(~carved), RUGS, "182_4", 128.0), ("de3a37",), "180_4", 128.0)
    frames = [("182_6", ("133_0", "180_3"), None, (4, 4)), ("182_6", ("133_6", "16_7"), None, (5, 5))]
    for skin, rows in house(walls, pages.SKINS, fittings=pages.FITTINGS, frames=frames, crease=14, deep=0.0, wear=.12).rows.items():
        model.rows.setdefault(skin, []).extend(rows)
    for page, (mold, share) in CARVED.items():
        lay_mold(model, settled(shell), page, mold, share, 3.0, 14.0, .5)
    return model


def door(shell):
    """A door leaf: planks, battens, straps and bolt on both faces, plain edges, raw wood where it was broken open."""
    model, shell = Model(), settled(boxed(shell, ("53_6",), "torn", 40.0) if "53_6" in shell.page else shell)
    thin = np.ptp(shell.points, axis=0).argmin()
    wide = (np.abs(crosses(shell.points, shell.faces)).argmax(1) == thin) & (shell.page == "16_7")
    fit(model, shell.pick(wide), "16_7", replace(pages.FITTINGS["16_7"], depth=0.0))
    add_faces(model, shell.split(30), 30, .05)
    return model


def splinter(shell):
    """A piece of the broken door: split along its grain, every edge torn."""
    model = Model()
    add_faces(model, boxed(settled(shell), tuple(np.unique(shell.page)), "torn", 40.0).split(3).softened(1, .5, 40), 25, .12)
    return model


STONE, WOOD = Look(True, glossiness=18, specular=.3), Look(True, glossiness=28, specular=.45)
LOOKS = {page: STONE for page in pages.SKINS} | dict.fromkeys(("50_0", "182_5", "182_6", "16_7", "133_6", "torn"), WOOD) | {
    "182_4": Look(True, glossiness=70, specular=.8), "180_3": Look(True, glossiness=60, specular=.8, glow=.5), "133_0": Look(True, glossiness=50, specular=.7),
    **dict.fromkeys(("181_0", "182_2"), Look(True, glossiness=40, specular=.8))}
RAIL = partial(house, skins=pages.SKINS, crease=80, deep=0.0, wear=.1)
MODELS = {"mg_int00": halls, **dict.fromkeys(("mg_rail1", "mg_rail2"), RAIL), **dict.fromkeys(("mg_dor1", "mg_dor2"), door), **dict.fromkeys(("mg_dor1a", "mg_dor1b", "mg_dor1c"), splinter)}
FAMILY = Family("mages_halls", MODELS, pages.SKINS, LOOKS, reach=90.0, shade=.6)

if __name__ == "__main__":
    run(FAMILY, __doc__)
