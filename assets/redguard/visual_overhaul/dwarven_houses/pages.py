"""The dwarven ruins' outside pages: coursed green stone, carved casings and domes, rune friezes, and the stone doors."""
from functools import partial

from building import Fitting
from compose import Piece
from dwarven_bridge.pages import CARVED, CARVING, DIM, GRAY, HOW, JADE, PALE, ROUGH, STONE, raised, LAYERS as BRIDGE
from observatory.plates import SKINS as BRONZE
from relief import Layer, box, carved, every, less, mirrored, polygon, rim, stroke, traced, within
from scans import surface

NIGHT = (22, 27, 27)


def grooved(depth, *stones, color=NIGHT):
    """The joints left between `stones`, cut `depth` units into a wall that is a page wide."""
    return Layer(less(box(-40, -40, 296, 296), *stones), -depth, STONE, color, lift=12.0, wear=.0)


def hollows(page, depth, level, *areas):
    """What `page` paints dark inside the boxes `areas`, cut in `depth` units."""
    return Layer(traced(page, (18, 22, 24), (118, 124, 142), level, *areas), -depth, STONE, NIGHT, lift=12.0, wear=.0)


def runes(page, *areas):
    """The pale runes of a frieze, standing off its dark ground."""
    return raised(traced(page, (196, 186, 178), (62, 46, 40), .42, *areas), 4, (150, 142, 132), flat=True)


#: 22_0, the coursed wall: a row of framed squares, a row of blocks, a belt, and the plain stone under it.
COURSES = (grooved(9, box(-40, -40, 296, 6), *(shape for middle in (36, 121, 206) for shape in (less(box(middle - 24, 16, middle + 24, 52, 3), box(middle - 13, 24, middle + 13, 44)), box(middle - 7, 29, middle + 7, 40))),
                   box(-40, 54, 296, 62, 2), *(box(left, 72, right, 115, 5) for left, right in ((-60, 57), (67, 130), (140, 188), (198, 316))), box(-40, 125, 296, 151, 3), box(-40, 158, 296, 300, 3)),)
DOOR = polygon((13, 223), (4, 112), (16, 28), (34, 2), (166, 2), (184, 28), (197, 112), (187, 223))
LEAF = polygon((2, 187), (2, 32), (22, 6), (48, 0), (76, 6), (94, 32), (94, 187))
#: The rune door's six signs and the two eyes of its foot panel, and the ribs of the piers' spreading heads.
SIGNS = every(*(stroke(3.0, *line) for line in (((22, 53), (42, 53), (45, 62), (36, 76)), ((24, 63), (39, 60)), ((82, 38), (74, 48), (58, 50), (57, 60), (65, 72)), ((22, 89), (42, 89), (41, 108), (30, 126), (22, 118), (22, 89)),
                                               ((59, 90), (68, 100), (80, 93)), ((68, 100), (80, 110), (64, 122), (81, 128)), ((48, 136), (33, 146), (24, 172), (34, 160)), ((40, 150), (42, 172)),
                                               ((80, 146), (62, 146), (64, 160), (86, 164)), ((66, 170), (88, 168), (96, 174)))))
EYES = every(*(shape for x in (43, 85) for shape in (rim(polygon((x, 205), (x + 13, 220), (x, 235), (x - 13, 220)), 3), polygon((x, 214), (x + 5, 220), (x, 226), (x - 5, 220)))),
             *(stroke(2.6, (x, 200), (x + side * 9, 220), (x, 240)) for x, side in ((14, 1), (64, 1), (64, -1), (114, -1))))
#: The six signs cut in the paneled door, and the fan and sagging band over them.
CUTS = every(*(stroke(3.4, *line) for line in (((14, 44), (14, 62), (28, 82)), ((12, 132), (12, 100), (38, 100), (38, 118), (26, 132)), ((15, 180), (15, 147), (38, 147), (32, 180)),
                                              ((60, 66), (60, 53), (86, 53), (86, 72), (72, 86)), ((63, 132), (63, 102), (87, 102), (80, 132)), ((61, 180), (61, 150), (84, 163), (72, 180)))))
FAN = every(stroke(4, (7, 33), (30, 40), (48, 44), (67, 40), (90, 33)), stroke(3, (48, 9), (18, 33)), stroke(3, (48, 9), (78, 33)))
RIBS = every(stroke(5, (-9, 2.5), (189, 2.5)), mirrored(every(stroke(5, (68, 4), (42, 38)), stroke(6, (-4, 31), (30, 37), (48, 50), (62, 75), (67, 110)), stroke(4, (82, 40), (90, 62))), 90),
             stroke(4, (82, 40), (98, 40)), stroke(4, (90, 62), (90, 110)))
