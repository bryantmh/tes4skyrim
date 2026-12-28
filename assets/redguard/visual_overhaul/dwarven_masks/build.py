"""Build the fallen dwarven faces: the great golden mask, and the half of another lying broken on its side."""
from functools import partial
from pathlib import Path
import sys

import numpy as np
from scipy.ndimage import gaussian_filter, median_filter

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import settled
from overhaul_build import source_image
from remodel import Family, Look, Model, run
from scans import Stuff, aged, cut, leveled, surface
from setpiece import add_faces, plain, pushed
from skins import Skin, enlarge, noise, source_pixels

GOLD = Stuff("Metal017", .8, relief=1.4, contrast=1.1, gloss=.6, hue=.3)
RUBBLE = Stuff("Rock030", relief=2.4, contrast=1.1, gloss=.12, hue=.2)
#: Units each page of a face stands from its deepest hollow to its brow.
DEEP = {"235_5": 13.0, "235_0": 13.0, "235_1": 8.0, "235_3": 5.0, "220_1": 6.0, "20_1": 2.5, "244_0": 2.5}
FACES = ("235_0", "235_1", "235_2", "235_3", "235_5")


def forged(stem, scale=8, even=False):
    """A page of a beaten gold face: what the source paints dark lies deep, what it paints bright stands out and is worn.

    `even` is for a whole face seen from the front, whose two sides are evened out.
    """
    pixels = source_pixels(source_image(stem, "observat"))
    pixels = (pixels + pixels[:, ::-1]) / 2 if even else pixels
    shape = tuple(n * scale for n in pixels.shape[:2])
    light = median_filter(pixels.mean(-1), 5, mode="nearest")
    form = gaussian_filter(light, 3.2, mode="nearest") ** .55 + .45 * (gaussian_filter(light, 1.1, mode="nearest") - gaussian_filter(light, 4.0, mode="nearest"))
    form = enlarge((form - form.min()) / np.ptp(form), shape, .8)
    tone, relief = cut(GOLD, shape, 5)
    dents = noise(shape, (16, 16), 3, 11)
    height = 70 * form + relief + 1.6 * dents
    paint = np.array((.13, .062, .014)) * (1 - form)[..., None] + np.array((.66, .43, .13)) * form[..., None]
    paint = paint * (.62 + .55 * np.clip(form, 0, 1))[..., None] * (1 + .07 * dents)[..., None]
    skin = Skin(aged(paint * tone, relief + 1.6 * dents, 3), height, np.clip(.42 + .3 * form, 0, 1).astype(np.float32))
    return leveled(skin, pixels, 1.1)


def face(shell, longest=6.5):
    """A mask on the source's own planes, rounded, its features pressed out of the metal; all pages at once, so none parts."""
    model, shell = Model(), settled(shell)
    fine = shell.rounded(48, .7, longest, .12, tuple(np.setdiff1d(shell.page, FACES))).softened(2, .3, 40)
    add_faces(model, pushed(fine, shell, SKINS, {page: deep for page, deep in DEEP.items() if page in shell.page}), 48, .05)
    return model


SKINS = {**{stem: partial(forged, stem) for stem in FACES}, "235_5": partial(forged, "235_5", even=True),
         "234_2": partial(surface, "234_2", GOLD, blur=2.0), "20_1": partial(surface, "20_1", GOLD, blur=2.0, form=.8), "244_0": partial(surface, "244_0", GOLD, blur=2.0, form=.8),
         "220_1": partial(surface, "220_1", RUBBLE, blur=2.0, form=1.0), "080808": partial(plain, (8, 8, 8), "smooth", .1)}
METAL = Look(True, glossiness=60, specular=1.1, mirror=.6)
LOOKS = {**dict.fromkeys(SKINS, METAL), "220_1": Look(glossiness=12, specular=.15), "080808": Look()}
FAMILY = Family("dwarven_masks", {"dr_mask0": face, "dr_mask1": face}, SKINS, LOOKS, reach=30.0, shade=.6, thin=(.5, 1.2, 3.0, 2.5))

if __name__ == "__main__":
    run(FAMILY, __doc__)
