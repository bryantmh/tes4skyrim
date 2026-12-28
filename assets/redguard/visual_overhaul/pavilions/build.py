"""Build the town's two pavilions: the covered well on its steps and the golden-roofed shelter with its tiled arches."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE.parent / "town")]

from building import house, settled, shallower
import pages
from relief import Layer, box, carved, emboss, every, oval, polygon, rim, star, stroke
from remodel import Family, Look, Model, run
from scans import Stuff
from setpiece import add_faces, boxed

STONE, SLAB = Stuff("Rock051", relief=1.4, contrast=.7, hue=.2), Stuff("Granite001A", relief=1.8, contrast=1.0, hue=.25)
GOLD, TILE = Stuff("Metal007", .6, relief=2.6, contrast=1.2, gloss=.6), Stuff("Concrete034", .6, relief=.7, contrast=.7, gloss=.5, hue=.2)
BLUE, PALE, BROWN, OCHER = (100, 109, 126), (166, 136, 106), (104, 74, 48), (160, 108, 62)
WELL = ("97_0", "97_2", "97_3", "97_4", "97_5", "132_2")


def tiled(shape, high, color, **how):
    """A layer of glazed tile."""
    return Layer(shape, high, TILE, color, **{"lift": 7.0, "wear": .35, "fade": .15, **how})


def arch_page():
    """The arches' face: a dotted band and molding, three star medallions, and an ornamented band on each side of the opening."""
    stars, inner, hearts, sides, bands, knots = [], [], [], [], [], []
    for x in (49, 127, 202):
        stars.append(rim(star(x, 51, 25), 3.4))
        inner.append(every(*(oval(x + 12.5 * np.cos(a), 51 + 12.5 * np.sin(a), 4.2) for a in np.arange(8) * np.pi / 4), rim(star(x, 51, 9.5), 2)))
        hearts.append(oval(x, 51, 4))
    for shape in (((10, 78), (85, 78), (42, 184), (0, 184)), ((170, 78), (244, 78), (257, 184), (212, 184))):
        whole = polygon(*shape)
        sides.append(whole)
        bands += [partial(within, whole, box(-5, low, 262, high)) for low, high in ((78, 87), (175, 185))]
        middle = 40 if shape[0][0] < 100 else 217
        knots += [partial(within, whole, one) for one in (rim(star(middle, 130, 24), 3), rim(oval(middle, 130, 9), 3), stroke(2.6, (-5, 103), (262, 103)), stroke(2.6, (-5, 158), (262, 158)),
                                                         *(polygon((x, 106), (x + 6, 111), (x, 116), (x - 6, 111)) for x in range(6, 262, 14)), *(polygon((x, 146), (x + 6, 151), (x, 156), (x - 6, 151)) for x in range(6, 262, 14)))]
    return (tiled(every(*hearts), 4.5, BLUE, dome=6.0), tiled(every(*inner), 3.6, PALE, dome=4.0), tiled(every(*stars), 4.0, BLUE),
            Layer(every(box(18, 16, 238, 24.5), *bands), 4.0, STONE, BROWN, 10.0, 6.0), tiled(every(*knots), 3.0, PALE, flat=True), tiled(every(box(18, -2, 238, 15)), 2.0, BLUE),
            tiled(every(*sides), 1.6, OCHER))


def within(first, second, x, y):
    """What two shapes share."""
    return np.minimum(first(x, y), second(x, y))


def pier_page():
    """The piers' face: a band and molding on top, a border narrowing down both sides, and a column of eight blue stars."""
    edge = every(stroke(5.4, (5.5, 24), (12.5, 128), (14.5, 250)), stroke(5.4, (58.5, 24), (52, 128), (49, 250)), stroke(5.4, (14, 250), (50, 250)))
    spots = [(32, 45 + 26 * i) for i in range(8)]
    return (tiled(every(*(oval(x, y, 3.2) for x, y in spots)), 3.6, PALE, dome=5.0), tiled(every(*(star(x, y, 11.5) for x, y in spots)), 2.6, BLUE),
            Layer(every(edge, box(-2, 16, 66, 24)), 3.6, STONE, BROWN, 10.0, 6.0), tiled(box(-2, -2, 66, 15), 2.0, BLUE))


def roof_page():
    """The roof's beaten gold: broad plates lapped at two seams."""
    return (Layer(every(stroke(3.4, (-9, 87), (40, 84), (90, 82), (137, 87)), stroke(3.0, (-9, 106), (60, 107), (137, 106))), 2.0, GOLD, None, 9.0, 5.0),)


LAYERS = {"66_0": arch_page(), "66_1": pier_page(), "66_2": roof_page(), "66_3": (Layer(box(8, 8, 120, 120, 5), 3.0, SLAB, None, 10.0, 5.0),),
          "65_5": (Layer(box(4, 3, 124, 61, 3), 3.0, SLAB, None, 10.0, 5.0),)}
GROUND = {"66_2": GOLD, "66_3": SLAB, "65_5": SLAB}


def drawn(stem):
    """A page of the shelter, looked up here so a worker can paint it."""
    return carved(stem, GROUND.get(stem, STONE), LAYERS[stem], blur=2.4 if stem == "66_2" else 4.0, form=.9, bright=1.5 if stem in ("66_0", "66_1") else 1.0)


def shelter(shell):
    """The shelter: carved arches and piers on a slab floor, and a round golden dome running up to its spire."""
    model, shell = Model(), settled(shell)
    for page in np.unique(shell.page):
        if page == "66_2":
            add_faces(model, shell.on(page).rounded(58, .95, 40, .3), 58, .03)
        else:
            emboss(model, shell, page, LAYERS[page], 9.0, limit=(14, 6, 3, 3))
    return model


def well(shell):
    """The covered well: painted panels raised on its dome, posts and steps, and a plank frame over the shaft."""
    return house(boxed(shell, ("2f0807", "4a1a03"), "97_5"), pages.SKINS, fittings=shallower({page: pages.FITTINGS[page] for page in WELL if page in pages.FITTINGS}, .8), crease=30, deep=2.5, wear=.3)


SKINS = {page: pages.SKINS[page] for page in WELL} | {page: partial(drawn, page) for page in LAYERS}
FAMILY = Family("pavilions", {"plcenter": shelter, "well01": well}, SKINS,
                {**{page: Look(True, glossiness=16, specular=.3) for page in SKINS}, "66_2": Look(True, glossiness=60, specular=1.1, mirror=.45)}, reach=80.0, shade=.6)

if __name__ == "__main__":
    run(FAMILY, __doc__)