LAYERS = {
    "287_0": (raised(SIGNS, 5, GRAY), raised(box(98, 97, 134, 158, 1), 6, (124, 126, 128)), raised(every(rim(box(3, 192, 125, 247), 3.5), EYES), 5, GRAY), raised(box(-9, 186, 137, 191), 6, GRAY),
              Layer(within(box(9, 24, 119, 184), less(box(-9, -9, 137, 270), box(92, 91, 140, 164))), -1.6, STONE, (62, 68, 74), lift=9.0, wear=.0)),
    "225_3": (raised(RIBS, 7, JADE, STONE),),
    "22_0": COURSES, "23_0": (raised(rim(box(3, 5, 253, 251), 14), 6, DIM, STONE),), "23_1": (raised(rim(box(1, 1, 63, 127), 6), 8, JADE, STONE), raised(box(8, 33, 57, 40, 1), 5, JADE, STONE)),
    "23_2": BRIDGE["23_2"], "23_3": (raised(box(24, -2, 33, 66), 7, JADE, STONE),), "23_4": BRIDGE["23_4"], "231_0": BRIDGE["231_0"], "25_0": BRIDGE["25_0"],
    "24_0": (raised(box(-2, 32, 126, 38), 5, DIM, STONE),), "24_1": (raised(rim(polygon((8, 24), (102, 24), (98, 106), (10, 106)), 5), 7, JADE, STONE), Layer(box(-2, 13, 110, 21), -5, STONE, NIGHT)),
    "24_2": (raised(box(-2, 68, 110, 74), 6, DIM, STONE), raised(box(-2, 30, 110, 35), 6, DIM, STONE)), "24_3": (raised(box(-2, 60, 74, 65), 5, DIM, STONE),),
    "24_4": (Layer(box(11, 21, 53, 228), -6, ROUGH, (48, 50, 58), lift=12.0),), "24_5": (),
    "25_1": (raised(rim(box(3, 3, 253, 61), 4), 5, (120, 104, 94)), runes("25_1", (12, 8, 246, 54))), "26_1": (raised(every(box(-9, 2, 265, 6), box(-9, 55, 265, 60)), 5, (120, 108, 98)), runes("26_1", (10, 14, 246, 48))),
    "25_2": (Layer(every(box(-9, 7, 265, 9.5), box(-9, 32, 265, 34)), -3, ROUGH, (56, 54, 50)),),
    "27_0": (raised(every(rim(LEAF, 6), box(44, 42, 53, 187)), 5, GRAY), raised(FAN, 4, GRAY), Layer(CUTS, -4, STONE, NIGHT, lift=10.0, wear=.0)), "27_1": (raised(rim(polygon((3, 2), (81, 2), (68, 54), (16, 54)), 5), 5, PALE), hollows("27_1", 4, .5, (20, 8, 66, 48))),
    "27_2": (raised(rim(DOOR, 6), 7, PALE), raised(every(rim(box(82, 26, 117, 94), 4), rim(box(82, 150, 117, 218), 4), box(68, 30, 80, 216, 1), box(119, 30, 131, 216, 1)), 5, (112, 114, 120)),
             Layer(within(hollows("27_2", 4, .5, (18, 28, 66, 216), (133, 28, 182, 216), (84, 96, 115, 148)).shape, DOOR), -5, STONE, NIGHT, lift=12.0, wear=.0)),
    "231_1": (), "231_3": (), "231_5": (), "283_5": (), "283_6": (), "230_0": (), "20_1": (), "20_4": (), "20_5": ()}


def bars(left, top, right, bottom, wide):
    """The four bars of a square frame."""
    return (Piece(left, top, right, top + wide), Piece(left, bottom - wide, right, bottom), Piece(left, top + wide, left + wide, bottom - wide), Piece(right - wide, top + wide, right, bottom - wide))


#: The joints of 22_0: those that run the page's width, those between its blocks and squares, and the ring in each square.
JOINTS = (*(Piece(-1, top, 257, bottom) for top, bottom in ((6, 16), (62, 72), (115, 125), (151, 158))), *(Piece(left, 72, right, 115) for left, right in ((57, 67), (130, 140), (188, 198))),
          *(Piece(left, 16, right, 52) for left, right in ((-1, 12), (60, 97), (145, 182), (230, 257))), *(bar for middle in (36, 121, 206) for bar in bars(middle - 13, 24, middle + 13, 45, 5.5)))
#: What is cut exactly: the coursed wall, and the stepped squares with their frame and stud.
FITTINGS = {"22_0": Fitting(0.0, holes=((JOINTS, 9.0),)), "231_1": Fitting(0.0, ((bars(8, 6, 120, 122, 24), 9.0), ((Piece(44, 48, 92, 92),), 9.0))), "231_3": Fitting(0.0, ((bars(3, 3, 61, 61, 12), 8.0), ((Piece(28, 28, 37, 38),), 5.0))),
            "231_5": Fitting(0.0, ((bars(3, 3, 61, 61, 11), 5.0), ((Piece(23, 23, 41, 45),), 5.0)))}
#: The pages whose carving is too fine to build: the source's own drawing, kept as low relief.
SCROLLED = ("225_3", "287_0", "23_1", "23_2", "23_3", "23_4", "24_0", "24_1", "24_2", "24_3", "27_0", "27_1", "27_2")


def drawn(stem):
    """A carved page, looked up here so a worker can paint it."""
    if stem in HOW:
        return carved(stem, ROUGH, LAYERS[stem], **HOW[stem])
    if stem in SCROLLED:
        return carved(stem, CARVED if stem.startswith("27") else STONE, LAYERS[stem], **CARVING)
    return carved(stem, STONE if stem in ("22_0", "23_0") else ROUGH, LAYERS[stem], blur=2.2, form=1.0, bright=1.1)


SKINS = {page: partial(drawn, page) for page in LAYERS if page[:3] not in ("20_", "230", "231", "283")} | {page: BRONZE[page] for page in ("20_1", "20_4", "20_5")} | {"231_0": partial(drawn, "231_0")} | {
    page: partial(surface, page, ROUGH, blur=1.4, form=1.2) for page in ("230_0", "231_1", "231_3", "231_5", "283_5", "283_6")}
