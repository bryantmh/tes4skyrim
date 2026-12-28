"""The catacomb rooms' own pages: rough white walls over inlaid bands, hexagon floors, mosaics, painted warriors, herringbone brick."""
from functools import lru_cache, partial
from pathlib import Path
from runpy import run_path

import numpy as np

from joinery import material
from relief import Layer, box, carved, every, less, oval, polygon, rim, traced, within
from skins import Skin
from scans import Stuff, carving, surface

WALL = Stuff("Plaster003", relief=2.0, contrast=.8, gloss=.12, hue=.0)
CLAY = Stuff("Rock030", relief=2.2, contrast=.8, gloss=.16, hue=.1)
INLAY = Stuff("Concrete034", .6, relief=.8, contrast=.6, gloss=.5, hue=.1)
WOOD = Stuff("Wood067", relief=2.4, contrast=1.0, gloss=.2, hue=.1)
IRON = Stuff("Metal023", .7, relief=1.6, contrast=.8, gloss=.45, hue=.2)
MARBLE = Stuff("Marble012", relief=.8, contrast=.7, gloss=.5, hue=.1)
EMBER = Stuff("Lava004", relief=6.0, contrast=.8, gloss=.2, hue=.2)


@lru_cache(None)
def table(file):
    """What another family's script defines."""
    return run_path(str(Path(__file__).resolve().parents[1] / file))


def borrowed(file, page):
    """The skin another family's script paints for `page`."""
    return table(file)["SKINS"][page]()


PILLARS, DOORS, RELICS, HALLS = "catacomb/pages.py", "crypt_doors/pages.py", "catacomb_relics/pages.py", "dwarven_halls/pages.py"


def raised(height, *shapes, stuff=CLAY, dome=3.0, flat=False):
    """What stands off a wall, in its own colors."""
    return Layer(every(*shapes), height, stuff, None, lift=8.0, dome=dome, flat=flat, wear=.3)


def sunk(height, *shapes, flat=False):
    """What is cut into a wall, in its own colors."""
    return Layer(every(*shapes), -height, CLAY, None, lift=7.0, flat=flat, wear=.0)


def octagon(x, y, out):
    """An eight-sided plate reaching `out` from its middle to its flat sides."""
    cut = .42 * out
    return polygon((x - cut, y - out), (x + cut, y - out), (x + out, y - cut), (x + out, y + cut), (x + cut, y + out), (x - cut, y + out), (x - out, y + cut), (x - out, y - cut))


def banded(top, bottom, *panels, low=False):
    """A band across a wall from `top` to `bottom` with framed panels on it; `low` at the foot of the page."""
    whole = box(-9, top, 137, 265 if low else bottom)
    return (raised(8, *(rim(box(*panel), 3) for panel in panels)), raised(5, whole))


