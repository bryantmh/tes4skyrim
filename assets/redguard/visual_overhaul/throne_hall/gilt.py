"""The gilding of the throne hall's dais: key patterns engraved in gold, and gold flames over dark wood and red enamel."""
from functools import partial

import numpy as np

from relief import Layer, box, carved, every, oval, polygon, rim, stroke, traced
from scans import Stuff

GOLD = Stuff("Metal023", .9, relief=.5, contrast=.3, gloss=.7, hue=.1)
WOOD = Stuff("Wood067", .8, relief=2.6, contrast=1.1, gloss=.25, hue=.2)
PLANKS = Stuff("Wood067", .8, relief=2.6, contrast=1.1, gloss=.25, hue=.2, turn=90.0)
ENAMEL = Stuff("Concrete034", .5, relief=.5, contrast=.5, gloss=.8, hue=.2)
SHELL = Stuff("Metal023", .5, relief=.8, contrast=.6, gloss=.7, hue=.1)
BRIGHT, WARM, DEEP, DARK, RED = (206, 150, 44), (176, 110, 36), (118, 72, 26), (44, 20, 14), (140, 18, 12)
#: The engraved lines of each small page, as corners of open or closed paths.
LINES = {
    "118_5": (((1.5, 1.5), (14.5, 1.5), (14.5, 30.5), (1.5, 30.5), (1.5, 1.5)), ((12.5, 4.5), (3.5, 4.5), (3.5, 30)), ((4, 6.5), (12.5, 6.5), (12.5, 30)), ((6.5, 9.5), (6.5, 27)), ((8.5, 9.5), (8.5, 30)), ((5, 9.5), (12, 9.5)),
              ((17.5, 1.5), (30.5, 1.5), (30.5, 30.5), (17.5, 30.5), (17.5, 1.5)), ((19.5, 6.5), (28.5, 6.5), (28.5, 23.5), (19.5, 23.5), (19.5, 6.5)), ((17.5, 27), (25, 27), (25, 23.5))),
    "118_6": (((21.5, 3.5), (28, 3.5)), ((21.5, 3.5), (21.5, 10), (28, 10)), ((25, 5), (25, 8)), ((28.8, 3), (28.8, 28.5), (44.3, 28.5), (44.3, 9), (33, 9)), ((31.5, 3.5), (31.5, 6.4), (43, 6.4)), ((34, 4.5), (43, 4.5)),
              ((31.5, 15.5), (31.5, 12.5), (41, 12.5), (41, 15.5), (31.5, 15.5)), ((31.5, 26.5), (31.5, 17.6), (34.5, 17.6), (34.5, 25)), ((37.5, 21), (37.5, 17.6), (40.5, 17.6), (40.5, 21)), ((37.5, 26.5), (37.5, 23), (40.5, 23), (40.5, 26.5)),
              ((47.5, 3.5), (47.5, 27.5), (60.5, 27.5), (60.5, 3.5)), ((49.5, 3.5), (49.5, 11.5), (58.5, 11.5), (58.5, 3.5)), ((52, 6.5), (56.5, 6.5)), ((48, 14), (58.5, 14)), ((49.5, 16), (58.5, 16), (58.5, 20.5), (52, 20.5), (52, 18.5), (56, 18.5)), ((49.5, 23), (58.5, 23)), ((52, 25.3), (58, 25.3))),
    "118_8": (((1.5, 0), (1.5, 32)), ((3.6, 0), (3.6, 32)), ((3.6, 15.5), (32, 15.5)), ((3.6, 17.4), (32, 17.4)), ((6.5, 32), (6.5, 19.5), (21.5, 19.5)), ((7, 21.4), (21.5, 21.4)), ((21.5, 17.4), (21.5, 31.5)), ((21.5, 19.5), (31, 29)), ((3.6, 31.4), (32, 31.4)),
              ((14, 12), (25, 1)), ((16.5, 14), (29, 1.5)), ((19, 15), (31, 3)), ((14, 27.5), (19, 22.5)), ((7, 27.5), (11.5, 23), (17.5, 29)), ((31.3, 0), (31.3, 32)))}
#: The gold lozenges and triangle round the scarab, and the gems in them.
MOUNTS = (((6.5, 23), (6.5, 20.5), (22, 5), (31, 5), (31, 8.5), (16.5, 23)), ((34.5, 4.5), (45, 4.5), (45, 21.5), (41, 21.5), (34.5, 14)), ((83.5, 8), (88, 5.5), (97.5, 5.5), (101, 13), (91, 24), (86, 24), (83.5, 20)), ((112, 12.5), (121, 22.5), (102.5, 22.5)))
GEMS = (((15, 17.5), (22.5, 9.5), (26, 9), (25, 12.5), (18.5, 18.5)), ((37, 8), (42, 8), (42, 16), (38, 14)), tuple((90 + 3.6 * np.cos(t), 14.6 + 3.6 * np.sin(t)) for t in np.linspace(0, 6.28, 13)[:-1]), ((111, 15.5), (113.5, 19), (109, 19)))


