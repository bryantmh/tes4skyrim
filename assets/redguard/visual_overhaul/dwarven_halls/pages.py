"""The dwarven halls' own pages: red carved walls, rune friezes, golden arches, machine stone, rock over the lava, drawings."""
from dataclasses import replace
from functools import lru_cache, partial
from pathlib import Path
from runpy import run_path

from dwarven_houses import pages as houses
from joinery import material
from observatory import plates
from observatory_engines import pages as engines
from relief import Layer, box, carved, every, less, oval, polygon, rim, stroke, traced, within
from scans import Stuff, carving, surface
from setpiece import plain



@lru_cache(None)
def table(file):
    """What another family's script defines."""
    return run_path(str(Path(__file__).resolve().parents[1] / file))


def borrowed(file, page):
    """The skin another family's script paints for `page`."""
    return table(file)["SKINS"][page]()


def from_other(file, pages):
    """{page: painter} of the `pages` another family's script paints."""
    return {page: partial(borrowed, file, page) for page in pages}


RUINS, WORKS, DOORS = "dwarven_ruins/pages.py", "dwarven_works/build.py", "dwarven_doors/build.py"
PLATES = ("234_0", "234_1", "234_3")
RED = Stuff("Rock058", relief=1.8, contrast=.8, gloss=.3, hue=.1)
STONE = Stuff("Rock030", relief=2.6, contrast=1.0, gloss=.16, hue=.2)
ROCK = Stuff("Rock030", relief=5.0, contrast=.8, gloss=.14, hue=.05)
GOLD = Stuff("Metal007", .6, relief=1.8, contrast=.8, gloss=.55, hue=.05)
STEEL = Stuff("Metal023", .7, relief=1.6, contrast=.9, gloss=.5, hue=.3)
VELLUM = Stuff("Paper006", relief=1.0, contrast=.8, gloss=.12, hue=.2)
WATER = Stuff("Metal023", relief=.2, contrast=.3, gloss=.95, hue=.1)
DARK = (24, 20, 16)


def raised(height, *shapes, color=None, stuff=RED, dome=4.0, flat=False):
    """What stands off a wall, in its own colors unless given one."""
    return Layer(every(*shapes), height, stuff, color, lift=8.0, dome=dome, flat=flat, wear=.3)


def sunk(height, *shapes, color=DARK, stuff=RED, flat=False):
    """What is cut into a wall."""
    return Layer(every(*shapes), -height, stuff, color, lift=8.0, flat=flat, wear=.0)


#: The pointed panel of the tall red wall: its leafy band, and the field inside it.
OGIVE = polygon((68, 6), (50, 45), (40, 85), (36, 125), (42, 165), (60, 197), (80, 207), (93, 180), (99, 140), (95, 95), (84, 50))
#: The frieze of runes that tops the halls: two moldings, the grooves under them, and the red figures on its bronze ground.
FRIEZE = (raised(6, box(-9, -9, 265, 5), box(-9, 57, 265, 73), stuff=GOLD, color=(104, 84, 56)), sunk(3, box(-9, 5, 265, 13), box(-9, 53, 265, 57), stuff=STONE, color=(34, 28, 22), flat=True),
          Layer(traced("224_0", (112, 34, 22), (104, 86, 56), .74, (4, 13, 252, 53)), 2, RED, (120, 32, 20), lift=9.0, dome=4.0, flat=True, wear=.2))
#: The six carved blocks of the half arch, set in their golden frame.
BLOCKS = (polygon((92, 14), (140, 9), (146, 29), (96, 48)), polygon((54, 36), (81, 30), (86, 57), (54, 88), (30, 68)), polygon((20, 83), (50, 88), (39, 144), (8, 136)),
          polygon((13, 153), (37, 151), (49, 197)), polygon((6, 162), (42, 205), (25, 217)), polygon((45, 205), (87, 233), (90, 244), (60, 251), (36, 226)))
