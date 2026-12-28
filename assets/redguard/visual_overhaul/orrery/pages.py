"""The orrery's plates: what each page draws, as raised rims, sunk panels, slots, domes and engraved lines."""
from functools import partial

import numpy as np

from building import Fitting
from compose import Cut, Piece
from overhaul_build import source_image
from relief import Layer, box, carved, every, less, oval, polygon, rim, stroke
from scans import Stuff

GOLD = Stuff("Metal017", relief=1.5, contrast=.85, gloss=.5, hue=.3)
COPPER = Stuff("Metal017", size=.7, relief=1.2, contrast=.6, gloss=.45, hue=.15)
DARK, SHADOW, RED = (54, 34, 18), (32, 21, 13), (82, 40, 34)


# ---------------------------------------------------------------------------
# Kinds of layer
# ---------------------------------------------------------------------------

def plate(height, *shapes, color=None, dome=0.0, stuff=GOLD):
    """Plates riveted on, `height` units high, in the page's own color unless given one."""
    return Layer(every(*shapes), height, stuff, color, dome=dome, wear=.35)


def sunk(height, *shapes, color=DARK):
    """Panels and slots set back `height` units, dark with old grime."""
    return Layer(every(*shapes), -height, COPPER, color, lift=9.0, wear=.15)


def lines(*shapes):
    """Lines engraved in the texture alone."""
    return Layer(every(*shapes), -.1, COPPER, DARK, lift=6.0, flat=True, wear=.1)


def frames(wide, *boxes):
    """The outlines of rectangles, as thin lines."""
    return [rim(box(*one), wide) for one in boxes]


def eye(x, y, outer, high):
    """The seat of a blade's great round boss: a stepped ring in a dark socket."""
    return [plate(.35 * high, rim(oval(x, y, outer), .16 * outer), color=(92, 64, 36)),
            sunk(.2 * high, oval(x, y, outer), color=SHADOW)]


# ---------------------------------------------------------------------------
# The arms' profiles
# ---------------------------------------------------------------------------

#: 240_0 and 240_2, the two faces of the great blade.
BLADE_FRONT = (
    *eye(58, 38, 23, 15.0),
    plate(5, *(oval(x, y, r) for x, y, r in ((177, 23, 4.5), (94, 64, 4), (88, 80, 4.5), (109, 104, 4), (124, 158, 3.6), (175, 164, 4.5), (152, 152, 3.6))), dome=10.0),
    sunk(5, polygon((112, 24), (131, 22), (135, 28), (124, 43), (111, 43))), plate(3, stroke(3.2, (104, 47), (125, 47), (141, 32), (190, 32))),
    plate(3.5, polygon((103, 141), (117, 134), (121, 140), (110, 148)), polygon((111, 152), (117, 150), (119, 158), (112, 160)), color=(74, 48, 28)),
    plate(2.5, *(box(*one) for one in ((66, 69, 80, 76), (66, 79, 80, 83), (39, 78, 48, 88), (75, 90, 84, 98), (86, 19, 94, 26)))),
    lines(rim(oval(58, 38, 29), 1.0), rim(oval(58, 38, 35), 1.0), stroke(1.2, (111, 15), (155, 15), (155, 21)), stroke(1.2, (132, 20), (152, 20)), stroke(1.2, (148, 4), (148, 30)),
          stroke(1.4, (146, 9), (160, 6), (170, 9), (180, 16), (182, 26)), stroke(1.2, (160, 14), (166, 24), (174, 28)), stroke(1.0, (186, 11), (186, 31)), stroke(1.0, (190, 11), (190, 31)),
          *(rim(oval(208, 22, r), 1.0) for r in (6, 11, 16)), *(stroke(1.1, (12 + 2 * i, 68 + 9 * i), (30 + 6 * i, 82 + 7 * i), (46 + 5 * i, 98 + 4 * i)) for i in range(5)),
          *(stroke(1.1, (71 + 5 * i, 122 - i), (74 + 4 * i, 106 - i), (80 + 2 * i, 100 - i)) for i in range(4)), stroke(1.0, (6, 140), (30, 112)), stroke(1.0, (8, 148), (34, 117)),
          stroke(1.0, (50, 70), (100, 60)), *(stroke(1.0, (138 + 7 * i, 160), (141 + 7 * i, 168)) for i in range(4))))