#: The key pattern on the chair's sides, in the part of the page that the chair shows.
CHAIR = (((40, 48), (36, 38), (46, 26), (62, 12), (87, 4), (123, 4), (122, 60), (116, 82), (104, 102), (88, 124), (58, 124), (58, 100)), ((62, 15), (82, 15), (82, 30), (58, 30), (58, 26), (78, 26)), ((87, 4), (87, 39), (101, 39), (101, 4)), ((101, 25), (123, 25)),
         ((123, 29), (104, 29), (104, 36), (123, 36)), ((49, 30), (88, 30), (88, 57), (49, 57), (49, 30)), ((36, 40), (49, 40)), ((52, 61), (94, 61), (94, 40)), ((58, 65), (86, 65), (86, 71), (62, 71)), ((62, 68), (83, 68)), ((89, 64), (96, 64), (96, 81), (89, 81), (89, 64)),
         *(((97 + 3 * i, 100 - 4 * i), (97 + 3 * i, 40 + 3 * i), (122, 40 + 3 * i)) for i in range(6)), ((62, 102), (82, 83), (94, 83), (94, 98)), ((66, 102), (83, 86), (91, 86), (91, 92)), ((5, 86), (60, 75)), ((5, 94), (57, 94)), ((8, 91), (54, 91)), *(((x, 91), (x, 86.5 - x / 6)) for x in range(8, 54, 5)))


def engraved(page, wide=.7):
    """A gold page with its key pattern cut in."""
    lines = every(*(stroke(wide, *path) for path in LINES[page]))
    color = {"118_5": DEEP, "118_6": WARM, "118_8": BRIGHT}[page]
    return carved(page, GOLD, (Layer(lines, -.5, GOLD, tuple(.34 * c for c in color), lift=5.0, flat=True, wear=0),), color, 32, 6.0)


def flames(page):
    """Gold flames and their frame standing over dark wood, the ground between them red enamel."""
    gold = traced(page, (214, 146, 36), (150, 18, 10), .45, (-2, -2, 130, 130))
    red = traced(page, (170, 20, 10), (44, 24, 16), .42, (-2, 50, 130, 130), (54, 2, 68, 22))
    return carved(page, WOOD, (Layer(every(gold, rim(box(0, 0, 128, 128), 3.6)), 1.6, GOLD, (190, 128, 38), lift=8.0, dome=7.0, wear=.2), Layer(every(polygon(*FOOT[page]), red), .3, ENAMEL, RED, lift=1.0, flat=True, wear=0)), (52, 26, 18), 16, 5.0)


FOOT = {"118_1": ((4, 84), (20, 92), (44, 90), (56, 60), (71, 66), (68, 92), (90, 102), (106, 86), (124, 88), (124, 124), (4, 124)),
        "118_2": ((4, 80), (20, 84), (22, 106), (36, 116), (54, 97), (70, 90), (92, 99), (101, 92), (108, 71), (124, 66), (124, 124), (4, 124))}


def stage():
    """The dais floor: dark boards inside a border of engraved gold, and the lozenge in its corner."""
    turn = np.linspace(0, np.pi / 2, 25)
    away = lambda r: [(16 + r * np.sin(t), 240 - r * np.cos(t)) for t in turn]
    wood = polygon((16, 240), *away(222))
    gem = polygon((56, 163), (92, 200), (58, 234), (16, 234), (16, 198), (22, 198))
    lines = every(stroke(1.0, *away(226)), stroke(1.0, *away(237)), *(stroke(.9, (16 + 226 * np.sin(t), 240 - 226 * np.cos(t)), (16 + 237 * np.sin(t + .02), 240 - 237 * np.cos(t + .02))) for t in np.linspace(.03, 1.54, 34)),
                  *(stroke(1.0, (x, -4), (x, 260)) for x in (4, 12)), *(stroke(1.0, (-4, y), (260, y)) for y in (243, 253)), *(stroke(.9, (4, y), (12, y)) for y in range(8, 240, 12)), *(stroke(.9, (x, 243), (x + 5, 253)) for x in range(20, 250, 15)),
                  rim(polygon((56, 170), (85, 199), (56, 228), (27, 199)), 1.0), rim(oval(56, 199, 11), 1.0), rim(oval(127, 248, 7), 1.0))
    seams = every(*(stroke(.8, (x, 0), (x, 256)) for x in range(36, 250, 21)))
    return carved("118_4", PLANKS, (Layer(lambda x, y: np.minimum(gem(x, y), lines(x, y)), -.4, GOLD, (70, 40, 14), lift=3.0, flat=True, wear=0), Layer(gem, .6, GOLD, BRIGHT, lift=5.0),
                                    Layer(lambda x, y: np.minimum(wood(x, y), seams(x, y)), -.6, PLANKS, (14, 8, 6), lift=5.0, flat=True, wear=0), Layer(lambda x, y: np.minimum(-wood(x, y), lines(x, y)), -.4, GOLD, (66, 38, 14), lift=3.0, flat=True, wear=0),
                                    Layer(lambda x, y: -wood(x, y), .6, GOLD, (168, 112, 36), lift=5.0)), (54, 27, 18), 8, 6.0)


