"""The crossbow's plates, traced from its pages once for both the mesh and the redrawn textures."""
from dataclasses import dataclass
from functools import partial

import numpy as np

from building import Fitting
from compose import Bar, Cut, Piece, Set, composed, stud
from scans import Stuff

BRONZE = Stuff("Metal007", .6, relief=1.8, contrast=1.1, gloss=.55, hue=.5)
DARK = Stuff("Metal017", .7, relief=1.6, contrast=.8, gloss=.35, hue=.3)


def frame(left, top, right, bottom, wide):
    """The four bars of a rectangle whose outer edge is the given box."""
    return (Piece(left, top, right, top + wide), Piece(left, bottom - wide, right, bottom),
            Piece(left, top + wide, left + wide, bottom - wide), Piece(right - wide, top + wide, right, bottom - wide))


def line(wide, *spots):
    """Bars `wide` across from each of the `spots` to the next, lapping at the corners."""
    out = []
    for (x0, y0), (x1, y1) in zip(spots, spots[1:]):
        x, y = np.array([x1 - x0, y1 - y0]) / np.hypot(x1 - x0, y1 - y0) * wide / 3
        out.append(Bar(x0 - x, y0 - y, x1 + x, y1 + y, wide))
    return tuple(out)


def around(x, y, radius, count, start=0.0, end=2.0):
    """`count` spots on a circle, from `start` to `end` half turns, clockwise on the page."""
    turns = np.linspace(start * np.pi, end * np.pi, count)
    return tuple(zip(x + radius * np.cos(turns), y + radius * np.sin(turns)))


def disc(x, y, radius, sides=16):
    """A round plate."""
    return Cut(around(x, y, radius, sides + 1)[:-1])


def outline(piece):
    """The corners of any piece, clockwise on the page."""
    if isinstance(piece, Cut):
        return piece.corners
    if isinstance(piece, Bar):
        way = np.array([piece.x1 - piece.x0, piece.y1 - piece.y0], float)
        side = np.array([way[1], -way[0]]) / np.linalg.norm(way) * piece.wide / 2
        start, end = np.array([piece.x0, piece.y0]), np.array([piece.x1, piece.y1])
        return tuple(map(tuple, (start + side, end + side, end - side, start - side)))
    left, top, right, bottom = piece.box()
    return (left, top), (right, top), (right, bottom), (left, bottom)


def mirrored(*pieces, middle=60.0):
    """The pieces and their mirror images across an upright line."""
    return pieces + tuple(Cut(tuple((2 * middle - x, y) for x, y in outline(piece)[::-1])) for piece in pieces)


def shifted(x, y, *pieces):
    """The pieces moved on the page."""
    return tuple(Cut(tuple((a + x, b + y) for a, b in outline(piece))) for piece in pieces)


@dataclass(frozen=True)
class Drawn:
    """What a page shows: dark `holes`, `plates` on the metal, `rims` standing highest, `studs` in the holes, cut `lines`."""

    holes: tuple = ()
    plates: tuple = ()
    rims: tuple = ()
    studs: tuple = ()
    lines: tuple = ()
    base: tuple = (150, 98, 32)
    bright: float = 1.0

    def fitting(self, deep=5.0, whole=True):
        """The holes, plates, rims and studs as solid parts, in world units; only holes and rims unless `whole`."""
        parts = ((self.rims, .8 * deep), *(((self.plates, .5 * deep), (self.studs, -.2 * deep, -deep)) if whole else ()))
        return Fitting(parts=tuple(part for part in parts if part[0]), holes=((self.holes, deep),) if self.holes else ())

    def page(self, stem, seed=0):
        """The page's texture: hammered bronze plates and rims, dark metal in the holes."""
        cast = partial(Set, corner=2.0, bevel=7.0, ragged=1.2, gap=0.0, vary=.06, forged=.4)
        sets = [Set(self.holes, DARK, lift=-8.0, corner=1.0, bevel=5.0, ragged=1.0, gap=0.0, vary=.10, paint=(58, 38, 19)),
                cast(self.plates, BRONZE, lift=8.0, paint=(158, 104, 36)), cast(self.studs, BRONZE, lift=8.0, paint=(176, 118, 42)),
                Set(self.lines, DARK, lift=-7.0, corner=1.0, bevel=2.5, ragged=.8, gap=0.0, vary=0.0, paint=(52, 32, 14)),
                cast(self.rims, BRONZE, lift=12.0, paint=(196, 138, 50))]
        return composed(stem, [group for group in sets if group.pieces], BRONZE, scale=8, blur=6.0, inset=0.0, shadow=.35,
                        seed=seed, wraps=False, fill=self.base, bright=self.bright)