BLADE_BACK = (
    *eye(198, 38, 23, 15.0),
    plate(5, oval(176, 76, 6.5), *(oval(x, y, r) for x, y, r in ((132, 158, 3.6), (81, 164, 4.5), (104, 152, 3.6))), dome=10.0),
    plate(4, less(oval(203, 100, 22, 21), box(170, 86, 240, 92)), dome=12.0, color=(148, 86, 26)), sunk(3, box(172, 86.5, 228, 91.5), color=SHADOW),
    sunk(3.5, *(box(*one) for one in ((123, 4, 135, 14), (139, 4, 150, 14), (125, 25, 138, 38), (141, 25, 151, 38), (136, 41, 150, 48), (207, 72, 224, 77), (171, 95, 178, 110))), color=(84, 46, 18)),
    plate(3, box(232, 95, 241, 109), box(232, 112, 241, 128), dome=6.0), plate(3.5, polygon((139, 134), (153, 141), (147, 148), (137, 141)), color=(74, 48, 28)),
    plate(3, stroke(2.6, (121, 2), (121, 41), (133, 50), (146, 50), (158, 61), (164, 70), (164, 90), (150, 102))), plate(3, stroke(2.4, (153, 6), (153, 27), (160, 44), (174, 60), (190, 70), (220, 71), (235, 64))),
    sunk(3, polygon((148, 106), (163, 93), (165, 111), (150, 111))), lines(rim(oval(198, 38, 29), 1.0), stroke(1.2, (48, 10), (48, 32)), stroke(1.2, (167, 56), (167, 118)), stroke(1.2, (229, 72), (229, 126)),
    *frames(1.0, (74, 10, 86, 17), (102, 8, 118, 15), (60, 18, 72, 26), (113, 20, 119, 28)), stroke(1.0, (10, 30), (24, 20), (32, 30)), stroke(1.0, (248, 80), (249, 150))))
#: 240_3, the jointed arm.
JOINT = (
    sunk(2.2, polygon((6, 30), (39, 38), (34, 46), (33, 57), (37, 59), (37, 71), (6, 50)), polygon((47, 46), (53, 41), (71, 40), (75, 43), (69, 51), (60, 52)), polygon((86, 28), (107, 11), (107, 26), (91, 34)),
         polygon((60, 71), (73, 68), (76, 73), (62, 77)), polygon((67, 82), (80, 78), (86, 88), (74, 89)), polygon((72, 104), (86, 102), (83, 113), (66, 133), (55, 128)),
         polygon((51, 141), (61, 144), (49, 158), (41, 155)), polygon((38, 159), (47, 162), (44, 168), (34, 164))),
    sunk(2.2, *(stroke(2.6, (37 + 1.7 * i, 180 + 5.2 * i), (44 + 1.4 * i, 177 + 5.2 * i)) for i in range(6)), color=SHADOW), plate(1.0, *(box(31, y, 53, y + 3) for y in (213, 220, 227, 234, 241))),
    sunk(1.8, polygon((15, 197), (30, 193), (50, 212), (60, 249), (29, 249)), color=(58, 40, 24)), plate(1.2, rim(oval(61, 46, 21, 13), 2.0)),
    lines(stroke(1.2, (66, 100), (20, 178)), stroke(1.2, (59, 100), (13, 183)), stroke(1.2, (41, 58), (69, 96)), stroke(1.2, (47, 56), (75, 94)), stroke(1.2, (10, 60), (62, 96))))
#: 240_4, the winged brackets: dark red enamel, a ball in a ring, and the toothed fan at the foot.
FIELD = polygon((12, 5), (68, 29), (57, 48), (79, 82), (80, 98), (105, 128), (103, 155), (93, 155), (89, 132), (36, 95), (14, 94), (14, 74), (30, 60), (29, 37))
WING = (
    plate(5, rim(oval(47, 73, 17.5), 3.6)),
    plate(1.6, rim(FIELD, 2.2)), sunk(2.5, FIELD, color=RED), sunk(2.5, polygon((52, 124), (70, 139), (77, 152), (44, 166), (60, 143)), color=(112, 76, 40)),
    plate(3, stroke(2.6, (38, 181), (50, 173), (69, 170), (82, 172), (92, 177))), sunk(2.5, polygon((108, 132), (115, 128), (112, 156), (108, 160)), color=SHADOW),
    plate(3, *(stroke(2.4, (x, 125), (x + 1, 145)) for x in (119, 124, 129, 134)), oval(69, 191, 5)), plate(2, *(stroke(1.6, (1 + 3 * i, 96), (4 + 2.6 * i, 80 - 1.5 * i)) for i in range(4))),
    lines(*(stroke(1.1, (69, 190), (69 + 24 * np.sin(a), 190 - 17 * np.cos(a))) for a in np.radians((-62, -30, 0, 30, 62))), stroke(1.1, (30, 99), (86, 138), (88, 158), (104, 158)), stroke(1.1, (20, 169), (70, 160), (94, 172))))
