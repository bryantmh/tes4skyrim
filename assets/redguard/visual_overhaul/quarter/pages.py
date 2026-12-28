"""The palace district's texture pages: what the source paints on its house fronts, and what the models build of it."""
from functools import partial

import numpy as np

from building import Fitting, inside
from compose import Bar, Cut, Piece, Set, arched, burnt, column, composed, row, rubble
from ornament import beads, brick, chevron, medallion, mosaic, rosette
from scans import Stuff, surface

ROCK = Stuff("Rock030", relief=1.6, contrast=.8)
STUCCO = Stuff("Plaster003", relief=2.0, contrast=1.5)
PEELING = Stuff("PaintedPlaster006", relief=2.4, contrast=.9, hue=.1)
MORTAR = Stuff("Concrete034", relief=1.5)
CLAY = Stuff("Concrete034", relief=1.4, contrast=1.8, gloss=.14)
GRANITE = Stuff("Granite001A", relief=1.4, contrast=.45, hue=.1)
WOOD = Stuff("Wood062", relief=1.6, contrast=1.15, gloss=.2)
DARK_WOOD = Stuff("Wood067", relief=1.5, contrast=.75, gloss=.22, hue=.15)
IRON = Stuff("Metal023", size=.7, relief=1.6, contrast=.75, gloss=.6, hue=.45)
CLOTH = Stuff("Fabric030", relief=.8, contrast=.8, gloss=.06)

BOARD = {"lift": 9.0, "corner": 3.0, "bevel": 5.0, "ragged": 1.5, "gap": 2.0, "keep": .8}
PAINTED = {**BOARD, "keep": 0.0}
FLAT = {"corner": 2.0, "bevel": 4.0, "ragged": 1.5, "gap": 0.0, "vary": .04, "keep": 1.0}
CARVED = {"lift": 12.0, "corner": 2.0, "bevel": 6.0, "ragged": 2.0, "gap": 1.0, "vary": .06, "keep": .9}
BLUES = ((.80, .86, 1.0), (.62, .68, .86), (1.08, 1.06, .98), (.78, .78, .80), (1.0, .90, .74))
GOLDS = ((1.0, .86, .60), (.84, .70, .48), (.74, .78, .90), (1.14, 1.04, .84))


def slats(outline, count, seam=.6):
    """The upright boards that fill the `Cut` `outline`, `seam` source texels apart."""
    left, _, right, _ = outline.box()
    edges = np.linspace(left, right, count + 1)
    out = []
    for low, high in zip(edges, edges[1:]):
        ring = np.array(outline.corners, float)
        for a, c in ((1, -low - seam / 2), (-1, high - seam / 2)):
            ring = inside(ring, a * ring[:, 0] + c)[0]
        out.append(Cut(tuple(map(tuple, ring))))
    return tuple(out)


def iron(pieces, paint=(50, 47, 45)):
    """Forged straps and bars."""
    return Set(pieces, IRON, lift=20.0, corner=2.0, bevel=5.0, ragged=1.2, gap=0.0, vary=.08, paint=paint, forged=1.0)


#: The tan houses: an arcade over a cornice of brick, beading and blue mosaic, plain plaster below.
BAYS = (arched(8, 56, 42, 12.5, 98), arched(72, 120, 42, 12.5, 98))
HIGH = (arched(14, 50, 44, 19, 96), arched(78, 114, 44, 19, 96))
LOW = arched(14, 50, 178, 153, 229)
GATE = arched(78, 114, 172, 147, 256)
LEDGE = (Piece(-20, 104, 150, 128),)
BEADING, FILLET = (Piece(-20, 106, 150, 114),), (Piece(-20, 122, 150, 128),)
BLUE_BAND = (Piece(-20, 128, 150, 139),)
SILL, SILL_BEADS = (Piece(8, 230, 56, 246),), (Piece(7.4, 231, 56.6, 238),)
HERRINGBONE = (*(Piece(low, 0, high, 104) for low, high in ((-9, 8), (56, 72), (120, 137))), Piece(-9, 0, 137, 12))


