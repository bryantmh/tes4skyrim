"""Build the palace seen from outside: the great hall and its glass, the kitchen, armory, stables, domes and the mosaic tower."""
from dataclasses import replace
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import house, offsets, one_door, settled, shallower, sloped
import pages
from refine import Shell, crosses, unit
from palace_halls import portal
from relief import emboss
from remodel import Family, Look, Model, run
from setpiece import add_faces, boxed, plain

#: The palace is drawn at two units a texel, so what stands off its walls does so twice as far as in the town.
SCALE = 1.8
LAYERS = {page: tuple(replace(layer, height=layer.height * SCALE) for layer in layers) for page, layers in (pages.LAYERS | portal.LAYERS).items()}
SKINS = pages.SKINS | portal.SKINS | {"clay": partial(plain, (92, 40, 28))}
FITTINGS = shallower(pages.FITTINGS, SCALE)
#: The stone walls seen from behind as well, through the gaps between the hall's piers.
BACKED = ("111_0", "111_4", "111_7", "127_0")
PLAIN = partial(house, skins=SKINS, roofs=pages.ROOFS, fittings=FITTINGS, crease=36, deep=0.0, wear=.3)


def hall(shell):
    """A palace building: friezes and mosaics cut into its walls, its roofs laid, its windows and doors set in."""
    shell = squared(one_door(settled(boxed(shell, ("5d7df2",), "131_0"))))
    friezes = np.isin(shell.page, list(LAYERS))
    rest = shell.pick(~friezes)
    model = PLAIN(rest) if len(rest.faces) else Model()
    walls = rest.pick(np.isin(rest.page, BACKED))
    if len(walls.faces):
        back = Shell(walls.points - 2.0 * offsets(walls, 1.0), walls.faces[:, ::-1], walls.uv[:, ::-1], walls.page)
        add_faces(model, back.split(200), 30, 0)
    for page in np.unique(shell.page[friezes]):
        emboss(model, shell, page, LAYERS[page], 20.0, limit=(8.0, 5.0, 4.0, 4.0))
    return model


def squared(shell, most=.12):
    """`shell` with the faces of one wall and page drawn by one map, its largest face's, where theirs is less than `most` of a page off."""
    uv, cross = shell.uv.copy(), crosses(shell.points, shell.faces)
    area, looks, spots = np.linalg.norm(cross, axis=1), unit(cross), shell.points[shell.faces]
    left = np.ones(len(uv), bool)
    for first in np.argsort(-area):
        if not left[first] or area[first] < 1:
            continue
        edges = np.linalg.pinv(np.array([spots[first, 1] - spots[first, 0], spots[first, 2] - spots[first, 0]]))
        drawn = uv[first, 0] + (spots - spots[first, 0]) @ edges @ (uv[first, 1:] - uv[first, 0])
        flat = (looks @ looks[first] > .999) & (np.abs((spots - spots[first, 0]) @ looks[first]).max(1) < 2) & (shell.page == shell.page[first])
        off = drawn - shell.uv
        turns = np.round(off.mean(1))[:, None]
        near = left & flat & (np.abs(off - turns).max((1, 2)) < most)
        uv[near] = (drawn - turns)[near]
        left[near] = False
    return replace(shell, uv=uv)


def tiled(shell):
    """The armory: each slope of its roofs tiled as one, their edges in plain clay."""
    return hall(sloped(shell, "133_1", "clay"))


def slabs(shell):
    """A balcony: thin walls of whole slabs, without the joints of the piers."""
    shell = settled(shell)
    return house(replace(shell, page=np.full(len(shell.page), "slab")), skins=SKINS, crease=36, deep=0.0, wear=.3)


def domed(shell):
    """A tower or a dome, the facets of its cap turned into curves."""
    return hall(settled(shell).rounded(50, .9, 70, .2))


NAMES = ("pefrltbs", "pefrrtbs", "pearmytw", "peballr0", "peballrm", "pekitchn", "pemnbslt", "pemnbsrt", "pemndmlt", "pemndmrt", "pemntwt1", "pemntwtp", "pestable")
#: The walls round the palace, their buttresses and back stairs; and what has a curved cap or dome.
WALLS = ("pekingbt", "pelwbkbt", "pelwftbt", "peshbaly", "peupbkbt", "peupftbt", "pebkbrbs", "pebkwal0", "pebkwall", "peinwall", "penhwall", "pertwall", "pebgtowr")
DOMES = ("pebktowr", "pecrnrtw", "pesmdome", "pefrcrbs", "pesmtowr")
GLASS = Look(True, glossiness=60, specular=.8)
LOOKS = {page: Look(True, glossiness=12, specular=.2) for page in SKINS} | dict.fromkeys(("111_2", "111_3", "111_5", "111_8"), GLASS) | {"110_13": Look(True, glossiness=35, specular=.45)}
FAMILY = Family("palace_halls", dict.fromkeys((*NAMES, *WALLS), hall) | dict.fromkeys(DOMES, domed) | dict.fromkeys(("pearmbal", "pebalcny"), slabs) | {"pearmory": tiled}, SKINS, LOOKS, reach=120.0, shade=.6)

if __name__ == "__main__":
    run(FAMILY, __doc__)