def slats(left, right, tall, *tops):
    """Level bars of one height."""
    return tuple(Piece(left, top, right, top + tall) for top in tops)


def posts(top, bottom, wide, *lefts):
    """Upright bars of one width."""
    return tuple(Piece(left, top, left + wide, bottom) for left in lefts)


#: The housing drawn on both sides of the crossbow's body, as (holes, plates, studs, lines) on page 228_1.
HOUSING = ((Cut(((191, 23), (201, 22), (217, 33), (217, 63), (204, 63), (191, 53))),
            Cut(((190, 71), (221, 71), (227, 86), (227, 124), (221, 136), (195, 136), (190, 130)))),
           (), (*posts(38, 58, 4, 201, 206.5, 212), *slats(209, 225, 4, 100, 107, 114, 123), Piece(193, 82, 206, 132), Piece(207, 76, 220, 80), stud(200, 78, 3)),
           (Piece(198, 107, 202, 114), Piece(198, 121, 202, 129)))

LIMB = Drawn(
    holes=(Cut(((13, 52), (20, 44), (24, 44), (32, 58), (28, 64), (17, 61))), Cut(((43, 42), (57, 42), (57, 58), (45, 60))), Piece(63, 40, 70, 67),
           Cut(((109, 27), (125, 21), (130, 47), (109, 47))), Cut(((137, 19), (170, 11), (174, 40), (139, 40))), Cut(((190, 17), (204, 31), (202, 45), (196, 51), (190, 45))),
           Cut(((207, 25), (211, 25), (211, 80), (207, 74))), Piece(224, 45, 231, 72), Piece(233, 45, 239, 72), Piece(242, 45, 251, 72),
           Piece(228, 107, 235, 121), Piece(241, 107, 248, 121)),
    plates=(Cut(((73, 40), (80, 37), (82, 62), (73, 64))), Cut(((85, 38), (92, 32), (97, 43), (86, 48))), Cut(((86, 51), (93, 48), (95, 57), (87, 60))),
            Piece(139, 42, 148, 46), Piece(150, 42, 159, 46), Piece(161, 42, 173, 46), Cut(((213, 26), (221, 32), (221, 72), (213, 82))),
            Cut(((13, 78), (22, 76), (22, 118), (7, 96)))),
    rims=(*line(3, (11, 48), (25, 38), (60, 38), (77, 36), (101, 22), (180, 7), (190, 10), (212, 27)), *line(3.4, (12, 64), (24, 69), (60, 67), (77, 65), (105, 52), (187, 52), (213, 87), (225, 146)),
          Bar(178.5, 10, 178.5, 48, 3.4), Bar(185, 10, 185, 48, 3.4), Bar(102, 26, 107, 49, 3), Bar(133, 18, 134, 49, 3.4), Bar(60, 39, 60, 66, 3), Bar(24, 41, 30, 52, 3), Bar(33, 41, 41, 52, 3)),
    studs=(Cut(((112, 30), (122, 26), (124, 42), (112, 42))), Cut(((143, 22), (167, 16), (168, 35), (143, 35))), Cut(((193, 27), (199, 33), (199, 42), (193, 42))),
           Cut(((47, 45), (54, 45), (54, 55), (48, 56))), Piece(65.5, 43, 67.5, 64)),
    lines=tuple(bar for x in (0, 9, 18) for bar in line(2.2, (230 + x, 76), (221 + x, 88), (228 + x, 101))))