def battens(outline):
    """The two boards across a pair of leaves."""
    left, top, right, bottom = outline.box()
    middle, share = (left + right) / 2, (bottom - top) / 5
    return tuple(Piece(low + .8, at, high - .8, at + 5) for at in (top + 1.7 * share, bottom - .9 * share)
                 for low, high in ((left, middle), (middle, right)))


def hinges(outline):
    """Iron straps on the battens' outer ends."""
    left, _, right, _ = outline.box()
    return tuple(Piece(low, batten.top + 1.2, high, batten.bottom - 1.2) for batten in battens(outline)[::2]
                 for low, high in ((left, left + 9), (right - 9, right)))


def every(part, outlines):
    """`part` of each of the `outlines`, together."""
    return tuple(piece for outline in outlines for piece in part(outline))


def boards(outline):
    """The six boards of a pair of leaves."""
    return slats(outline, 6)


def halved(outline):
    """The two leaves as solids; their boards are a matter of the texture."""
    return slats(outline, 2)


def leaves(*outlines):
    """The Sets of the wooden leaves in the openings `outlines`: boards, battens and hinge straps."""
    return [Set(every(boards, outlines), WOOD, paint=(70, 56, 36), **{**PAINTED, "vary": .16}),
            Set(every(battens, outlines), WOOD, paint=(62, 48, 32), **{**PAINTED, "lift": 16.0}), iron(every(hinges, outlines))]


def tan_house(stem, *openings, sill=False, burn=False):
    """A tan front with wooden leaves in its `openings`."""
    sets = [Set(HERRINGBONE, CLAY, weave=chevron, lift=2.0, joined=True, **FLAT), Set(BAYS, STUCCO, paint=(166, 118, 76), lift=-2.0, **{**FLAT, "keep": 0.0}),
            Set(LEDGE, CLAY, weave=brick, **CARVED), Set(BEADING, CLAY, weave=partial(beads, 110.0), **CARVED),
            Set(FILLET, CLAY, **CARVED), Set(BLUE_BAND, CLAY, weave=partial(mosaic, BLUES), paint=(92, 92, 100), **CARVED)]
    sets += leaves(*openings) if openings else []
    sets += [Set(SILL, CLAY, **CARVED), Set(SILL_BEADS, CLAY, weave=partial(beads, 234.5), **CARVED)] if sill else []
    flowers = [(rosette, x, y, 6) for x, y in ((32, 5.5), (96, 5.5))]
    corners = [(rosette, x, y, 4.5) for x, y in ((11.5, 17), (52.5, 17), (75.5, 17), (116.5, 17))]
    skin = composed(stem, sets, STUCCO, blur=14, inset=2.0, form=.3, emblems=(*flowers, *corners))
    return burnt(skin, stem) if burn else skin


def tan_front(*openings, sill=False):
    """What a tan front builds."""
    parts = [(LEDGE, 10.0), (BEADING, 14.0), (FILLET, 15.0), (BLUE_BAND, 4.0)]
    if openings:
        parts += [(every(halved, openings), -11.0, -16.0), (every(battens, openings), -8.0, -16.0),
                  (every(hinges, openings), -7.0, -16.0)]
    parts += [(SILL, 14.0), (SILL_BEADS, 17.0)] if sill else []
    return Fitting(0.0, tuple(parts), 0.0, ((BAYS, 5.0), *(((outline,), 16.0) for outline in openings)))