#: The post of pierced rings on the stone wall.
HOLES = every(oval(63, 37, 9, 7.5), oval(63, 58, 7), oval(63, 81, 7), oval(63, 109, 8, 9))
#: The pipes drawn on the steel plate, and the joints they run through.
PIPES = every(*(stroke(2.4, *line) for line in (((38, 30), (54, 49), (38, 68)), ((66, 30), (79, 49), (66, 68)), ((38, 30), (45, 11), (60, 11), (66, 30)), ((28, 84), (88, 84)), ((23, 104), (118, 104)), ((37, 84), (37, 96)), ((75, 84), (75, 96)),
                                               ((56, 113), (56, 145), (48, 153), (50, 162), (59, 168), (58, 182), (50, 187), (30, 187), (13, 198), (13, 225), (35, 228), (66, 228), (94, 214), (120, 214)),
                                               ((75, 113), (75, 145), (84, 153), (82, 162), (72, 168), (80, 178), (82, 190), (70, 200), (45, 203), (13, 198)))), stroke(6, (56, 84), (56, 104)))
JOINTS = every(*(rim(oval(x, y, 8), 2.6) for x, y in ((38, 30), (66, 30), (54, 49), (79, 49), (38, 68), (66, 68), (35, 228), (66, 228), (94, 214))))
RIVETS = every(*(oval(x, y, 3.4) for x, y in ((16, 18), (94, 18), (10, 50), (103, 50), (14, 76), (97, 76), (14, 104), (89, 104), (58, 166), (73, 166))))
OWN = {
    "221_0": (raised(5, rim(OGIVE, 11), dome=8.0, flat=True), raised(6, box(-9, 226, 137, 236)), sunk(3, box(24, 24, 28, 214), box(108, 40, 111, 206), color=(34, 20, 16))),
    "221_1": (raised(5, less(box(-9, -9, 137, 247), box(9, 10, 118, 238))), sunk(3, box(-9, 249, 137, 253), color=(34, 16, 12), flat=True)),
    "224_0": FRIEZE,
    "226_0": (*(replace(one, shape=within(one.shape, box(-9, -9, 265, 64))) for one in FRIEZE), raised(6, box(-9, 243, 265, 249), stuff=GOLD, color=(104, 84, 56)), sunk(3, box(-9, 238, 265, 243), box(-9, 249, 265, 265), stuff=STONE, color=(34, 28, 22), flat=True)),
    "232_1": (raised(-5, *BLOCKS, dome=10.0),),
    "239_0": (sunk(5, box(4, 156, 44, 220, 3), box(192, 158, 232, 220, 3), color=None, stuff=GOLD),),
    "225_1": (), "225_2": (raised(6, rim(box(0, 0, 256, 256), 5), color=(150, 40, 16)),),
    "232_0": (raised(5, box(-9, -9, 137, 4), box(-9, 60, 137, 73), stuff=GOLD, color=(96, 66, 20)),),
    "283_7": (sunk(9, HOLES, stuff=STONE), raised(6, box(48, 28, 79, 124), stuff=STONE), raised(4, rim(box(-9, 35, 34, 99), 3), rim(box(94, 35, 140, 99), 3), box(-9, 20, 137, 26), stuff=STONE)),
    "283_1": (raised(4, rim(box(1, 1, 127, 127), 4), rim(oval(64, 65, 12), 3), oval(64, 65, 4), stuff=STONE),),
    "283_2": (raised(4, rim(box(6, 3, 57, 49), 2.6), rim(box(6, 50, 57, 125), 2.6), stuff=STONE),),
    "227_0": (sunk(7, box(26, 40, 68, 90), box(184, 38, 226, 97), box(116, 74, 140, 124), box(116, 178, 138, 214), stuff=STONE, color=None), raised(6, box(103, 44, 152, 234), less(box(16, 26, 90, 108), box(24, 36, 72, 94)), less(box(168, 28, 240, 106), box(180, 36, 230, 100)), stuff=STONE),
              raised(4, box(-9, 116, 98, 121), box(156, 116, 265, 121), box(-9, 158, 98, 163), box(156, 158, 265, 163), rim(box(40, 204, 84, 220), 3), stuff=STONE)),
    "227_1": (sunk(6, box(123, 50, 148, 82), box(130, 172, 153, 232), box(224, 64, 238, 116), box(224, 126, 238, 220), stuff=STONE, color=None), raised(6, box(71, -9, 98, 265), box(168, -9, 187, 265), stuff=STONE),
              raised(4, rim(box(116, 45, 154, 88), 5), rim(box(121, 160, 164, 240), 6), less(box(190, 118, 253, 252), box(196, 124, 247, 246)), less(box(2, 118, 70, 254), box(7, 123, 65, 249)), stuff=STONE)),
    "236_2": (raised(4, box(-1, -9, 18, 85), box(18, -9, 160, 11), stuff=STONE),),
    "226_1": (raised(2.0, JOINTS, RIVETS, stuff=STEEL, color=(104, 106, 118), dome=8.0), raised(1.5, PIPES, rim(box(1, 1, 127, 255), 5), stuff=STEEL, color=(70, 72, 84), dome=8.0)),
    "23_0": (raised(6, rim(box(3, 5, 253, 251), 14), stuff=STONE, color=(22, 28, 25)),),
    "222_3": ()}