HULL = Drawn(
    holes=(Piece(10, 3, 106, 13), Cut(((17, 14), (40, 14), (40, 50), (38, 48))), Cut(((51, 62), (98, 62), (100, 74), (97, 90), (90, 95), (84, 96))),
           Cut(((103, 67), (120, 64), (150, 65), (183, 70), (184, 92), (187, 104), (160, 134), (137, 131), (103, 114))), *HOUSING[0]),
    plates=(Piece(222, 36, 231, 56),),
    rims=(*line(3, (102, 65), (102, 113)), *line(3, (187, 70), (187, 100), (164, 134)), *line(3, (99, 61), (101, 74), (97, 90), (84, 98))),
    studs=(Piece(29, 5.4, 60, 10.6), Piece(63, 5.4, 99, 10.6), stud(34, 27, 4), *posts(66, 80, 3, 62, 68, 74), stud(87, 75, 8), Piece(112, 72, 117, 74.5),
           Piece(121, 72, 126, 74.5), *posts(90, 107, 2.4, 109, 113), disc(145, 114, 29), *HOUSING[2]),
    lines=(*HOUSING[3], disc(145, 114, 24), stud(87, 75, 5)))

BODY = Drawn(
    holes=(*shifted(-188, -11, *HOUSING[0]), Piece(84, 20, 108, 48), Piece(122, 20, 143, 48), Piece(147, 20, 168, 48), Piece(171, 20, 190, 48), Piece(193, 20, 205, 48),
           Cut(((102, 15), (149, 4), (149, 18), (102, 18))), Cut(((86, 55), (118, 55), (118, 91), (110, 85))), Cut(((121, 56), (149, 56), (149, 111), (121, 92))),
           Cut(((44, 55), (76, 55), (48, 73), (44, 72))), Piece(157, 98, 225, 112)),
    plates=(Piece(36, 24, 50, 40), Piece(53, 31, 68, 43), Piece(71, 28, 78, 46), Piece(53, 20, 66, 28), *slats(111, 118, 8, 21, 30, 40)),
    rims=(Piece(84, 50, 206, 53), Piece(80, 20, 82.6, 53), Bar(38, 16, 57, 17, 2.4), Bar(57, 17, 80, 27, 2.4), Piece(41, 56, 43, 116)),
    studs=(*shifted(-188, -11, *HOUSING[2]), Piece(90, 44, 95, 46.4), Piece(97, 44, 102, 46.4), Piece(126, 45, 131, 47.4), Piece(133, 45, 138, 47.4), Piece(162, 29, 167, 31.4),
           *slats(178, 183, 2.4, 24.5, 30.5, 36.5, 42), *slats(136, 147, 2, 8, 12), stud(128, 14, 3), *posts(61, 71, 2, 129, 132, 135), stud(129, 80, 4),
           Piece(136, 77, 147, 86), Piece(102, 64, 109, 78), Cut(((50, 58), (68, 58), (52, 67), (50, 67))), Piece(161, 101, 197, 109), Piece(200, 101, 214, 109)),
    lines=shifted(-188, -11, *HOUSING[3]))