#: The rose houses: two rows of blind arches between dark beams, with shutters and red curtains.
BEAMS = tuple(Piece(-20, top, 150, bottom) for top, bottom in ((-6, 7.5), (120.5, 134.5), (250, 263.5)))
NICHES = tuple(arched(left, left + 47, top + 15, top, top + 113.5, 78) for top in (7.5, 135.5) for left in (8.5, 72.5))
OPEN = Piece(22, 28, 42, 83)
FOLDS = row(28, 83, 22, 25.6, 29, 33, 36.4, 39.4, 42)
UPPER_LEAVES = (Piece(9.6, 24, 21.8, 86), Piece(42.2, 24, 54.4, 86))
CLOSED = {"upper": row(24, 86, 82.5, 95, 107.5), "lower": row(152, 214, 82.5, 95, 107.5)}
ROSE_DOOR = Piece(17, 171, 49, 256)
ROSE_PANELS = (*row(173, 208, 18, 33, 48), *row(211, 256, 18, 33, 48))


def louvers(shutters):
    """The slats of shutters."""
    return tuple(Piece(one.left + 1.6, top, one.right - 1.6, top + 3.6) for one in shutters
                 for top in np.arange(one.top + 3, one.bottom - 5, 4.4))


def rose_shutters(curtained, closed):
    """The shutter leaves a rose front shows."""
    return (*(UPPER_LEAVES if curtained else ()), *(CLOSED[closed] if closed else ()))


def rose_house(stem, curtained=False, closed=None, door=False):
    """A rose front with its shutters, curtain and door."""
    shutters, red = rose_shutters(curtained, closed), {"paint": (64, 22, 20), **PAINTED}
    sets = [Set(NICHES, STUCCO, paint=(122, 96, 86), lift=-2.0, **{**FLAT, "keep": 0.0}), Set(BEAMS, DARK_WOOD, paint=(72, 50, 34), **CARVED)]
    sets += [Set(FOLDS, CLOTH, paint=(84, 12, 20), arch=14.0, **{**FLAT, "keep": 0.0})] if curtained else []
    if shutters:
        sets += [Set(shutters, DARK_WOOD, **red), Set(louvers(shutters), DARK_WOOD, **{**red, "lift": 15.0, "vary": .16})]
    if door:
        sets += [Set((ROSE_DOOR,), DARK_WOOD, **red), Set(ROSE_PANELS, DARK_WOOD, **{**red, "lift": 16.0, "bevel": 9.0})]
    return composed(stem, sets, GRANITE, blur=16, inset=1.0, form=.25)


def rose_front(curtained=False, closed=None, door=False):
    """What a rose front builds."""
    shutters, holes, parts = rose_shutters(curtained, closed), [(NICHES, 6.0)], [(BEAMS, 9.0)]
    if shutters:
        parts += [(shutters, -1.0, -6.0), (louvers(shutters), .8, -6.0)]
    if curtained:
        holes.append(((OPEN,), 18.0))
    if door:
        holes.append(((ROSE_DOOR,), 18.0))
        parts.append((ROSE_PANELS, -15.0, -18.0))
    return Fitting(0.0, tuple(parts), 0.0, tuple(holes))


#: The rose houses' ground floor: a pointed arch between stone posts, with a tile picture over the door.
POINTED = Cut(((17, 247), (18, 112), (23, 84), (32, 60), (45, 34), (62.5, 7.5), (79, 32), (93, 58), (103, 84), (109, 112),
               (110, 247)))
POSTS = (Piece(-16.5, 7, 16.5, 256), Piece(111.5, 7, 144.5, 256))
POST_STONES = (*column(-16, 16.5, 7, 28, 50, 71, 94, 118), *column(-16, 16.5, 131, 152, 174, 196, 218, 240, 256),
               *column(111.5, 144, 7, 28, 50, 71, 94, 118), *column(111.5, 144, 131, 152, 174, 196, 218, 240, 256))