def panels():
    """Three framed panels, one above another: gold, engraved bronze, and dark wood."""
    fields = (box(4, 4, 28, 46), box(4, 50, 28, 81), box(4, 86, 28, 123))
    lines = every(rim(polygon((6, 6), (22, 6), (22, 17), (6, 17)), .8), rim(polygon((7, 20), (15, 20), (21, 25), (21, 36), (7, 36)), .8), stroke(.8, (7, 41), (27, 41)),
                  *(stroke(.8, (8 + i, 80), (8 + i, 54 + i / 2), (24 - i / 2, 54 + i / 2)) for i in (0, 3, 6, 9)), *(stroke(.8, (x, 62), (x, 80)) for x in (21, 24)))
    return carved("118_7", GOLD, (Layer(lines, -.3, GOLD, (58, 32, 12), lift=3.0, flat=True, wear=0), Layer(fields[0], -1.0, GOLD, WARM, lift=6.0), Layer(fields[1], -1.0, GOLD, DEEP, lift=6.0),
                                  Layer(fields[2], -1.4, WOOD, DARK, lift=7.0)), BRIGHT, 16, 5.0)


def scarab():
    """A silver scarab between gems in gold mounts on dark wood."""
    legs = every(*(stroke(1.1, (64, y), (64 + 7 * side, y - rise), (64 + 13 * side, y + 2 - 2 * rise)) for side in (-1, 1) for y, rise in ((9, 3), (14, 0), (20, -3))))
    wings = every(stroke(.5, (64, 11), (64, 27)), stroke(.6, (59, 10.4), (69, 10.4)))
    body = every(oval(64, 18, 5.4, 10), oval(64, 7, 4.6, 4.4), oval(64, 3, 2.6, 2.4))
    return carved("118_10", GOLD, (Layer(wings, -.2, SHELL, (40, 42, 46), lift=3.0, flat=True, wear=0), Layer(body, 2.2, SHELL, (132, 136, 142), lift=9.0, dome=12.0, wear=0), Layer(legs, 1.0, SHELL, (92, 94, 98), lift=6.0, dome=4.0, wear=0),
                                   Layer(every(*(polygon(*gem) for gem in GEMS)), 1.6, ENAMEL, (128, 14, 14), lift=5.0, dome=8.0, wear=0), Layer(every(*(polygon(*mount) for mount in MOUNTS)), 1.2, GOLD, (214, 158, 52), lift=7.0, dome=4.0),
                                   Layer(every(box(6, 4, 49, 26), box(81, 4, 125, 26)), -1.0, WOOD, DARK, lift=7.0)), (184, 122, 40), 16, 5.0)


def bronze():
    """The chair's worked sides: the source's key pattern cut in warm gold, and its red stone."""
    lines = every(*(stroke(1.1, *path) for path in CHAIR))
    return carved("118_3", GOLD, (Layer(oval(80, 102, 8, 6.6), 1.6, ENAMEL, RED, lift=6.0, dome=10.0, wear=0), Layer(rim(oval(80, 102, 11, 9.4), 2.0), 1.0, GOLD, BRIGHT, lift=6.0, dome=4.0),
                                  Layer(lines, -.4, GOLD, (52, 30, 12), lift=4.0, flat=True, wear=0)), (150, 92, 32), 16, 6.0)


def bar():
    """Plain bright gold."""
    return carved("118_9", GOLD, (), (212, 158, 50), 32, 4.0)


SKINS = {**{page: partial(engraved, page) for page in LINES}, **{page: partial(flames, page) for page in FOOT}, "118_4": stage, "118_7": panels, "118_10": scarab, "118_3": bronze, "118_9": bar}
