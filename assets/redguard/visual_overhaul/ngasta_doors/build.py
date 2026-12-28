"""Build N'Gasta's two stone doors: the horned face glowering out of its toothed frame, and the winged crest under a pointed arch."""
from functools import lru_cache, partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import settled
from mold import Mold, lay_mold, molded, weathered
from overhaul_build import source_image
from relief import Layer, box, carved, emboss, every, less, mirrored, polygon
from remodel import Family, Look, Model, run
from scans import Stuff, surface
from setpiece import add_faces
from skins import source_pixels

GRAY, GREEN = Stuff("Rock030", relief=2.0, contrast=.7, gloss=.3, hue=.1), Stuff("Rock030", relief=2.2, contrast=.8, gloss=.3, hue=.2)
CREST = polygon((81, 14), (80, 84), (71, 97), (61, 98), (47, 91), (57, 116), (77, 143), (84, 142), (90, 133), (96, 142), (103, 143), (123, 116), (133, 91), (119, 98), (109, 97), (100, 84), (99, 14))
FIELD = polygon((15.5, 300), (15.5, 169), (43.7, 68), (81, 18), (99, 18), (136.3, 68), (164.5, 169), (164.5, 300))
FIN = polygon((9, 228), (28, 228), (39, 217), (47, 202), (54, 190), (58, 170), (61, 146), (53, 168), (43, 189), (31, 204), (9, 219))
LAYERS = (Layer(every(CREST, FIN, mirrored(FIN, 90)), 3.4, GREEN, None, 10.0, 9.0, wear=.5), Layer(less(box(-60, -60, 240, 320), FIELD), 4.2, GREEN, None, 10.0, 5.0, wear=.5))
#: How far a source pixel of the sculpted face stands out, in units.
SHARE = 1.25


def horned(mold):
    """The face: a bald, scowling head with pointed ears, a hooked mustache and a grin in a curling beard, in a toothed frame."""
    half, rng = mold.fold(105), np.random.default_rng(3)
    half.leaf(136, 90, -64, 31, 8.0, 7.0, 1.0)
    half.ball(105, 70, 42, 54, 15)
    half.ball(105, 118, 35, 48, 12)
    for x, y, wide, tall, high, base, turn in ((125, 93, 13, 7, 6, 10, -8), (105, 141, 10, 7, 4, 11, 0)):
        half.ball(x, y, wide, tall, high, base, turn, 1.5)
    half.ball(122, 82, 13, 6.5, 6, turn=-10, carve=True)
    half.ball(122, 82, 8, 3.4, 3.6, 7.5, -10)
    for line, wide, base in ((((105, 77), (112, 75), (119, 69), (126, 62), (134, 55)), (6, 6, 5, 3.6, .8), 13), (((112, 51), (121, 47.5), (132, 52)), (.8, 2.4, .6), 13.5), (((111, 45), (121, 41), (133, 46)), (.6, 2.0, .5), 13),
                             (((118, 64), (113, 62), (116, 57), (127, 55)), (2.2, 1.8, 2.0, .5), 13), (((105, 76), (105, 90), (105, 103)), (3.6, 4.6, 6.4), 14), (((106, 111), (114, 110), (122, 106), (130, 103), (135, 108)), (2.4, 3.4, 3.2, 2.2, .5), 13),
                             (((105, 131), (113, 129.5), (120, 124), (128, 117)), (3.0, 2.8, 2.2, .6), 11.5)):
        half.strand(line, wide, 1.0, base)
    half.ball(112, 103, 4.6, 3.8, 5, 14)
    for line, wide in ((((113, 97), (122, 101.5), (136, 97)), (1.0, 1.8, .8)), (((105, 121), (114, 119), (126, 112)), (4.2, 3.8, 1.0)), (((105, 136.5), (113, 135), (119, 130)), (1.4, 1.4, .5))):
        half.strand(line, wide, 1.2, carve=True)
    for x, y in zip(rng.uniform(105, 146, 420), rng.uniform(36, 168, 420)):
        cheek, crown = ((x - 105) / 27) ** 2 + ((y - 112) / 33) ** 2, ((x - 105) / 30) ** 2 + ((y - 62) / 46) ** 2
        inside = ((x - 105) / 40) ** 2 + ((y - (70 if y < 95 else 122)) / 46) ** 2
        if min(cheek, crown) > 1 and inside < 1.12:
            half.ball(x, y, rng.uniform(2.4, 4.0), rng.uniform(1.8, 2.8), 2.6, 11 * np.sqrt(max(1.2 - inside, .1)), rng.uniform(0, 180))
    edge = mold.fold(106)
    for y in (22, 40, 75, 108, 138, 171, 204, 237):
        edge.strand(((178, y - 6), (185, y + 3), (194, y + 12)), (.5, 3.2, 4.2), 1.0)
    mold.strand([(x, 11) for x in range(23, 191, 4)], 1.6, 1.0, carve=True)
    weathered(mold, source_pixels(source_image("270_3")).mean(-1), .45)


@lru_cache(None)
def face():
    """The sculpted relief of the door's page."""
    mold = Mold(*source_image("270_3").size)
    horned(mold)
    return mold


def horned_page():
    """The face's page: gray stone, green at its edges, dark in its hollows."""
    return molded(surface("270_3", GRAY, blur=9.0), face(), (186, 188, 182))


def face_door(shell):
    """The door with the horned face, sculpted on both its sides."""
    model, shell = Model(), settled(shell)
    lay_mold(model, shell, "270_3", face(), SHARE, 5.0, 14.0, .8)
    add_faces(model, shell.on("270_4").split(30), 40, .05)
    return model


def crest_door(shell):
    """The pointed door: its arch, crest and fins cut to stand out of the field."""
    model, shell = Model(), settled(shell)
    emboss(model, shell, "272_5", LAYERS, 5.0, limit=(5, 2.6, 1.6, 1.6))
    add_faces(model, shell.on("270_1").split(24), 40, .05)
    return model


def crest_page():
    """The pointed door's page."""
    return carved("272_5", GREEN, LAYERS, blur=3.0, form=.4)


SKINS = {"270_3": horned_page, "272_5": crest_page, "270_4": partial(surface, "270_4", GRAY, scale=16, blur=2.0, form=.7), "270_1": partial(surface, "270_1", GREEN, blur=2.0, form=.8)}
FAMILY = Family("ngasta_doors", {"ncdoor1": face_door, "ncdoort1": crest_door}, SKINS, dict.fromkeys(SKINS, Look(glossiness=30, specular=.45)), reach=30.0, shade=.7, thin=(1.2, 1.4, 1.4, 1.4))

if __name__ == "__main__":
    run(FAMILY, __doc__)