CAPITALS = (Piece(-21, 118, 21, 131), Piece(107, 118, 149, 131))
LINTEL = (Piece(-20, 0, 150, 7),)
PICTURE, PICTURE_FIELD = (Piece(44, 68, 88, 139),), (Piece(52, 77, 80, 130),)
DADO = (Piece(17.5, 199, 45, 247), Piece(85, 199, 109.5, 247))
DADO_BAND = (Piece(17.5, 191, 45, 199), Piece(85, 191, 109.5, 199))
ENTRANCE = Piece(45, 166, 85, 256)
ENTRANCE_BOARDS = row(167, 256, 45, 51.6, 58.3, 64.8, 71.6, 78.3, 85)
ENTRANCE_RAILS = (*row(172, 190, 47, 64, 83), *row(204, 211, 46, 64, 84), *row(236, 243, 46, 64, 84))
ENTRANCE_IRON = (Piece(66, 218, 69, 228), Piece(60, 218, 63, 228),
                 *(Piece(x, y, x + 8, y + 3) for y in (206, 238) for x in (46, 76)))
ENTRY_SETS = [
    Set((Piece(14, 5, 114, 130),), GRANITE, paint=(112, 92, 88), lift=0.0, **{**FLAT, "keep": 0.0}),
    Set((POINTED,), CLAY, weave=brick, paint=(134, 96, 66), lift=-4.0, **{**FLAT, "keep": 0.0}), Set(POST_STONES, ROCK, **{**CARVED, "gap": 4.0}),
    Set(CAPITALS, ROCK, **CARVED), Set(LINTEL, DARK_WOOD, paint=(72, 50, 34), **CARVED),
    Set(DADO, CLAY, weave=brick, lift=2.0, **FLAT), Set(DADO_BAND, CLAY, weave=partial(mosaic, BLUES), **CARVED),
    Set(PICTURE, CLAY, weave=partial(mosaic, BLUES), paint=(98, 100, 112), **CARVED),
    Set(PICTURE_FIELD, CLAY, weave=partial(mosaic, GOLDS), paint=(128, 98, 52), **{**CARVED, "lift": 16.0}),
    Set(ENTRANCE_BOARDS, WOOD, paint=(46, 42, 28), **{**PAINTED, "vary": .14}),
    Set(ENTRANCE_RAILS, WOOD, paint=(54, 48, 32), **{**PAINTED, "lift": 17.0}), iron(ENTRANCE_IRON)]
ENTRY = Fitting(0.0, (
    (POSTS, 12.0), (CAPITALS, 18.0), (LINTEL, 14.0), (DADO, -9.0, -14.0), (DADO_BAND, -6.0, -14.0), (PICTURE, -10.0, -14.0),
    (PICTURE_FIELD, -8.0, -14.0), (ENTRANCE_BOARDS, -23.0, -28.0), (ENTRANCE_RAILS, -20.0, -28.0), (ENTRANCE_IRON, -18.5, -28.0)),
    0.0, (((POINTED,), 14.0), ((ENTRANCE,), 28.0)))

#: Corner stones, blocks, and the stone course and back door of the brown houses.
QUOINS = (*row(0, 32, 21, 85, 148.5, 212, 277), *row(32, 64, 249, 314), *row(64, 96, 225, 290), *row(96, 128, 2, 66),
          *row(96, 128, 193.5, 258), *row(128, 160, 213, 277), *row(160, 192, 249, 314), *row(192, 224, 225, 290),
          *row(224, 256, 2, 66), *row(224, 256, 193.5, 258))
BLOCKS = (*row(0, 64, 42, 170, 298), *row(64, 128, 113, 241, 369), *row(128, 192, 66, 195, 322), *row(192, 256, 4, 132, 260))
TOP_COURSE = row(-1, 32, 21, 85, 148.5, 213, 277)
BACK_DOOR = Piece(33, 118, 85, 256)
BACK_BOARDS = row(119, 256, 37, 47, 58, 69, 80)
BACK_BATTENS = tuple(Piece(37, top, 80, top + 12) for top in (127, 186, 233))
BACK_STRAPS = (*(Piece(37, top + 3, 53, top + 8) for top in (127, 186, 233)), Piece(56, 191, 78, 194), Piece(66, 187, 69, 199),
               Piece(75, 187, 78, 199))