LEG = Drawn(
    holes=(Cut(((9, 9), (25, 3), (32, 27), (14, 27))), Cut(((13, 83), (46, 68), (48, 78), (28, 87), (14, 89))), Cut(((7, 39), (32, 31), (34, 36), (8, 44))),
           Cut(((33, 90), (57, 90), (69, 103), (69, 138), (55, 151), (34, 118))), Cut(((73, 105), (77, 107), (95, 128), (88, 134), (86, 143), (73, 143))),
           disc(82, 173, 25), Cut(((44, 204), (56, 192), (75, 203), (60, 222), (48, 218))), Cut(((25, 225), (37, 212), (49, 228), (47, 232), (28, 236)))),
    plates=(Cut(((11, 47), (22, 45), (24, 70), (13, 74))), Cut(((25, 46), (38, 44), (44, 66), (27, 73))), Cut(((91, 137), (98, 134), (113, 148), (109, 155), (100, 153))),
            Cut(((120, 153), (144, 157), (137, 170), (120, 170))), Cut(((120, 173), (136, 173), (130, 196), (120, 196))), Cut(((107, 169), (116, 169), (116, 196), (107, 192)))),
    rims=(*line(2.4, *around(82, 173, 26.5, 17)), *line(2.2, (71, 103), (71, 145))),
    studs=(Cut(((17, 13), (25, 10), (28, 20), (18, 21))), *slats(51, 68, 4, 104, 112, 120, 128), *line(2.4, (38, 92), (39, 113), (52, 134), (61, 138)),
           *posts(112, 141, 3, 75, 80), disc(82, 173, 17), stud(58, 206, 7), stud(36, 226, 6)),
    lines=(Bar(16, 48, 17, 71, 1.2), Bar(20, 47, 21, 70, 1.2), Bar(27, 51, 39, 49, 1.2), Bar(28, 56, 41, 54, 1.2), Bar(125, 155, 125, 169, 1.2), Bar(131, 156, 131, 169, 1.2)))

BOW = Drawn(
    holes=(Cut(((13, 57), (19, 51), (44, 49), (36, 58), (14, 61))), Cut(((53, 80), (64, 73), (79, 81), (79, 88), (54, 109))), Piece(76, 58, 120, 60.5),
           Cut(((84, 70), (95, 70), (98, 84), (84, 87))), Cut(((98, 70), (110, 70), (114, 80), (102, 83))), Cut(((115, 70), (123, 70), (122, 77), (118, 78))),
           Piece(118, 46, 121, 57), Cut(((132, 43), (144, 54), (144, 69), (132, 72))), Cut(((164, 12), (177, 9), (177, 21), (164, 21))),
           Cut(((184, 9), (199, 6), (194, 20), (184, 21))), Piece(154, 57, 161, 66), Piece(164, 56, 169, 62), Piece(172, 55, 178, 61)),
    plates=(Cut(((16, 63), (38, 60), (49, 77), (51, 110), (21, 103))), Cut(((42, 56), (50, 48), (60, 54), (65, 66), (51, 60))), Cut(((5, 66), (12, 61), (14, 78), (9, 80))),
            Cut(((10, 84), (16, 84), (17, 103), (12, 94))), Piece(76, 48, 115, 52), Piece(82, 61, 120, 65),
            Cut(((135, 37), (147, 21), (160, 16), (180, 26), (182, 37), (178, 50), (150, 50)))),
    rims=(*line(3, (13, 63), (38, 59), (50, 45), (62, 52), (78, 70)), Bar(80, 67, 129, 68, 3.4), Bar(76, 55.4, 116, 55.4, 2.6), Bar(81.5, 70, 81.5, 89, 3), Bar(129, 42, 129, 73, 3),
          Bar(130, 38, 147, 54, 2.8), *line(2.8, (133, 36), (145, 18), (162, 12), (205, 3), (180, 52), (150, 53)), Bar(162, 12, 162, 23, 2.6), Bar(180, 9, 180, 24, 2.6),
          *line(2.2, (23, 98), (28, 83), (38, 74), (45, 83), (48, 106)), *line(2.2, (151, 48), (155, 38), (165, 33), (175, 33), (181, 38)), Bar(151, 26, 156, 40, 2)),
    studs=(Bar(56, 86, 76, 86, 2.4), Bar(56, 92, 72, 92, 2.4), Bar(56, 98, 65, 98, 2.4), *posts(55, 69, 2, 138.5, 142), *posts(47, 70, 2, 134.6)),
    base=(166, 112, 38))

