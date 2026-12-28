"""Build the giant dwarven crossbow, the parts of it lying at the camps, its bolts, and the broken pillar stones beside them."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import fit, settled
from compose import Cut, Piece, Set, composed
from joinery import Joiner, loft, material
from overhaul_build import source_image
from pages import BRONZE, DARK, DRAWN, frame
from parts import lathe
from remodel import Family, Look, Model, run
from scans import Stuff, surface
from setpiece import add_faces, deepened, pushed
from thin import thinned

#: The bosses to turn: page to (middle on the page in texels, outline as (height, radius) in texels).
DOMES = {"228_7": ((31.5, 30), ((-1, 23), (1.6, 22.6), (2.8, 20.6), (2.8, 16.4), (1.4, 14.8), (2.0, 13.6), (6.2, 12), (9.6, 9), (11.8, 5), (12.6, .01))),
         "228_3": ((82, 173), ((-3.2, 17.4), (.6, 17), (4.6, 15), (8, 11.4), (10.2, 6.4), (11, .01)))}


def plates(*pieces, lift=11.0, paint=None):
    """Cast plates and rims, their edges worn bright."""
    return Set(pieces, BRONZE, lift=lift, corner=2.0, bevel=6.0, ragged=1.2, gap=2.0, vary=.05, keep=.6, paint=paint, forged=.4)


def sunk(*pieces, paint=(48, 31, 16)):
    """Dark panels set back in a frame."""
    return Set(pieces, DARK, lift=-10.0, corner=2.0, bevel=4.0, ragged=1.0, gap=0.0, vary=.05, paint=paint)


def engraved(*boxes):
    """The outlines of rectangles cut into a plate."""
    lines = tuple(bar for box in boxes for bar in frame(*box, 1.0))
    return Set(lines, DARK, lift=-7.0, corner=1.0, bevel=2.5, ragged=.8, gap=0.0, vary=0.0, paint=(44, 26, 12))


def bronze_page(stem, *sets, seed=0):
    """A page of plates over cast bronze, held at its edges."""
    return composed(stem, sets, BRONZE, scale=10, blur=6.0, inset=2.0, shadow=.5, seed=seed, wraps=False)


RIM = frame(0, 0, 64, 64, 3)
SKINS = {page: partial(drawn.page, page, 31 * seed) for seed, (page, drawn) in enumerate(DRAWN.items())}
SKINS |= {
    "228_5": partial(bronze_page, "228_5", plates(*RIM), plates(*frame(4, 4, 60, 60, 4.6), lift=7), sunk(Piece(9, 9, 55, 55)),
                     engraved((13, 13, 51, 51), (24, 24, 40, 40)), seed=21),
    "228_7": partial(bronze_page, "228_7", plates(*RIM), plates(*frame(4, 4, 60, 60, 3.4), lift=7),
                     sunk(Cut(tuple((31.5 + 24 * np.cos(a), 30 + 24 * np.sin(a)) for a in np.linspace(0, 2 * np.pi, 16, endpoint=False)))), seed=22),
    "228_9": partial(bronze_page, "228_9", plates(*RIM), engraved((6, 8, 50, 50), (12, 10, 24, 22), (10, 32, 26, 46), (4, 52, 60, 61), (14, 55, 52, 59)),
                     sunk(Piece(32, 18, 47, 33), Piece(54, 4, 60, 32)), plates(Piece(30, 36, 48, 47), lift=6), seed=23),
    "228_10": partial(bronze_page, "228_10", plates(*frame(0, 0, 128, 32, 2.6)), engraved((8, 6, 120, 26), (12, 9, 22, 23), (26, 9, 66, 23), (32, 12, 60, 20)),
                      plates(Piece(84, 7, 92, 14), Piece(84, 18, 92, 25), Piece(38, 14, 54, 18), lift=7),
                      sunk(Piece(73, 7, 81, 14), Piece(73, 18, 81, 25), Piece(111, 12, 118, 20)), seed=24),
    "234_0": partial(bronze_page, "234_0", plates(*frame(0, 0, 64, 64, 11)), sunk(*frame(12, 12, 52, 54, 5)), plates(Piece(18, 18, 46, 48), lift=8), seed=25),
    "234_4": partial(bronze_page, "234_4", plates(*frame(0, 0, 64, 64, 11)), sunk(*frame(12, 12, 52, 54, 3)), plates(*frame(16, 16, 48, 50, 3), lift=6),
                     sunk(Piece(21, 22, 25, 45), Piece(28, 22, 32, 45), Piece(36, 20, 44, 45)), seed=26),
    "234_1": partial(material, BRONZE, (112, 72, 22), 27, 512), "bronze": partial(material, BRONZE, (120, 80, 30), 28, 512),
    "dark": partial(material, DARK, (70, 46, 22), 29, 512),
    "237_0": partial(surface, "237_0", Stuff("Granite001A", 1.0, relief=1.4, contrast=1.2, gloss=.3, hue=.5), blur=4.0),
    "238_0": partial(deepened, "238_0", "stone", 22.0, .15, 3, 6),
    "22_0": partial(surface, "22_0", Stuff("Rock030", relief=2.4, contrast=1.0, gloss=.15), scale=4, blur=1.0, joints=9.0, form=.5)}


def texel(part, page):
    """How many world units one source texel of `page` covers on `part`."""
    sides = [(values - np.roll(values, 1, 1)).reshape(-1, values.shape[2]) for values in (part.points[part.faces], part.uv)]
    return np.median(np.linalg.norm(sides[0], axis=1) / np.maximum(np.linalg.norm(sides[1] * source_image(page).size, axis=1), 1e-6))


def machine(shell, whole=True):
    """The crossbow or a part of it: its drawn plates solid, the framed pages pressed out of the metal, its round bosses turned."""
    model, shell = Model(), settled(shell)
    for page, drawn in DRAWN.items():
        if page in shell.page:
            fit(model, shell, page, drawn.fitting(3 * texel(shell.on(page), page), whole))
    rest = shell.pick(~np.isin(shell.page, list(DRAWN)))
    form = rest.rounded(48, .8, 9.0, .13)
    add_faces(model, pushed(form, rest, SKINS, dict.fromkeys(np.unique(rest.page), 1.8)), 40, .05)
    lay_domes(model, shell)
    model.rows = {skin: [rows] for skin, rows in thinned(model.joined(), (2.0, 1.8, 2.0, 2.4)).items()}
    return model


def lay_domes(model, shell):
    """A turned boss standing on every face of the pages in DOMES, as large as the page draws it there."""
    for page, (middle, outline) in DOMES.items():
        wide, size = np.array((8.0, 0)), np.array(source_image(page).size)
        for face in shell.on(page).pieces() if page in shell.page else ():
            spots = [np.tile((np.array(middle) + step) / size, (2, 1)) for step in (0, wide)]
            for start, near, end in zip(*(face.locate(page, spot) for spot in spots), face.locate(page, spots[0], 1.0)):
                scale = np.linalg.norm(near[0] - start[0]) / 8
                model.add("bronze", lathe(start[0], end[0] - start[0], np.array(outline) * scale, 20, (1.0, 40.0)))


def bolt(shell):
    """A bolt: a fluted bronze shaft between collars, a barbed four-sided head and a notched butt."""
    model = Joiner(seed=3, vary=.03)
    model.box("bronze", (-7.4, -7.4, -140), (7.4, 7.4, 108), 2, bevel=1.6, stations=3)
    for side in (-1, 1):
        for axis in (0, 1):
            low, high = np.array((-2.4, -2.4, -128.0)), np.array((2.4, 2.4, 100.0))
            low[axis], high[axis] = sorted((side * 7.0, side * 8.1))
            model.box("dark", low, high, 2, bevel=.4, stations=1)
    for z, wide, tall in ((-143.5, 8.4, 4.5), (-131, 8.8, 3), (-60, 8.8, 3), (20, 8.8, 3), (102, 9.2, 5)):
        model.box("bronze", (-wide, -wide, z - tall), (wide, wide, z + tall), 0, bevel=1.0)
    corners = np.array(((-1, -1), (1, -1), (1, 1), (-1, 1)))
    head = [np.column_stack([corners * wide, np.full(4, z)]) for z, wide in ((108, 8), (114.5, 14.6), (117, 14.8), (128, 10), (148, .4))]
    model.lay("bronze", lambda seed: loft(np.array(head) * (1, .8, 1), seed, crease=30))
    return model


def stone(shell):
    """A piece of a broken pillar: granite with its carved red band, its edges chipped, as finely cut as it is small."""
    model, size = Model(), np.linalg.norm(np.ptp(shell.points, axis=0))
    fine = shell.split(size / 9).softened(2, .22, 40)
    add_faces(model, pushed(fine, shell, SKINS, dict.fromkeys(np.unique(shell.page), .035 * size)), 40)
    return model


METAL = Look(glossiness=55, specular=.9, mirror=.5)
LOOKS = dict.fromkeys([page for page in SKINS if page.startswith(("228", "234")) or page in ("bronze", "dark")], METAL)
LOOKS |= dict.fromkeys(("237_0", "238_0", "22_0"), Look(glossiness=25, specular=.4))
MODELS = {"dr_xbow": partial(machine, whole=False), "campw1": machine, "campw2": machine, "campw6": machine, "dr_arrow": bolt}
MODELS |= dict.fromkeys(("campw3", "campw4", "campw5"), stone)
FAMILY = Family("crossbow", MODELS, SKINS, LOOKS, reach=30.0, shade=.7, thin=(1.6, 1.8, 2.0, 3.0))

if __name__ == "__main__":
    run(FAMILY, __doc__)