#: Where plaster has fallen off or boards are broken, and the boards that show there.
HOLES = (Cut(((33, 18), (52, 33), (76, 45), (67, 56), (64, 80), (50, 70), (36, 50))),
         Cut(((101, 112), (118, 103), (142, 96), (149, 112), (141, 140), (125, 162), (104, 187), (98, 178))),
         Cut(((222, 80), (228, 112), (228, 135), (215, 158), (197, 165), (200, 130), (210, 100))))
HOLE_BOARDS = (*slats(HOLES[0], 3), *slats(HOLES[1], 3), *slats(HOLES[2], 2))
PLANK_LINES = (0, 11, 29, 48, 67, 85, 103, 121, 139, 158, 175, 194, 212, 230, 248, 256)
PLANK_ROWS = tuple(Piece(-20, top, 276, bottom) for top, bottom in zip(PLANK_LINES, PLANK_LINES[1:]))
GAPS = (Cut(((108, 85.5), (130, 78), (190, 77), (214, 85.5), (195, 96), (135, 96))), Cut(((29, 172), (98, 172), (98, 215), (29, 215))))
GAP_BOARDS = (*slats(GAPS[0], 6), *slats(GAPS[1], 4))
PEELED = (Cut(((0, 58), (12, 76), (27, 108), (27, 152), (21, 200), (14, 243), (0, 243))),
          Cut(((256, 52), (256, 243), (244, 243), (240, 145), (240, 112), (248, 78))))
PEELED_BOARDS = (*slats(PEELED[0], 3), *slats(PEELED[1], 2))
RAILS = (*row(0, 26, -20, 276), *row(243, 256, -20, 276))
CORNICE = ((Piece(-20, 0, 276, 40),), (Piece(-20, 6, 276, 17),), (Piece(-20, 28, 276, 34),))
LATTICE_FRAME = (*row(-2, 3.5, -2, 66), *row(123, 130, -2, 66), *column(-2, 5, 3, 124), *column(58, 66, 3, 124))
LATTICE = (*(Bar(4, at, 60, at + 40, 2.6) for at in range(-37, 124, 16)), *(Bar(4, at, 60, at - 36, 2.6) for at in range(14, 160, 16)))

