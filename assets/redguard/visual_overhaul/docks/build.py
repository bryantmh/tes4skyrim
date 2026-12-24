"""Build the ship's gangway, the palace footbridge on its stone beams and the necromancers' stepped stone landing."""
from functools import partial
from pathlib import Path
import runpy
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import settled
from joinery import Joiner, material, shaped
from remodel import Family, Look, run
from scans import Stuff, surface
from setpiece import boxed, piece

TOWN = runpy.run_path(str(SOURCE.parent / "town/pages.py"))
RED = Stuff("Wood067", relief=1.8, contrast=1.1, gloss=.26, hue=.2)
GRAY = Stuff("Wood062", relief=2.4, contrast=1.5, gloss=.14, hue=.15)
CRACKED = Stuff("Concrete034", relief=1.4, contrast=.5, gloss=.2, hue=.15)
IRON = Stuff("Metal023", .6, relief=1.4, contrast=.9, gloss=.45, hue=.3)
#: The footbridge's side beams, as (y, z) places: they run out where the deck slopes to the ground.
GIRDER = ((-878, -1), (-752, 24), (-1, 24), (-1, 0), (-752, 0))


def gangway(shell):
    """Five worn boards side by side on four battens, nailed through."""
    model, edges = Joiner(seed=2, vary=.12), np.linspace(-59.3, 59.3, 6)
    for number, (low, high) in enumerate(zip(edges, edges[1:])):
        short = (0, 1.4, .5, 1.8, .3)[number]
        model.box("red", (-128 + short, low + .3, -1.0), (128 - .7 * short, high - .3, 2.9), 0, bevel=.7, stations=7, tile=150.0)
    for x in (-112, -38, 38, 112):
        model.box("red", (x - 5, -57, -2.9), (x + 5, 57, -.9), 1, bevel=.5, stations=3, tile=150.0, tint=.85)
        for low, high in zip(edges, edges[1:]):
            model.rivets("iron", [(x, low + 5, 2.85), (x, high - 5, 2.85)], (0, 0, 1), .9)
    return model


def footbridge(shell):
    """Planks laid across side beams, sloping to the ground at one end, on the source's two stone beams."""
    model = Joiner(seed=5, vary=.13)
    for skin, rows in piece(settled(shell.on("131_2")), {"131_2": TOWN["SKINS"]["131_2"]}, deep=4.0, wear=.12).rows.items():
        model.rows.setdefault(skin, []).extend(rows)
    for x in (-207, -157, 145, 195):
        model.lay("gray", shaped, GIRDER, x, x + 12, 0, bevel=.9, tile=150.0, tint=.85)
    edges = np.r_[np.linspace(-880, -752, 6), np.linspace(-752, 0, 27)[1:]]
    for number, (near, far) in enumerate(zip(edges, edges[1:])):
        low, high = np.interp((near, far), (-880, -752, 0), (3, 32, 32))
        middle, up = ((near + far) / 2, (low + high) / 2 - 3.6), (0, low - high, far - near)
        left, right = model.rng.uniform(0, 3.5, 2)
        model.board("gray", (-208 + left, *middle), (208 - right, *middle), np.hypot(far - near, high - low) - 1.1, 7.0, up=up, bevel=1.2, stations=3, tile=150.0)
        for x in (-201, 201):
            model.rivets("iron", [(x, middle[0] + side * 7, middle[1] + 3.4 + side * 7 * (high - low) / (far - near)) for side in (-1, 1)], (0, 0, 1), 1.3)
    return model


def landing(shell):
    """The landing and its three curved steps of cracked stone, their edges worn."""
    return piece(boxed(settled(shell), ("a2a2a2",), "264_8"), SKINS, deep=5.0, wear=.2)


SKINS = {"red": partial(material, RED, (78, 35, 21), 1), "gray": partial(material, GRAY, (80, 62, 40), 2), "iron": partial(material, IRON, (62, 58, 56), 3, 256),
         "131_2": TOWN["SKINS"]["131_2"], **{page: partial(surface, page, CRACKED, blur=3.0, form=.8) for page in ("264_7", "264_8")}}
LOOKS = {**dict.fromkeys(SKINS, Look(True, glossiness=16, specular=.25)), "red": Look(True, glossiness=26, specular=.35), "iron": Look(True, glossiness=40, specular=.8)}
FAMILY = Family("docks", {"gangway": gangway, "pebridge": footbridge, "ncdockb1": landing}, SKINS, LOOKS, reach=45.0, shade=.55, thin=(3, 3, 2, 2.4))

if __name__ == "__main__":
    run(FAMILY, __doc__)