#: 240_8, the claw over the dome.
CLAW = (
    sunk(5, box(83.5, 27, 90.5, 35), color=SHADOW), plate(2, rim(polygon((80, 20), (88, 16), (96, 22), (97, 34), (91, 42), (82, 42), (77, 34)), 3.0)),
    sunk(2.5, polygon((80, 20), (88, 16), (96, 22), (97, 34), (91, 42), (82, 42), (77, 34)), color=(88, 48, 24)),
    plate(-1, *(stroke(2.2, (117 + 4 * i, 38 + 7 * i), (133 + 3 * i, 32 + 7 * i)) for i in range(3))),
    sunk(3, polygon((28, 48), (38, 36), (52, 36), (57, 56), (36, 60)), polygon((114, 39), (121, 32), (135, 32), (141, 44), (134, 56), (124, 55)), polygon((154, 48), (166, 58), (156, 67), (146, 66)),
         polygon((154, 76), (172, 69), (180, 90)), polygon((142, 85), (149, 88), (170, 107), (165, 110), (142, 92))),
    plate(2, rim(box(159, 126, 179, 144), 2.0)), sunk(4, *(box(x, 128, x + 2.8, 142) for x in (161, 165.4, 169.8, 174.2)), color=SHADOW),
    sunk(3.5, polygon((3, 144), (23, 147), (33, 160), (33, 176), (3, 158)), polygon((38, 161), (72, 197), (56, 207), (37, 180))),
    plate(5, *(stroke(5, one, two) for one, two in (((30, 139), (104, 207)), ((42, 131), (106, 194)))), dome=10.0),
    plate(3.5, *(stroke(4, one, two) for one, two in (((54, 126), (104, 172)), ((64, 124), (101, 158)))), dome=8.0),
    plate(2.5, polygon((99, 101), (109, 101), (109, 130), (94, 122))),
    plate(2, *frames(1.8, (74, 238, 80, 250), (94, 238, 104, 250)), rim(polygon((62, 222), (70, 211), (78, 231), (69, 231)), 1.8)),
    plate(2, stroke(2.6, (70, 60), (102, 72), (88, 119)), stroke(2.6, (134, 100), (153, 122), (159, 150), (138, 190))),
    lines(stroke(1.2, (133, 60), (140, 74), (130, 96)), stroke(1.2, (138, 62), (146, 78)), stroke(1.0, (20, 60), (30, 66), (70, 58)),
          stroke(1.0, (140, 78), (184, 96)), stroke(1.0, (142, 70), (170, 48))))

# ---------------------------------------------------------------------------
# Panels
# ---------------------------------------------------------------------------

