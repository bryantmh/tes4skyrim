"""The shop signs' faces: lettering traced from the source, and the picture each shop hangs out, painted on wood or cut in stone and iron."""
from functools import partial

import numpy as np
from scipy.interpolate import CubicSpline

from relief import Layer, box, carved, every, oval, polygon, rim, stroke, traced, within
from scans import Stuff

WALNUT = Stuff("Wood067", 1.4, relief=3.4, contrast=1.1, gloss=.16)
CHERRY = Stuff("Wood062", 1.4, relief=3.0, contrast=1.0, gloss=.18)
STONE = Stuff("Rock030", 1.2, relief=3.0, contrast=.9, gloss=.10)
IRON = Stuff("Metal023", .9, relief=2.4, contrast=1.1, gloss=.45, hue=.4)
PAINT = Stuff("Wood067", 1.4, relief=.6, contrast=.4, gloss=.18, hue=.2)
SCARLET, BONE, INK = (190, 32, 18), (222, 214, 198), (50, 34, 22)
YELLOW, ORANGE = (250, 184, 56), (236, 122, 36)


# ---------------------------------------------------------------------------
# Shapes
# ---------------------------------------------------------------------------

def loop(x, y, wide, tall, thick, start=0, end=360):
    """A band along an oval between two angles, in degrees clockwise from the right."""
    turns = np.radians(np.linspace(start, end, 33))
    return stroke(thick, *zip((x + wide * np.cos(turns)).round(3).tolist(), (y + tall * np.sin(turns)).round(3).tolist()))


def lens(x, top, bottom, wide, thick):
    """A pointed loop from `top` to `bottom`: two bowed bands that cross at its ends."""
    down = np.linspace(0, 1, 15)
    bow = wide * np.sin(np.pi * down) ** .8
    return every(*(stroke(thick, *zip((x + side * bow).round(3).tolist(), (top + (bottom - top) * down).round(3).tolist())) for side in (-1, 1)))


def ray(x, y, turn, long, wide=4.6):
    """One point of a compass rose about (x, y), `turn` degrees from the top."""
    spots = [(x + r * np.sin(np.radians(a)), y - r * np.cos(np.radians(a))) for a, r in ((turn - 22.5, wide), (turn, long), (turn + 22.5, wide))]
    return polygon(*spots, (x, y))


def curl(wide, *corners):
    """A smooth pen stroke through `corners`."""
    at = np.linspace(0, len(corners) - 1, 6 * len(corners))
    bent = CubicSpline(np.arange(len(corners)), np.array(corners, float))(at)
    return stroke(wide, *map(tuple, bent.round(3).tolist()))


def scrawl(wide, *lines):
    """Several pen strokes."""
    return every(*(stroke(wide, *line) for line in lines))


def painted(shape, color, fade=.15):
    """A shape brushed straight onto the wood, flat and worn."""
    return Layer(shape, 0, PAINT, color, lift=0.0, flat=True, wear=.0, fade=fade)


# ---------------------------------------------------------------------------
# The eight faces
# ---------------------------------------------------------------------------

WOOD = (52, 32, 28)
#: The bookseller's: his name in gold over an open book on its green cover.
LEAVES = every(polygon((20, 55), (51, 25), (57, 31), (66, 21), (74, 42), (74, 56), (56, 80), (42, 84), (41, 72)), 
               polygon((73, 52), (84, 53), (108, 62), (110, 68), (81, 109), (44, 86), (42, 82), (53, 77)))
BOOK = (painted(traced("149_4", (250, 220, 90), WOOD, .24, (32, 2, 92, 20)), YELLOW),
        painted(within(traced("149_4", (150, 120, 100), (240, 236, 214), .40, (24, 28, 106, 106)), LEAVES), (112, 84, 62), .1),
        painted(stroke(1.6, (73, 53), (54, 78)), (150, 116, 84), .1), painted(LEAVES, (214, 200, 160), .2),
        painted(polygon((16, 55), (48, 21), (60, 27), (66, 19), (78, 44), (112, 63), (112, 70), (82, 113), (34, 86), (38, 74)), (30, 58, 40)))
#: The mages' guild: its eye with trailing lashes, and the runes about it.
RUNES = ((22, 8, 78, 44), (96, 42, 120, 104), (10, 76, 42, 110), (42, 80, 66, 92))
GUILD = (painted(oval(57, 54, 3.6), SCARLET, .1), painted(rim(oval(57, 54, 7), 2.6), YELLOW, .1), painted(oval(57, 54, 10.5), SCARLET, .1),
         painted(polygon((23, 57), (34, 48), (44, 43), (62, 42), (78, 46), (89, 57), (76, 67), (60, 70), (44, 68), (32, 64)), ORANGE, .1),
         painted(polygon((21, 57), (34, 45), (44, 41), (64, 40), (80, 44), (91, 57), (78, 69), (60, 72), (44, 70), (32, 66)), (150, 44, 20)),
         painted(every(curl(3.4, (76, 46), (88, 41), (95, 32), (94, 21)), curl(3.4, (76, 67), (88, 73), (95, 85), (92, 100)), curl(3.4, (64, 73), (71, 80), (71, 91), (61, 101))), ORANGE, .1),
         painted(traced("149_0", (225, 40, 24), (44, 28, 24), .22, *RUNES), (255, 60, 36), .08))