#: Pages whose pictures are stone carving: their figures as relief, with how deep and which way they are lit.
FIGURES = {"225_1": (RED, 18.0), "225_2": (RED, 24.0), "283_1": (STONE, 16.0), "283_2": (STONE, 16.0), "232_0": (GOLD, 14.0)}
#: Rock faces, and how far each is softened: the shaft walls redden down to the lava.
ROCKS = {"223_0": 1.2, "223_1": 1.2, "222_0": 1.5, "222_1": 1.2, "222_2": 1.0, "222_3": 1.0}
LAYERS = {**houses.LAYERS, "23_2": (), **table(RUINS)["LAYERS"], **{page: engines.LAYERS[page] for page in ("247_1", "247_3", "247_6", "247_7", "246_0", "244_0")}, **{page: table(WORKS)["LAYERS"][page] for page in PLATES}, "239_2": table(DOORS)["LAYERS"]["239_2"], **OWN,
          **dict.fromkeys(("220_0", "220_1", "225_0", "236_0", "284_0", "284_1", "285_0", "285_1", "39_0", "3_1", "195_0", "26_0", "26_2", "void", *ROCKS), ())}


def drawn(page):
    """One of the halls' own carved pages in its own colors."""
    ground = {"224_0": GOLD, "226_0": RED, "239_0": GOLD, "232_1": GOLD, "226_1": STEEL}.get(page, STONE if page[:3] in ("227", "236", "283", "23_") else RED)
    return carved(page, ground, LAYERS[page], blur=1.0, form=1.2, bright=1.0 if page == "239_0" else 1.25, tiling=page not in ("226_1", "239_0"))


def lava():
    """Molten rock: bright between plates of its cooling crust."""
    return surface("195_0", Stuff("Lava004", relief=5.0, contrast=.9, gloss=.3, hue=.4), blur=1.6, form=1.0)


SKINS = {**houses.SKINS, **from_other(RUINS, table(RUINS)["SKINS"]), **{page: engines.SKINS[page] for page in ("247_1", "247_3", "247_6", "247_7", "246_0", "244_0")}, **from_other(WORKS, PLATES), **from_other(DOORS, ("239_2",)), "21_4": plates.SKINS["21_4"],
         **{page: partial(drawn, page) for page in OWN if page not in FIGURES and page != "222_3"}, **{page: partial(carving, page, stuff, deep, blur=1.6, sharp=1.3) for page, (stuff, deep) in FIGURES.items()},
         **{page: partial(surface, page, ROCK, blur=blur, form=1.0) for page, blur in ROCKS.items()}, "195_0": lava, "39_0": partial(surface, "39_0", WATER, blur=2.0, form=.6), "3_1": partial(surface, "3_1", WATER, blur=1.4, form=.8),
         **{page: partial(surface, page, VELLUM, scale=6, blur=.6) for page in ("284_0", "284_1", "285_0", "285_1")}, "26_0": partial(surface, "26_0", ROCK, blur=1.4, form=1.2), "26_2": partial(surface, "26_2", ROCK, blur=1.4, form=1.0),
         "boulder": partial(material, ROCK, (92, 78, 60), 5, 512), "void": partial(plain, (5, 5, 6), "smooth", .02)}