PANELS = {
    "243_0": (sunk(9, *(box(11 + 15.6 * i, 52, 18 + 15.6 * i, 116) for i in range(7)), color=SHADOW), plate(3, rim(box(3, 40, 125, 124), 5.0)),
              plate(5, box(-9, 17, 137, 30), color=(110, 58, 38), dome=16.0), sunk(3, box(-9, 13, 137, 34), color=SHADOW)),
    "243_1": (sunk(7, *(box(x, 10.5 + 27.4 * i, x + 4, 26.5 + 27.4 * i) for i in range(4) for x in (22, 28, 34)), color=SHADOW),
              plate(3, box(19, -9, 41, 137)), sunk(5, box(13, -9, 47, 137), color=SHADOW)),
    "243_2": (plate(1.2, *(box(x, y, x + 2.4, y + 3.4) for x in (54, 57.6, 61.2) for y in (7.4, 19.4)),
                    *(box(x, 14, x + 2.2, 19) for x in (27, 31, 35, 39)), oval(17, 16.5, 5), dome=5.0),
              sunk(3, box(8, 7, 46, 26), box(53, 7, 116, 11.5), box(53, 19, 116, 23.5), color=SHADOW),
              plate(2.4, box(-9, -9, 5.5, 41), box(118, -9, 137, 41), color=RED, dome=8.0)),
    "243_3": (plate(2.6, box(-19, -9, 18, 25), box(110, -9, 147, 25), dome=6.0), sunk(1.0, box(18, -9, 110, 25), color=RED)),
    "243_4": (sunk(5, *(box(15, y, 46, y + 3.8) for y in (6, 13.6, 21.6)), color=SHADOW), plate(3, rim(box(8, 1, 56, 31), 3.6))),
    "243_5": (sunk(3, polygon((22, 21), (30, 14), (50, 13), (51, 19), (44, 28), (30, 28)), polygon((35, 45), (50, 42), (49, 48), (38, 51)), color=(96, 62, 28)),
              plate(3, rim(box(5, 3, 58, 61), 5.0)), plate(1.5, stroke(3.4, (30, 57), (14, 27), (20, 13), (34, 9)))),
    "243_6": (sunk(4, *(box(*one) for one in ((44, 34, 65, 43), (74, 8, 80, 14), (109, 12, 118, 18), (109, 21, 118, 27), (104, 43, 113, 58), (10, 8, 20, 27))),
                   color=SHADOW), plate(1.6, *frames(2.6, (5, 3, 95, 59), (97, 3, 123, 59))),
              lines(stroke(1.2, (23, 6), (35, 20), (90, 20)), stroke(1.2, (28, 6), (37, 15), (68, 15), (68, 9), (90, 9)),
                    rim(box(27, 30, 73, 47, 8), 1.2), *frames(1.1, (30, 25, 90, 55), (9, 30, 20, 38), (9, 41, 20, 54), (104, 31, 119, 40)),
                    *(stroke(1.1, (x, 38), (x, 46)) for x in (32, 36, 40)), *(stroke(1.1, (x, 6), (x, 56)) for x in (100, 103)),
                    *(stroke(1.1, (x, 44), (x, 56)) for x in (116, 119)))),
    "243_7": (sunk(3, *(box(*one) for one in ((7, 7, 18, 31), (8, 42, 17, 59), (40, 7, 55, 12), (40, 18, 55, 23), (42, 35, 52, 50))), color=(62, 32, 26)),
              plate(2, *frames(2.4, (4, 4, 21, 34), (5, 39, 20, 62), (37, 32, 55, 53))),
              plate(1.6, *(box(26, y, 37, y + 7) for y in (6, 19, 33, 46)), dome=6.0)),
    "243_8": (plate(1.4, box(-9, 4.5, 73, 11.5), dome=5.0), plate(2.2, box(-12, -9, 11, 25), box(51, -9, 75, 25), color=(122, 84, 36))),
    "244_0": (),
    "246_0": (sunk(3, box(-9, 81, 137, 84), box(-9, 88, 137, 92), color=SHADOW), plate(3, box(-9, 74, 137, 98), dome=4.0)),
    "245_1": (plate(2.5, *frames(2.4, (59, 10, 74, 26), (77, 10, 92, 26), (95, 10, 110, 26), (55, 33, 121, 52), (8, 8, 42, 56))),
              sunk(4, *(box(*one) for one in ((61, 40, 96, 45), (11, 11, 16, 54), (22, 11, 28, 54), (36, 11, 40, 54), (60, 11, 109, 25))), color=SHADOW),
              plate(1.8, box(114, 35, 120, 50), color=(190, 130, 40))),
    "245_2": (sunk(4, box(11, 12, 30, 55), box(45, 11, 51, 54), color=SHADOW), plate(2.5, rim(box(7, 6, 58, 59), 3.4)), plate(2, box(34, 9, 42, 56), dome=6.0)),
    "245_3": (plate(-1.5, *(box(x, 9, x + 2.6, 58) for x in (9, 15, 21, 27))), sunk(4, box(5, 8, 32, 59), box(42, 9, 51, 16), box(42, 25, 51, 50), color=SHADOW),
              plate(2, rim(box(38, 5, 55, 54), 2.8), box(33.5, -9, 37, 73))),
    "245_4": (sunk(1, oval(30, 31, 17.5), color=SHADOW), plate(3.5, rim(oval(30, 31, 22), 4.6), color=(176, 116, 40), dome=5.0)),
    "245_6": (sunk(4, box(10, 49, 21, 118), color=SHADOW), plate(2, rim(box(3, 41, 28, 123), 4.0)),
              sunk(1.8, box(-9, 12, 41, 14.5), box(-9, 31, 41, 34), color=SHADOW), plate(1.5, box(-9, 16, 41, 29), dome=8.0))}