#: A white figure of two loops over a dark ring, in a double frame.
KNOT = (painted(every(lens(63, 22, 66, 14.5, 3.4), lens(63, 62, 106, 14.5, 3.4)), BONE, .25), painted(loop(63, 64, 30, 14, 2.6), (34, 26, 20)),
        painted(every(rim(box(23, 18, 100, 108), 3.2), rim(box(40, 32, 84, 94), 2.4)), (62, 30, 18), .4))
#: The silversmith's stepped niche, and the smith's riveted plate.
NICHE = (Layer(box(38, 30, 84, 98), -3.2, STONE, (52, 54, 62)), Layer(box(29, 24, 92, 103), -2.0, STONE, (92, 94, 100)), Layer(box(20, 14, 103, 112), -.8, STONE, (66, 68, 74)))
RIVETS = ((11, 17), (63, 9), (114, 17), (21, 27), (105, 27), (8, 47), (117, 47), (20, 52), (4, 70), (18, 70), (107, 70), (121, 70), (8, 93), (21, 87), (105, 87), (117, 93),
          (21, 113), (63, 116), (104, 113), (11, 123), (114, 123), (2, 6), (124, 6))
SMITHY = (Layer(box(44, 38, 82, 92), -1.6, IRON, (54, 60, 76)), Layer(box(40, 33, 87, 95), -1.0, IRON, (64, 70, 88)), Layer(box(28, 21, 99, 106), .9, IRON, (92, 100, 124)),
          Layer(box(24, 14, 104, 107), -.8, IRON, (40, 38, 42)))
#: Gerrick's: his name, and the three balls of the pawnbroker.
GOODS = (painted(traced("149_5", (236, 172, 40), WOOD, .22, (2, 30, 126, 72)), YELLOW, .1), painted(every(*(oval(x, 99, 6.6) for x in (46, 61, 76))), YELLOW, .1),
         painted(every(loop(61, 98, 15, 20, 2.6, 180, 360), stroke(2.2, (61, 78), (61, 96))), YELLOW))
RED = ("149_6", (236, 44, 28), WOOD)
TAVERN = (painted(every(traced(*RED, .24, (12, 18, 122, 52), (38, 54, 92, 74)), traced(*RED, .32, (50, 80, 86, 110)), traced(*RED, .5, (20, 46, 42, 110), (88, 44, 114, 110))), (255, 66, 42), .05),)
#: The mapmaker's: a compass rose in gold over a torn parchment chart.
ROSE = every(rim(oval(88, 53, 20.5), 1.8), *(ray(88, 53, turn, 13 if turn % 90 else 19) for turn in range(0, 360, 45)))
MARKS = every(rim(oval(70, 28, 4.2), 1.0), rim(oval(99, 77, 4.2), 1.0), rim(oval(65, 101, 4.2), 1.0),
              scrawl(1.0, ((36, 44), (40, 53)), ((33, 50), (43, 47)), ((38, 66), (47, 61)), ((40, 69), (49, 64)), ((50, 78), (56, 72), (60, 78), (66, 70)), ((58, 94), (64, 88), (68, 93), (74, 84)),
                     ((44, 44), (50, 41)), ((54, 40), (60, 40)), ((74, 94), (80, 89))))
#: The compass's N and E, which the source paints half in lavender, drawn with the pen of its other letters.
LETTERS = every(scrawl(2.5, ((85.5, 33), (86, 22)), ((86, 22), (95, 32.5)), ((95, 32.5), (95.5, 21)), ((115, 45.5), (115, 56.5))),
                scrawl(1.9, ((82.5, 23), (86, 21.5)), ((95.5, 21), (99, 22.5)), ((112, 46.5), (123.5, 45.5)), ((115, 51), (121, 50.5)), ((112.5, 57), (124.5, 55.5))))
CHART = (painted(every(ROSE, LETTERS, traced("149_7", (248, 210, 70), (92, 68, 44), .2, (74, 10, 102, 18), (82, 74, 96, 96), (44, 44, 66, 62))), YELLOW, .1),
         painted(MARKS, INK, .1),
         painted(polygon((18, 50), (32, 38), (38, 32), (54, 27), (66, 18), (78, 12), (82, 20), (92, 30), (104, 62), (110, 78), (113, 86), (104, 90), (90, 98), (74, 106), (57, 114), (52, 108),
                         (54, 100), (42, 82), (34, 66), (30, 58)), (138, 108, 64)))
LAYERS = {"149_0": GUILD, "149_1": NICHE, "149_2": SMITHY, "149_3": KNOT, "149_4": BOOK, "149_5": GOODS, "149_6": TAVERN, "149_7": CHART}
#: What a sign is cut from, and its color.
SLABS = {"walnut": (WALNUT, (78, 50, 38)), "stone": (STONE, (132, 134, 138)), "plate": (IRON, (76, 58, 52)), "cherry": (CHERRY, (118, 58, 28))}
CUT_FROM = {"149_1": "stone", "149_2": "plate", "149_3": "cherry"}


def face(page):
    """The skin of one sign's face."""
    stuff, color = SLABS[CUT_FROM.get(page, "walnut")]
    return carved(page, stuff, LAYERS[page], color, tiling=False, bright=1.1)


SKINS = {page: partial(face, page) for page in LAYERS}