CLAW = Drawn(
    holes=(*mirrored(Piece(50, 53, 55, 63), Cut(((51, 29), (53, 29), (57, 36), (51, 34))), Piece(4, 50, 13, 57), Piece(16, 50, 25, 57), disc(31, 106, 9, 12),
                     Cut(((41, 112), (55, 113), (55, 118), (41, 126))), Cut(((40, 139), (58, 146), (55, 157), (50, 153))),
                     Cut(((54, 167), (59, 168), (58, 174), (55, 173)))),
           disc(60, 99, 17), Piece(54, 65, 66, 68)),
    plates=(Cut(((60, 3), (70, 26), (60, 37), (50, 26))), Cut(((52, 163), (68, 163), (65, 178), (60, 192), (55, 178))),
            *mirrored(Cut(((15, 23), (23, 43), (4, 45))), stud(10, 65, 6), Piece(26, 122, 30, 144), Cut(((44, 135), (58, 137), (58, 144), (42, 138))))),
    rims=(*mirrored(*line(2.6, (49, 38), (60, 45)), *line(2.6, (49, 44), (60, 51)), Bar(3, 47, 25, 47, 2.6), Bar(17, 68, 37, 92, 3), Bar(5, 72, 26, 98, 3), Bar(36, 78, 58, 74, 3),
                    *line(2.8, *around(31, 106, 11.5, 9, -.5, .8)), Bar(34, 120, 35, 141, 3), *line(3, (43, 121), (51, 126), (59, 121)),
                    *line(3, (43, 129), (51, 134), (59, 129)), Bar(33, 143, 51, 160, 3)),
          *line(3, *around(60, 99, 18.5, 17))),
    studs=(disc(60, 99, 11), Piece(57, 53, 63, 56), Piece(57, 59, 63, 62)),
    lines=(disc(60, 99, 5, 10), Bar(60, 7, 60, 24, 1.4), *mirrored(Bar(14, 28, 13, 41, 1.2))),
    base=(168, 112, 36), bright=.8)

SIDE = Drawn(
    holes=(Piece(11, 3, 33.6, 29), Piece(36.4, 3, 57, 29)), plates=(Piece(2, 8, 9, 21), Piece(2, 23, 9, 29)),
    rims=(Piece(0, 0, 64, 2.4), Piece(0, 29.6, 64, 32), Piece(33.6, 3, 36.4, 29), Piece(58, 3, 61, 29)),
    studs=(Piece(16, 25, 21, 27.4), Piece(23, 25, 28, 27.4), Piece(52, 10, 57, 12.4)), lines=(*frame(14, 6, 31, 22, 1), *frame(39, 6, 50, 22, 1)))

LONG = Drawn(
    holes=(Piece(6, 4, 40, 22), Piece(2, 26, 46, 30), Piece(116, 3, 125, 28)),
    plates=(*posts(4, 28, 2, 47, 50.4, 53.8, 57.2, 60.6), Cut(((98, 21), (106, 20), (106, 29), (92, 29))), Piece(102, 3, 108, 17), Piece(65, 3, 98, 7.4)),
    rims=(Piece(0, 0, 128, 2.2), Piece(0, 30.4, 128, 32), Piece(4, 22.6, 42, 25), Bar(65, 28, 88, 11, 2.6), Bar(73, 28, 94, 12, 2.6), Bar(83, 28, 97, 17, 2.6), Piece(110, 3, 113, 30)),
    studs=(Piece(19, 17, 32, 20.6), Piece(10, 6, 29, 8.4)), lines=(Piece(6, 12, 33, 13),))

DRAWN = {"228_0": LIMB, "228_1": HULL, "228_2": BODY, "228_3": LEG, "228_4": BOW, "228_6": SIDE, "228_8": LONG, "228_11": CLAW}
