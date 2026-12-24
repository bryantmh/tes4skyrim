"""Build the altars of the necromancers' isle: the gray one with its scroll band, the green one, its carved lid, and the mossy blocks."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import settled
from remodel import Family, Look, Model, run
from scans import Stuff, carving, surface
from setpiece import add_faces, pushed

GREEN = Stuff("Granite001A", relief=1.2, contrast=.9, gloss=.35, hue=.25)
GRAY = Stuff("Granite001A", relief=1.0, contrast=.5, gloss=.25, hue=.2)
MOSSY = Stuff("Rock061", relief=5.0, contrast=1.1, gloss=.12, hue=.3)
#: Units each page's carving or roughness stands from its lowest to its highest.
DEEP = {"270_0": 4.6, "270_2": 5.0, "273_6": 3.4, "261_7": 11.0}
#: The longest edge a page's faces are split to.
FINE = {"270_0": 8.0, "270_2": 7.0, "273_6": 9.0, "261_7": 13.0}


def slab(shell):
    """A cut slab: its flat faces with worn edges, its carved pages pressed out to their own depth."""
    model, shell = Model(), settled(shell)
    for page in np.unique(shell.page):
        part, name = shell.on(page), str(page)
        fine = part.split(FINE.get(name, 28.0)).softened(2, .3, 30)
        add_faces(model, pushed(fine, part, SKINS, {name: DEEP[name]}) if name in DEEP else fine, 38, .04)
    return model


def block(shell):
    """A rough block: its corners broken round, its faces heaved, thick with moss."""
    model, shell = Model(), settled(shell)
    fine = shell.split(FINE["261_7"]).softened(4, .5, 40)
    add_faces(model, pushed(fine, shell, SKINS, {"261_7": DEEP["261_7"]}), 60, .08)
    return model


SKINS = {"270_0": partial(carving, "270_0", GREEN, 34.0), "270_1": partial(surface, "270_1", GREEN, blur=1.4), "270_2": partial(carving, "270_2", GREEN, 34.0),
         "273_5": partial(surface, "273_5", GRAY, blur=.7), "273_6": partial(carving, "273_6", GRAY, 26.0, sharp=.35), "261_7": partial(surface, "261_7", MOSSY, blur=2.4, form=1.2)}
LOOKS = dict.fromkeys(SKINS, Look(glossiness=35, specular=.5)) | {"261_7": Look(glossiness=12, specular=.12)}
FAMILY = Family("altars", {"ncaltar": slab, "ncaltar2": slab, "ncaltlid": slab, "ncblock2": block, "ncblock3": block}, SKINS, LOOKS, reach=20.0, shade=.6, thin=(1.6, 2.4, 2.0, 3.0))

if __name__ == "__main__":
    run(FAMILY, __doc__)
