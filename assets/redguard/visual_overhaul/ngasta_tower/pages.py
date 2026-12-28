"""The necromancer's tower: great green stone blocks, leaded windows of colored glass, moss-grown tiles and rusted horns."""
from functools import partial

import numpy as np

from relief import Layer, box, carved, every, less, oval, polygon, rim, stroke, traced, within
from scans import Stuff, surface

STONE = Stuff("Rock030", 1.2, relief=3.0, contrast=1.1, gloss=.12, hue=.3)
TILE = Stuff("Rock058", 1.0, relief=2.4, contrast=1.1, gloss=.14, hue=.3)
HORN = Stuff("Wood062", .7, relief=2.6, contrast=1.3, gloss=.3, hue=.3, turn=90.0)
OAK = Stuff("Wood067", 1.2, relief=3.2, contrast=1.2, gloss=.18, hue=.3)
SOIL = Stuff("Rock029", 1.2, relief=3.0, contrast=1.0, gloss=.08, hue=.3)
GLASS = Stuff("Concrete034", .8, relief=.7, contrast=.7, gloss=.7, hue=.1)
LEAD = Stuff("Metal023", .6, relief=1.2, contrast=1.0, gloss=.4, hue=.2)
NIGHT, PEWTER, FRAME = (26, 32, 28), (74, 76, 78), (104, 118, 104)


# ---------------------------------------------------------------------------
# Walls
# ---------------------------------------------------------------------------

#: The joints between the great blocks, which run on from page to page.
JOINTS = every(stroke(4.5, (-9, 98), (30, 96), (62, 92), (96, 92), (137, 98)), stroke(5, (90, -9), (87, 30), (91, 60), (90, 92)), stroke(3.5, (46, 96), (38, 126), (41, 158), (40, 186)),
               stroke(4.5, (-9, 184), (42, 188), (82, 187), (137, 182)), stroke(4, (92, 188), (84, 212), (66, 238), (58, 265)))
#: Soil heaped and splashed up the foot of the walls.
FOOT = polygon((-9, 224), (8, 219), (22, 204), (30, 206), (40, 222), (54, 208), (62, 184), (70, 186), (80, 204), (98, 202), (106, 214), (120, 222), (137, 224), (137, 265), (-9, 265))


def blocks(*around):
    """The joints of the wall, cut deep, but for what stands in `around`."""
    return Layer(less(JOINTS, *around) if around else JOINTS, -11, STONE, NIGHT, lift=12.0, wear=.0)


# ---------------------------------------------------------------------------
# Windows
# ---------------------------------------------------------------------------

GREEN, AMBER, WINE, BLUE, RED, PLUM = (52, 92, 70), (232, 150, 58), (112, 34, 24), (42, 122, 186), (196, 64, 34), (84, 40, 46)
#: The panes of the pointed windows: where the middle of each lies on the page, and its color.
PANES = ((62, 54, GREEN), (42, 63, AMBER), (81, 61, AMBER), (52, 79, WINE), (76, 80, BLUE), (93, 80, WINE), (41, 98, RED), (64, 104, AMBER), (84, 106, GREEN), (46, 123, BLUE), (71, 128, RED),
         (92, 128, RED), (41, 147, PLUM), (59, 153, AMBER), (82, 153, BLUE), (47, 174, RED), (72, 173, GREEN), (92, 175, WINE), (35, 186, AMBER), (56, 196, BLUE), (80, 194, WINE), (65, 215, AMBER), (39, 211, GREEN))
OPENING = polygon((35, 217), (35, 68), (46, 54), (64, 41), (82, 54), (93, 68), (93, 217))
SURROUND = polygon((25, 223), (25, 60), (42, 42), (64, 27), (86, 42), (102, 60), (102, 223))
ROSE = polygon((127, -9), (219, 28), (262, 127), (220, 226), (127, 265), (38, 226), (-9, 127), (37, 28))
ROSE_LIGHT = polygon((127, 14), (208, 42), (242, 127), (209, 212), (127, 242), (48, 212), (15, 127), (48, 42))


def pane(number, narrower=1.7, panes=PANES):
    """One pane: every place nearer its middle than any other's, less half the lead round it."""
    spots = np.array([spot[:2] for spot in panes], float)
    own, others = spots[number], np.delete(spots, number, 0)

    def depth(x, y):
        """Distance inside the pane."""
        x, y = np.broadcast_arrays(np.asarray(x, float), np.asarray(y, float))
        near = np.full(x.shape, np.inf)
        for other in others:
            way = (other - own) / np.linalg.norm(other - own)
            near = np.minimum(near, (own + other) / 2 @ way - x * way[0] - y * way[1])
        return near - narrower
    return depth


CELLS = [pane(number) for number in range(len(PANES))]
WINDOW = (*(Layer(within(cell, OPENING), -.1, GLASS, spot[2], lift=1.0, dome=-3.0, flat=True, wear=.0) for cell, spot in zip(CELLS, PANES)),
          Layer(less(OPENING, *CELLS), .1, LEAD, PEWTER, lift=8.0, flat=True), Layer(OPENING, -15, GLASS, NIGHT, lift=10.0),
          Layer(box(20, 217, 107, 226), 20, STONE, FRAME), Layer(less(SURROUND, OPENING), 13, STONE, FRAME))
LEADING = Layer(within(traced("266_7", (30, 26, 24), (150, 70, 40), .8, (0, 0, 256, 256)), ROSE_LIGHT), .1, LEAD, PEWTER, lift=7.0, flat=True)
LAYERS = {
    "262_4": (blocks(),), "261_1": (Layer(FOOT, .1, SOIL, (84, 56, 28), lift=5.0, flat=True), blocks()), "261_3": (*WINDOW, blocks(SURROUND, box(20, 217, 107, 226))),
    "266_7": (LEADING, Layer(ROSE_LIGHT, -7, GLASS, None, lift=10.0, dome=2.0, wear=.0), Layer(rim(ROSE_LIGHT, -4), 4, STONE, FRAME), Layer(ROSE, 7, STONE, (150, 164, 150))),
    "260_7": (Layer(rim(oval(99, 88, 53, 47), 8), 7, OAK, None, dome=5.0), Layer(every(box(-9, -9, 201, 13), polygon((-9, 185), (-9, -9), (15, -9), (12, 185)), polygon((201, 185), (201, -9), (172, -9), (184, 185))), 9, OAK),
              Layer(every(*(box(x - 1.3, 8, x + 1.3, 185) for x in (44, 75, 106, 138, 166))), -4, OAK, (24, 14, 10), wear=.0))}


def drawn(page):
    """One carved page, looked up here so a worker can paint it."""
    return carved(page, OAK if page == "260_7" else STONE, LAYERS[page], blur=1.0 if page == "266_7" else 3.0, form=.5 if page == "260_7" else .25, bright=1.7 if page == "266_7" else 1.12, tiling=page not in ("260_7", "266_7"))


SKINS = {page: partial(drawn, page) for page in LAYERS} | {
    "261_6": partial(surface, "261_6", TILE, blur=2.4, form=.5), "261_7": partial(surface, "261_7", STONE, blur=1.6, form=.9),
    "260_3": partial(surface, "260_3", HORN, blur=4.0), "261_2": partial(surface, "261_2", SOIL, blur=4.0, form=.3)}
