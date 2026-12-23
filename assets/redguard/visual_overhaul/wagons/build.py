"""Build the wagons: the painted caravan with its wheel and shutters, the striped tents, and the ox wagon under its carpet."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import Courses, Fitting, house
from cloth import DOORS, carpet, cloth, striped, tent
from compose import Bar, Cut, Piece
from joined import ox_wagon, shutter, wheel
from joinery import material
from parts import beam, lay_rail
from remodel import Family, Look, run
from scans import Stuff, surface
from setpiece import arrises, plain

PLANKS = Stuff("Wood062", relief=2.0, contrast=1.0, gloss=.2, hue=.12)
FINE = Stuff("Wood067", .9, relief=1.8, contrast=.9, gloss=.24, hue=.3)
CLAY = Stuff("Concrete034", relief=1.4, contrast=1.4, gloss=.2)
IRON = Stuff("Metal023", .8, relief=1.6, contrast=.6, gloss=.5, hue=.4)
ROPE = Stuff("Fabric036", .5, relief=1.4, contrast=.9, gloss=.06, hue=.2)

WALLS = ("250_3", "250_4", "250_5", "250_6")
SKINS = {page: partial(surface, page, PLANKS, blur=.8, joints=7.0, form=1.6, seed=i) for i, page in enumerate(WALLS)}
SKINS |= {
    "250_0": partial(surface, "250_0", PLANKS, blur=2.0, form=.4), "250_2": partial(surface, "250_2", FINE, blur=.7, joints=2.0, form=2.0),
    "250_7": partial(surface, "250_7", FINE, blur=3.0), "250_8": partial(surface, "250_8", CLAY, blur=1.5, form=.8),
    "252_1": partial(surface, "252_1", FINE, blur=3.0, form=.3), "252_2": partial(surface, "252_2", FINE, blur=3.0, form=.3),
    "252_3": partial(surface, "252_3", FINE, blur=3.0, form=.3), "252_4": partial(surface, "252_4", Stuff("Metal023", relief=.4, contrast=.2, gloss=.7), blur=2.0),
    "252_6": partial(surface, "252_6", PLANKS, blur=2.5), "252_7": partial(surface, "252_7", FINE, blur=.7, joints=3.0, form=1.8),
    "253_4": partial(surface, "253_4", FINE, blur=1.5, form=.6), "253_5": partial(surface, "253_5", FINE, blur=2.5),
    "253_6": partial(surface, "253_6", IRON, blur=2.0), "253_7": partial(surface, "253_7", IRON, blur=1.0),
    "253_8": partial(surface, "253_8", ROPE, blur=1.2, form=1.5), "03384c": partial(plain, (0, 56, 74), "wood"),
    "138_3": partial(carpet, "138_3"), "carpet": partial(carpet, "138_3"),
    "137_1": partial(striped, "137_1", 8, 1), "137_2": partial(striped, "137_2", 8, 2), "253_0": partial(striped, "253_0", 6, 3), "253_1": partial(striped, "253_1", 6, 4),
    "cord": partial(material, ROPE, (124, 98, 66), 5, 512), "hem": partial(cloth, (62, 60, 74), 512, 6), "dark": partial(cloth, (16, 13, 12), 256, 15), "pole": partial(material, PLANKS, (62, 44, 30), 7),
    "iron": partial(material, IRON, (70, 70, 72), 8), "wheelwood": partial(material, FINE, (88, 40, 27), 9), "redpaint": partial(material, FINE, (106, 32, 12), 10),
    "shutterwood": partial(material, FINE, (84, 34, 19), 11), "plank": partial(material, PLANKS, (132, 84, 46), 12), "oldwood": partial(material, PLANKS, (94, 56, 32), 13),
    "palewood": partial(material, FINE, (136, 100, 64), 14)}

#: The painted door's leaf under its arch, and the bar and curtained openings the caravan shows.
LEAF = Cut(((14, 256), (14, 33), (49, 14), (107, 14), (142, 33), (142, 256)))
SPOKES = tuple(Bar(32 + 30 * np.cos(a), 32 + 30 * np.sin(a), 32 - 30 * np.cos(a), 32 - 30 * np.sin(a), 3.2) for a in np.arange(4) * np.pi / 4)
FITTINGS = {"252_7": Fitting(holes=(((LEAF,), 3.0),)), "253_8": Fitting(holes=(((Piece(3, 0, 61, 64),), 5.0),)),
            "252_4": Fitting(parts=((SPOKES, 1.6),)),
            "250_0": Fitting(parts=((tuple(Piece(0, top + .8, 256, top + 23.2) for top in range(0, 192, 24)), 2.0),))}
ROOFS = {"250_8": Courses((.17, .40, .61, .82), tuple(np.arange(6) / 6 + .05), 5.0, 3.0, 5.0)}
FRAMES = [("252_1", ("253_8",), None, (3.5, 4.0)), ("252_1", ("252_7",), None, (4.0, 4.5)), ("252_1", ("252_4",), None, (3.0, 3.5)),
          ("250_7", ("250_2",), WALLS, (3.0, 3.5))]


def caravan(shell):
    """The painted caravan: tiled bow roof, set-in door and windows framed in wood, and posts at the corners of its walls."""
    model = house(shell, SKINS, roofs=ROOFS, fittings=FITTINGS, frames=FRAMES, crease=30, deep=2.0, wear=.2)
    posts = [line for line in arrises(shell, WALLS, 50.0) if np.ptp(line[:, 2]) > .9 * np.linalg.norm(line[-1] - line[0])]
    lay_rail(model, "252_1", posts, beam(4.5, 4.5), 60, 60)
    return model


CLOTH = Look(True, glossiness=8, specular=.08)
METAL = Look(glossiness=45, specular=.9, mirror=.35, cube="textures" + chr(92) + "cubemaps" + chr(92) + "shinydull_e.dds")
LOOKS = dict.fromkeys((*DOORS, "137_2", "253_0", "carpet", "138_3", "hem", "dark"), CLOTH) | {"iron": METAL, "253_6": METAL, "253_7": METAL}
LOOKS |= dict.fromkeys(("250_0", "250_2", "250_7", "252_1", "252_2", "252_3", "252_7", *WALLS), Look(True, glossiness=26, specular=.4))
MODELS = {"gypcart": caravan, "gypwheel": wheel, "gypshutr": shutter, "bwaga001": ox_wagon,
          "gyptent": partial(tent, pages=("253_0", "253_1"), posts=("252_6",),
                             pegs=(((-174, -84, 42), (-215, -112, -128)), ((-174, 80, 42), (-215, 108, -128)))),
          "mktent1": partial(tent, pages=("137_1", "137_2"))}
FAMILY = Family("wagons", MODELS, SKINS, LOOKS, reach=40.0, shade=.65, thin=(1.2, 1.4, 1.6, 2.2))

if __name__ == "__main__":
    run(FAMILY, __doc__)