LAYERS = {"240_0": BLADE_FRONT, "240_2": BLADE_BACK, "240_3": JOINT, "240_4": WING, "240_8": CLAW} | PANELS


def bars(left, top, right, bottom, wide):
    """The four bars of a rectangle, `wide` across, inside the given box."""
    return (Piece(left, top, right, top + wide), Piece(left, bottom - wide, right, bottom), Piece(left, top + wide, left + wide, bottom - wide),
            Piece(right - wide, top + wide, right, bottom - wide))


#: Pages of straight slots and frames, whose model is cut exactly; their layers only paint them.
FITTINGS = {
    "243_0": Fitting(0.0, ((bars(3, 40, 125, 124, 5), 3.0),), holes=((tuple(Piece(11 + 15.6 * i, 52, 18 + 15.6 * i, 116) for i in range(7)), 9.0),)),
    "243_1": Fitting(0.0, holes=((tuple(Piece(x, 10.5 + 27.4 * i, x + 4, 26.5 + 27.4 * i) for i in range(4) for x in (22, 28, 34)), 7.0),
                                 ((Piece(13, -1, 19, 129), Piece(41, -1, 47, 129)), 5.0))),
    "243_4": Fitting(0.0, ((bars(8, 1, 56, 31, 3.6), 3.0),), holes=((tuple(Piece(15, y, 46, y + 3.8) for y in (6, 13.6, 21.6)), 5.0),)),
    "243_5": Fitting(0.0, ((bars(5, 3, 58, 61, 5), 3.0),), holes=(((Cut(((22, 21), (30, 14), (50, 13), (51, 19), (44, 28), (30, 28))),
                                                                  Cut(((35, 45), (50, 42), (49, 48), (38, 51)))), 3.0),)),
    "243_8": Fitting(0.0, (((Piece(11, 4.5, 51, 11.5),), 1.4), ((Piece(-1, -1, 11, 17), Piece(51, -1, 65, 17)), 2.2))),
    "245_6": Fitting(0.0, ((bars(3, 41, 28, 123, 4), 2.0),), holes=(((Piece(10, 49, 21, 118),), 4.0),))}
#: Round domes standing on a page, as (skin, (x, y, half width, half height, rise)).
DOMES = {"240_0": ("amber", ((58, 38, 15, 15, 34),)), "240_2": ("amber", ((198, 38, 15, 15, 34),)), "240_4": ("amber", ((47, 73, 13, 13, 16),)),
         "245_1": ("lens", tuple((x, 18, 4.4, 4.4, 5) for x in (66.5, 84.5, 102.5))), "245_4": ("lens", ((30, 31, 17, 17, 10),))}
#: The arms' profiles: the color of their plate, and how bright they are beside the source's page with its backdrop.
PROFILES = {"240_0": ((160, 112, 46), 1.6), "240_2": ((150, 102, 44), 1.45), "240_3": ((138, 94, 46), 1.05), "240_4": ((186, 130, 42), 1.05), "240_8": ((168, 118, 42), 1.0)}


def painted(page):
    """The skin of `page`: its layers over gold plate, small pages drawn finer.

    The profiles do not repeat, and take one color, for the source paints its backdrop right up to their outlines.
    """
    if page in PROFILES:
        color, bright = PROFILES[page]
        return carved(page, GOLD, LAYERS[page], color, form=.7, bright=bright, tiling=False)
    return carved(page, GOLD, LAYERS[page], scale=8 if min(source_image(page).size) > 32 else 16, blur=4.0,
                  form=.35 if page in ("244_0", "246_0") else .3)


SKINS = {page: partial(painted, page) for page in LAYERS}