ARCH = polygon((1, 265), (1, 130), (36, 51), (98, 2), (158, 2), (217, 51), (255, 130), (255, 265))
GATE = polygon((31, 265), (31, 128), (60, 64), (104, 31), (152, 31), (196, 64), (225, 128), (225, 265))
LOW_ARCH = polygon((3, 265), (5, 57), (92, 3), (164, 3), (250, 57), (252, 265))
LOW_GATE = polygon((39, 265), (38, 62), (80, 30), (172, 30), (218, 62), (217, 265))
ALL = box(-9, -9, 265, 265)
#: The foot and the top of the great shaft's walls, the pick painted on them, and the studs of a plank door.
BASED = (raised(5, box(-9, 221, 137, 232), box(-9, -9, 137, 17)), raised(3, box(-9, 232, 137, 265)))
PICK = polygon((31, 30), (97, 30), (97, 48), (80, 68), (80, 108), (103, 116), (63, 178), (24, 116), (47, 108), (47, 68), (31, 48))
STUDS = every(*(oval(x, y, 6) for x in (18, 64, 109) for y in (34, 222)))
STONES = ((2, 4, 20, 28), (23, 4, 66, 28), (68, 4, 84, 28), (87, 4, 126, 28))
OWN = {
    "205_1": banded(-9, 64, (11, 8, 117, 56)), "207_3": banded(-9, 73, (11, 9, 117, 56)), "205_6": banded(211, 265, (8, 220, 58, 248), (71, 220, 122, 248), low=True),
    "210_3": (raised(6, box(-9, 209, 137, 218)), raised(5, box(-9, -9, 137, 21)), raised(3, box(-9, 218, 137, 265))), "211_1": BASED,
    "206_2": (raised(4, *(rim(box(*stone), 3) for stone in STONES), stuff=INLAY), raised(5, box(-9, -9, 137, 3), box(-9, 29, 137, 41), stuff=INLAY)), "206_4": (sunk(4, box(21, 21, 107, 106)),),
    "206_8": (raised(4, box(-9, -9, 18, 265), stuff=INLAY),), "206_9": (raised(4, box(-9, -9, 18, 265), box(46, -9, 73, 265), stuff=INLAY),),
    "207_0": (raised(8, rim(within(ARCH, less(box(-9, -9, 265, 265), GATE)), 4)), raised(5, within(ARCH, less(box(-9, -9, 265, 265), GATE)))),
    "210_0": (raised(8, rim(within(LOW_ARCH, less(ALL, LOW_GATE)), 4)), raised(5, within(LOW_ARCH, less(ALL, LOW_GATE)))),
    "214_7": (raised(5, less(ALL, polygon((8, 238), (8, 58), (53, 12), (75, 12), (120, 58), (120, 238)))),), "214_0": (raised(4, less(ALL, box(32, 32, 223, 223)), stuff=INLAY),),
    "213_1": (raised(4, rim(oval(128, 128, 104), 7), rim(oval(128, 128, 55), 6), rim(oval(128, 128, 29), 5), rim(box(14, 14, 242, 242), 8)),), "213_4": (raised(4, box(-9, -9, 265, 8), box(-9, 96, 265, 106)),),
    "213_5": (raised(4, box(-9, 43, 265, 49)),), "214_1": (raised(4, box(-9, -9, 265, 27), box(-9, 99, 265, 137)),), "214_2": (raised(3, rim(oval(64, 63, 15), 4), less(ALL, box(15, 15, 113, 112))),), "214_3": (raised(4, box(-9, 48, 137, 73)),),
    "213_2": (raised(3, box(-9, -9, 8, 137), box(56, -9, 73, 137), stuff=INLAY),), "199_5": (raised(3, box(-9, -9, 137, 4), box(-9, 28, 137, 41)),), "209_8": banded(219, 265, (5, 223, 59, 252), (69, 223, 123, 252), low=True),
    "211_2": BASED, "211_8": (*BASED, sunk(5, PICK)), "211_9": (*BASED, sunk(5, PICK)), "207_5": (),
    "198_0": (raised(5, less(ALL, box(15, 15, 241, 113))), Layer(traced("198_0", (186, 176, 160), (76, 18, 14), .52, (17, 15, 240, 112)), 4, INLAY, None, lift=9.0, dome=6.0, wear=.2)),
    **dict.fromkeys(("199_0", "133_7"), (raised(6, STUDS, stuff=IRON, dome=16.0), raised(3, box(-9, 22, 137, 46), box(-9, 211, 137, 235), stuff=IRON))),
    "209_7": (), "212_5": (raised(3, box(-9, 40, 265, 46), box(-9, 2, 265, 6), box(-9, 60, 265, 64)),), "212_6": (raised(3, box(-9, 42, 265, 47), box(-9, 60, 265, 64)),)}
#: Pages other families paint, and the relief they get here.
SHARED = {"208_4": (raised(5, rim(octagon(64, 62, 54), 8)), raised(3, rim(oval(64, 62, 33), 4))), "206_5": (raised(5, less(box(-9, -9, 137, 137), box(20, 18, 108, 114))),), "206_7": (raised(4, box(-9, 15, 137, 49)),), "206_1": table(DOORS)["LAYERS"]["206_1"],
          **dict.fromkeys(("208_1", "208_2", "208_3", "208_7", "208_8", "208_10", "210_10", "210_11"), ())}
#: Walls and floors hewn from the living rock.
HEWN = ("205_0", "205_5", "205_7", "209_6", "209_2", "207_6", "206_6", "211_5", "209_0", "213_6", "213_3", "209_10", "312_0")
LAYERS = {**OWN, **SHARED, **dict.fromkeys((*HEWN, "205_4", "206_0", "207_2", "211_6", "212_0", "212_7", "209_4", "209_5", "132_2", "210_1", "void", "195_0", "207_7", "208_11", "206_3", "214_5", "214_8", "209_1", "211_4", "214_9", "312_1", "312_2", "312_3", "133_6", "131_0", "277_12", "16_7", "coin"), ())}