SKINS = {
    "277_0": partial(composed, "277_0", [Set(HOLE_BOARDS, WOOD, paint=(84, 84, 86), **{**PAINTED, "lift": -14.0, "ragged": 7.0})],
                     PEELING, blur=12, form=.5, shadow=.5),
    "277_1": partial(composed, "277_1", [
        Set(PLANK_ROWS, WOOD, **{**BOARD, "vary": .14, "keep": 1.0}),
        Set(GAPS, WOOD, paint=(16, 13, 11), lift=-10.0, **{**FLAT, "keep": 0.0}),
        Set(GAP_BOARDS, WOOD, paint=(58, 48, 38), **{**PAINTED, "lift": -6.0})], MORTAR, fill=(20, 16, 14)),
    "277_2": partial(composed, "277_2", [Set(QUOINS, ROCK)], STUCCO, inset=6, form=.4),
    "277_3": partial(rubble, "277_3", ROCK, MORTAR, [
        Set(CORNICE[0], CLAY, weave=brick, **CARVED), Set(CORNICE[1], CLAY, weave=partial(beads, 11.5), **CARVED),
        Set(CORNICE[2], CLAY, **CARVED)]),
    "277_4": partial(composed, "277_4", [Set(PEELED_BOARDS, WOOD, paint=(88, 92, 96), **{**PAINTED, "lift": -14.0, "ragged": 7.0}),
                                         Set(RAILS, WOOD, **{**BOARD, "keep": 1.0})], STUCCO, form=.5),
    "277_5": partial(tan_house, "277_5", burn=True), "277_6": partial(tan_house, "277_6", *HIGH, LOW, GATE, sill=True),
    "277_7": partial(tan_house, "277_7", *HIGH, LOW, sill=True), "277_8": partial(tan_house, "277_8"),
    "277_14": partial(tan_house, "277_14", HIGH[0], LOW, sill=True, burn=True),
    "277_9": partial(rose_house, "277_9", True, "upper", True), "277_10": partial(rose_house, "277_10", True, "lower"),
    "277_11": partial(rose_house, "277_11", False, "lower"),
    "277_12": partial(composed, "277_12", [Set(BLOCKS, ROCK)], MORTAR),
    "277_13": partial(composed, "277_13", [Set(TOP_COURSE, ROCK)], STUCCO, form=.5),
    "277_16": partial(composed, "277_16", [
        Set(TOP_COURSE, ROCK), Set((BACK_DOOR,), WOOD, paint=(14, 10, 8), lift=-14.0, **{**FLAT, "keep": 0.0}),
        Set(BACK_BOARDS, DARK_WOOD, paint=(58, 28, 20), **PAINTED),
        Set(BACK_BATTENS, DARK_WOOD, paint=(70, 34, 24), **{**PAINTED, "lift": 16.0}), iron(BACK_STRAPS)], STUCCO, form=.5),
    "277_15": partial(composed, "277_15", ENTRY_SETS, GRANITE, blur=14, inset=1.0, form=.2, emblems=((medallion, 66, 103, 12),)),
    "277_37": partial(surface, "277_37", Stuff("Rock030", relief=2.4, contrast=1.2, hue=0)),
    "277_41": partial(surface, "277_41", STUCCO), "277_45": partial(surface, "277_45", CLOTH, blur=.5, form=.6),
    "277_44": partial(composed, "277_44", [
        Set(LATTICE, WOOD, paint=(104, 78, 50), **{**PAINTED, "gap": 0.0}),
        Set(LATTICE_FRAME, WOOD, paint=(62, 50, 32), **{**PAINTED, "lift": 16.0})], MORTAR, fill=(8, 7, 6), wraps=False),
    "277_47": partial(surface, "277_47", Stuff("Metal023", relief=.3, contrast=.4, gloss=.85, hue=.1), blur=.5, form=.8),
    "132_2": partial(surface, "132_2", WOOD, blur=3.0),
    "133_0": partial(surface, "133_0", WOOD, blur=.5, form=.8)}
#: {page: Fitting}: what the models build from these pages, in world units.
FITTINGS = {
    "277_0": Fitting(holes=((HOLES, 4.0),)), "277_1": Fitting(holes=((GAPS, 4.0),)),
    "277_2": Fitting(parts=((QUOINS, 5.0),), gap=1.0),
    "277_3": Fitting(parts=((CORNICE[0], 8.0), (CORNICE[1], 13.0), (CORNICE[2], 14.0))),
    "277_4": Fitting(parts=((RAILS, 6.0),), holes=((PEELED, 4.0),)),
    "277_5": tan_front(), "277_6": tan_front(*HIGH, LOW, GATE, sill=True), "277_7": tan_front(*HIGH, LOW, sill=True),
    "277_8": tan_front(), "277_14": tan_front(HIGH[0], LOW, sill=True),
    "277_9": rose_front(True, "upper", True), "277_10": rose_front(True, "lower"), "277_11": rose_front(False, "lower"),
    "277_13": Fitting(parts=((TOP_COURSE, 5.0),), gap=1.0),
    "277_16": Fitting(parts=((TOP_COURSE, 5.0), (BACK_BOARDS, -11.0, -16.0), (BACK_BATTENS, -8.0, -16.0),
                             (BACK_STRAPS, -7.0, -16.0)), gap=1.0, holes=(((BACK_DOOR,), 16.0),)),
    "277_15": ENTRY, "277_44": Fitting(8.0, ((LATTICE, 2.5), (LATTICE_FRAME, 6.0)))}