def drawn(page):
    """One of the rooms' own banded pages in its own colors."""
    ground = {"205_1": WALL, "205_6": WALL, "209_8": WALL, "211_2": WALL, "211_8": WALL, "211_9": WALL, "214_0": WALL, "207_5": WALL, "199_0": WOOD, "133_7": WOOD, "210_3": WALL, "211_1": WALL, "206_2": INLAY, "206_8": WALL, "206_9": WALL}.get(page, CLAY)
    return carved("catacomb/" + page, ground, LAYERS[page], blur=.9, form=1.3, bright=1.1, scale=16 if page in ("206_2", "207_3", "199_5", "213_2", "214_3") else 8)


def treasure(size=1024, across=76, count=950):
    """A heap of gold coins seen from above, each tipped its own way on the ones under it, repeating both ways."""
    gold, rng = material(Stuff("Metal007", .6, relief=.6, contrast=.6, gloss=.7, hue=.1), (206, 140, 44), 9, size), np.random.default_rng(5)
    color, height, down, over = gold.color.copy(), np.zeros((size, size)), *np.mgrid[-43:44, -43:44]
    for number in range(count):
        rows, cols = ((middle + way) % size for middle, way in zip(rng.integers(0, size, 2), (down, over)))
        tip, reach = rng.normal(0, .1, 2), across / 2 * rng.uniform(.85, 1.1)
        far = np.hypot(over, down / rng.uniform(.75, 1))
        inside, rim = far < reach, (far > .8 * reach) & (far < reach)
        level = 10 + tip[0] * over + tip[1] * down + 3 * rim
        shade = rng.uniform(.8, 1.35) * (1 - .4 * np.clip((far - .9 * reach) / (.1 * reach), 0, 1))
        color[rows[inside], cols[inside]] = gold.color[rows[inside], cols[inside]] * shade[inside][:, None]
        height[rows[inside], cols[inside]] = level[inside]
    return Skin(np.clip(color, 0, 1), height + .3 * gold.height, gold.gloss)


SKINS = {**{page: partial(borrowed, PILLARS, page) for page in SHARED if page != "206_1"}, "206_1": partial(borrowed, DOORS, "206_1"), **{page: partial(drawn, page) for page in OWN},
         **{page: partial(surface, page, WALL, blur=1.6, form=1.5) for page in ("205_5", "205_7", "209_6", "209_2", "207_6", "209_0", "213_6", "213_3")}, "205_0": partial(surface, "205_0", WALL, blur=4.0, form=.5), "206_6": partial(surface, "206_6", CLAY, blur=1.4, form=1.0),
         "205_4": partial(surface, "205_4", WALL, blur=.8, form=.5), "206_0": partial(surface, "catacomb/206_0", CLAY, blur=2.0, joints=16.0, form=.8), "207_2": partial(surface, "207_2", CLAY, blur=1.4, scale=16, form=.8),
         "211_6": partial(surface, "211_6", CLAY, blur=1.2, joints=12.0, form=.8), "212_0": partial(carving, "212_0", CLAY, 16.0, blur=1.4, sharp=1.0), "212_7": partial(carving, "212_7", CLAY, 16.0, scale=16, blur=2.0),
         "209_4": partial(surface, "209_4", WOOD, blur=1.4, form=.6), "132_2": partial(material, WOOD, (98, 68, 34), 4, 512), "211_5": partial(surface, "211_5", WOOD, blur=1.4, form=1.0), "209_5": partial(surface, "209_5", WALL, blur=1.2, form=1.4),
         "210_1": partial(surface, "210_1", EMBER, blur=1.2, form=1.2), "void": partial(material, CLAY, (6, 6, 6), 6, 256),
         "195_0": partial(borrowed, HALLS, "195_0"), "207_7": partial(borrowed, RELICS, "207_7"), "208_11": partial(borrowed, RELICS, "208_11"), "206_3": partial(surface, "206_3", WALL, blur=.8, form=.6),
         **{page: partial(surface, page, MARBLE, blur=.9, form=.4) for page in ("214_5", "214_8")}, **{page: partial(surface, page, CLAY, blur=1.4, form=1.0) for page in ("209_1", "209_10", "312_0", "312_1", "312_2", "277_12", "131_0")},
         "211_4": partial(surface, "211_4", IRON, blur=1.4, scale=16), **{page: partial(surface, page, WOOD, blur=1.0, form=1.0) for page in ("312_3", "133_6", "16_7")}, "214_9": treasure,
         "coin": partial(material, Stuff("Metal007", .6, relief=1.0, contrast=.8, gloss=.7, hue=.1), (214, 148, 48), 8, 256)}
