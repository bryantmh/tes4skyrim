"""What the boats' pages show, drawn from the places the source paints it: rails, posts, windows, bands and the eagle.

A `Patch` names its material by number, its place in the list the page is painted with (paint.py); places are in source texels.
See: docs/commentary/assets_redguard_visual_overhaul.md#ship-timber
"""
from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageDraw
from scipy.interpolate import PchipInterpolator
from scipy.ndimage import distance_transform_edt

from compose import Bar
from skins import grid, step

SCALE = 8


@dataclass(frozen=True)
class Outline:
    """A closed shape with any corners, in source texels."""

    corners: tuple

    def reach(self, down, across, scale):
        """How far a page's texels lie outside the outline, negative inside, as both axes."""
        rows, cols = across.shape
        spots = [(x * SCALE - .5, y * SCALE - .5) for x, y in self.corners]
        page = Image.new("1", (cols, rows))
        ImageDraw.Draw(page).polygon(spots, fill=1)
        inside = np.asarray(page)
        away = (distance_transform_edt(~inside) - distance_transform_edt(inside)) * scale / SCALE
        return away, away


@dataclass(frozen=True)
class Patch:
    """A part drawn straight on a page: its material's number and its box in source texels.

    `kind` is "box", "beam" (a whole timber laid on the boards), "round" (an ellipse filling the box) or "teeth" (a row of
    points hanging from the box's top, `every` texels). `shape` (Outline, compose.Bar) replaces the box; `within` cuts the
    part off at another shape's outline; `grow` widens it.
    """

    material: int
    left: float = 0
    top: float = 0
    right: float = 0
    bottom: float = 0
    kind: str = "box"
    every: float = 6.2
    shape: object = None
    within: object = None
    grow: float = 0

    def away(self, x, y):
        """How far places (source texels) lie outside the box or shape, negative inside."""
        if self.shape:
            away = np.maximum(*self.shape.reach(y, x, 1)) - self.grow
        else:
            away = np.maximum(np.maximum(self.left - x, x - self.right), np.maximum(self.top - y, y - self.bottom))
        return np.maximum(away, self.within.reach(y, x, 1)[0]) if self.within else away

    def cover(self, x, y):
        """How much of each place (source texels) the part covers, 0..1."""
        away = self.away(x, y)
        if self.kind == "round":
            half = (self.right - self.left) / 2, (self.bottom - self.top) / 2
            away = (np.hypot((x - self.left) / half[0] - 1, (y - self.top) / half[1] - 1) - 1) * min(half)
        if self.kind == "teeth":
            rise = (self.bottom - self.top) * np.abs(np.mod(x / self.every, 1) * 2 - 1)
            away = np.maximum(away, y - self.top - rise)
        return step(.12, -.12, away)


def places(shape):
    """(x, y) of a page's texels in source texels."""
    u, v = grid(shape)
    return u * shape[1] / SCALE, v * shape[0] / SCALE


def patched(covers, patches):
    """`covers` (material, h, w) with `patches` drawn over them in order."""
    for patch in patches:
        amount = patch.cover(*places(covers.shape[1:]))
        covers = covers * (1 - amount)
        covers[patch.material] += amount
    return covers


def beams(material, spans, top, bottom):
    """Upright timbers over the `spans` (left, right)."""
    return tuple(Patch(material, left, top, right, bottom, "beam") for left, right in spans)


def rails(material, spans):
    """Level timbers over the `spans` (top, bottom), across the whole page."""
    return tuple(Patch(material, -4, top, 520, bottom, "beam") for top, bottom in spans)


def panes(material, lefts, tops, wide, tall):
    """A window's panes."""
    return tuple(Patch(material, left, top, left + wide, top + tall) for left in lefts for top in tops)


def bent(*spots):
    """A smooth line through `spots`, whose x only grows or only falls."""
    x, y = np.array(spots, float).T
    fine, way = np.linspace(x[0], x[-1], 40), np.sign(x[-1] - x[0])
    return tuple(zip(fine, PchipInterpolator(x * way, y)(fine * way)))


def swapped(line):
    """`line` with its x and y changed over."""
    return tuple((y, x) for x, y in line)


def mirrored(line, middle):
    """`line` seen in a mirror at x = `middle`, run backward."""
    return tuple((2 * middle - x, y) for x, y in reversed(line))


#: The cutters' stern window. Ochre, the band's paint, glass, gilt.
WINDOW = (Patch(3, 25.5, 17, 101.5, 56.5), *panes(2, (29, 41, 53, 65, 77.5, 89.5), (20, 32, 44), 9.2, 9.4))
HOOK = ((-4, 18), (8, 19), (19, 29), (17, 40), (10, 66), (-4, 66), (0, 60), (4, 50), (9, 38), (8, 32), (0, 26), (-4, 25))
RED_WINDOW = (Patch(1, 0, 9.5, 128, 17), Patch(1, shape=Outline(HOOK)), Patch(1, shape=Outline(mirrored(HOOK, 63.5))), *WINDOW)
GREEN_WINDOW = (Patch(0, 0, 0, 128, 17), *WINDOW)
#: The stern plaque and the painted planks behind it. Ochre, gray, red, gilt, carved ground, crest.
RED_PLANKS = (Patch(0, 0, 0, 128, 10), Patch(0, 0, 30, 128, 41))
GREEN_PLANKS = (Patch(0, 0, 0, 128, 43),)
PLAQUE = (Patch(4, shape=Outline(((42, 5), (81.6, 5), (88.6, 40), (86, 62), (37.6, 62), (35, 40)))),
          Patch(5, shape=Outline(((48, 15), (76, 15), (79.5, 52), (44, 52)))), Patch(3, 54, 29, 69.6, 44.5, "round"),
          Patch(2, shape=Outline(((38.5, 60), (85.1, 60), (76, 98), (72, 130), (51.6, 130), (47.6, 98)))))

#: The skiff's bow with its eye. Pale, bottom, red, pupil.
RED_EDGE = swapped(bent((28, 103), (40, 104.5), (50, 109), (60, 119), (70, 135), (84, 160)))
BOW = (Patch(2, shape=Outline(((-4, -4), (40, -4), (103, 27), *RED_EDGE, (-4, 90)))),
       Patch(0, 69.5, 35.5, 100.5, 52.5, "round"), Patch(3, 74, 36.5, 82, 46.5, "round"))
#: The skiff's fore deck with the end of its cover. Boards, cloth, red.
COVER_END = swapped(bent((-5, 3), (18, 14), (38, 19), (64, 20), (90, 19), (110, 14), (133, 3)))
FORE_DECK = (*(Patch(2, shape=Bar(2, y, 126, 63, 2.6)) for y in (4, 122)),
             Patch(1, shape=Outline(((-5, -5), *COVER_END, (-5, 133)))))

#: The bulwark's inside. Gilt paint, posts, boards, scuppers.
BAYS = (*(Patch(3, x - 8.5, 52, x + 8.5, 69, "round") for x in (22, 64, 106)),
        *beams(1, ((-4, 4.5), (39, 47), (81.5, 89.5), (125, 132)), 7, 60), *rails(0, ((-4, 11), (60, 68))))
#: The lateen ship's wale with its studs in their seats. Gilt paint, boards, iron, seats.
STUDS = (*(Patch(material, x - wide, 34.8, x + wide, foot, "round") for material, wide, foot in ((3, 7.2, 45.5), (2, 6.6, 43.8))
           for x in (20.5, 63, 106.5)), *rails(0, ((-4, 8), (56, 68))))
#: The lateen ship's cabin side. Gilt paint, red.
POSTS = (*beams(0, ((1, 8), (30.5, 37), (60.5, 67), (90, 97), (120, 128)), 0, 68), *rails(0, ((-4, 7),)))

#: The eagle on the rudder. Red, gilt paint, ink, white, blue.
FEATHERS = tuple(Patch(2, shape=Bar(80 + side * a, b, 80 + side * c, d, .9)) for side in (-1, 1) for a, b, c, d in
                 ((4, 92, 12, 88), (4, 98, 15, 92), (4, 104, 17, 97), (5, 110, 18, 102), (10, 112, 18, 107)))
PINIONS = tuple(Patch(2, shape=Bar(80 + side * a, 114, 80 + side * b, 130, .9)) for side, spans in
                ((-1, ((12, 12), (17, 19), (22, 26))), (1, ((10, 13), (15, 22), (20, 32), (25, 41)))) for a, b in spans)
BREAST = ((64, 85), (96, 85), (99, 104), (93, 114), (84, 119), (76, 119), (66, 113), (57, 116), (61, 98))
BORDER = ((-6, 44, 88, 1, 7), (25, 33, 77, 25, 4.6), (78, 23, 46, 134, 6), (89, -4, 98.5, 100, 6), (98, 97, 128, 133, 6))
EAGLE = (Patch(2, shape=Outline(((22, 33), (84, 5), (91, 5), (98, 100), (123, 130), (48, 130), (77, 27)))),
         Patch(3, 65, 62.5, 96, 104, "round"), Patch(4, shape=Outline(BREAST)), Patch(2, 71.5, 72.5, 92, 96, "round"),
         Patch(4, 74.5, 78, 90, 112, "round"),
         Patch(3, shape=Outline(((49, 130), (53, 114), (64, 110), (72, 113), (72, 130)))),
         Patch(3, shape=Outline(((87, 130), (87, 113), (96, 110), (103, 113), (122, 130)))), *FEATHERS, *PINIONS,
         *(Patch(1, shape=Bar(*line)) for line in BORDER))

#: The square-rigged ship's cornices and side. Ochre, pale, maroon, peach, gilt, dark; its other pages use the same.
CORNICE = (*rails(2, ((-4, 8),)), Patch(0, 0, 8, 512, 32), Patch(5, 0, 8.5, 512, 15.5, "teeth"))
LOWER = (*rails(2, ((-4, 8),)), Patch(0, 0, 8, 512, 32), Patch(5, 0, 11.5, 512, 19, "teeth"), *rails(2, ((32, 40),)))
SIDE = (*CORNICE, Patch(1, 0, 32, 128, 58), *beams(2, ((33, 41), (51, 58.5), (69, 77), (87.5, 95.5)), 60, 124),
        *rails(2, ((58, 64), (89, 96), (121, 132))))

#: Its quarter: a striped field between two bands of framed panels.
FIELD_FOOT = bent((250, 32), (232, 44), (210, 59), (185, 73), (160, 83), (135, 92), (108, 99), (70, 105), (3.5, 111))
FIELD = Outline(((3.5, 75), (20, 62), (34, 50), (46, 42), *bent((60, 40.5), (90, 37), (150, 30.5), (250, 20.5)), *FIELD_FOOT))
UPPER_BAND = Outline(((57, 40), (66, 28), *bent((75, 23), (120, 19), (170, 13.5), (222, 7.5)),
                      *bent((222, 19), (170, 25), (120, 30), (75, 36))))
LOWER_BAND = Outline((*bent((-4, 113.5), (50, 110), (90, 105), (120, 100.5), (150, 91), (180, 80.5), (210, 66), (232, 50), (252, 35)),
                      *bent((252, 52), (225, 70), (200, 84), (175, 94), (145, 106), (110, 115), (70, 121), (-4, 126))))
FRAMES = ((63.5, 67.5), (72, 75.5), (96.5, 101), (104.5, 109), (112.5, 116.5), (120.5, 124.5), (144, 148), (152, 156), (159.5, 163.5),
          (168, 172), (192.5, 197), (200.5, 205), (208, 212.5), (216, 220))
LOWER_FRAMES = ((7.5, 11.5), (16, 20), (23.5, 28), (48, 52), (55.5, 59.5), *FRAMES)
QUARTER = (Patch(3, shape=UPPER_BAND), Patch(3, shape=LOWER_BAND),
           *(Patch(2, a, 0, b, 128, "beam", within=UPPER_BAND) for a, b in FRAMES),
           *(Patch(2, a, 0, b, 128, "beam", within=LOWER_BAND) for a, b in LOWER_FRAMES),
           Patch(0, shape=Outline(((221, 7.5), (251, 5), (251, 16.5), (221, 19.5)))), Patch(2, shape=FIELD, grow=1.6),
           Patch(0, shape=FIELD), *(Patch(1, 0, a, 256, b, within=FIELD) for a, b in ((0, 32), (42, 53), (64, 75), (87, 97))))

#: Its stern window and the ends of the side's bands beside it.
BAND_ENDS = ((1, ((35, 104), (14, 132), (39.5, 132))), (1, ((222, 107), (242, 132), (216, 132))),
             (1, ((10, 40), (24, 40), (24, 56), (11, 56))), (1, ((231, 40), (246, 40), (245, 56), (231, 56))),
             (0, ((12, 56), (24, 56), (24, 70), (13, 70))), (0, ((231, 56), (244, 56), (243, 70), (231, 70))),
             (3, ((13, 77), (24, 77), (24, 92), (16, 99))), (3, ((231, 77), (243, 77), (241, 107), (231, 95))))
STERN = (*LOWER, Patch(0, shape=Outline(((36, 97), (220, 97), (222, 104), (216, 132), (39, 132), (34, 104)))),
         *(Patch(material, shape=Outline(corners)) for material, corners in BAND_ENDS),
         Patch(4, 25, 43, 41, 97), Patch(4, 215, 43, 231, 97), Patch(4, 34, 40, 222, 101), *panes(5, (28, 217), (46, 63, 80), 11, 13.5),
         *panes(5, (49, 63, 77, 95, 109, 123, 137, 151, 168.5, 182.5, 196.5), (44, 61, 78), 11, 14.5))

#: Its transom under the window: the ochre tail between two pale wings, gilt brackets, and the window's lowest panes.
LEFT_TAIL = (*bent((42, 26), (50, 45), (62, 62), (73, 78), (88, 95), (100, 107), (108, 119), (110.5, 132)), (110.5, 260))
TAIL = Outline((*LEFT_TAIL, *mirrored(LEFT_TAIL, 128)))
WING_EDGE = swapped(bent((8, 4), (32, 8), (55, 14), (75, 25), (92, 40), (107, 60), (118, 80), (126, 95), (138, 104), (148, 108)))
WING = (*WING_EDGE, (112, 148), (112, 120), (42, 26), (20, 12))
CORNERS = ((4, ((-4, -4), (40, -4), (40, 30), (-4, 6))), (5, ((12, -4), (31, -4), (33, 17), (9, 1))))
BRACKET = ((-24, 27), (24, 27), (17, 32), (10, 38), (8.5, 47), (-8.5, 47), (-10, 38), (-17, 32))
FLUTES = ((-13, 30, -4, 41), (-6, 30, -2, 41), (0, 30, 0, 41), (6, 30, 2, 41), (13, 30, 4, 41))
TRANSOM = (*(Patch(1, shape=Outline(side)) for side in (WING, mirrored(WING, 128))), Patch(2, shape=TAIL, grow=1.8), Patch(0, shape=TAIL),
           *(Patch(material, shape=Outline(side)) for material, corners in CORNERS for side in (corners, mirrored(corners, 128))),
           Patch(4, 34, -4, 220, 28),
           *(Patch(4, shape=Outline(tuple((x + middle, y) for x, y in BRACKET))) for middle in (63, 127.5, 192)),
           *(Patch(2, shape=Bar(middle + a, b, middle + c, d, 1.1)) for middle in (63, 127.5, 192) for a, b, c, d in FLUTES),
           *panes(5, (42, 57, 72, 92, 107, 123, 138, 153, 173, 188, 203), (4,), 12, 17))
STERN_EDGE = (*LOWER, Patch(1, shape=Outline(((-4, 124), (52, 98), (52, 132), (-4, 132)))), *beams(2, ((52, 68),), 40, 132),
              Patch(4, 0, 40, 52, 97), Patch(4, shape=Outline(((-4, 96), (50, 96), (-4, 121)))),
              Patch(5, shape=Outline(((7, 98), (36, 98), (2, 112)))), *panes(5, (8, 28), (44, 61, 78), 17, 14))

#: The doors. Maroon, dark timber, iron, gilt, posts.
CABIN_DOOR = (Patch(3, 0, 0, 8, 128), Patch(3, 120, 0, 128, 128), Patch(3, 0, 0, 128, 16))
LOW_DOOR = (*beams(4, ((-4, 4.5), (123.5, 132)), 0, 64), Patch(3, 4.5, 0, 7.5, 64), Patch(3, 120.5, 0, 123.5, 64), Patch(3, 0, 60, 128, 64))
SHIP_DOOR = (Patch(1, 8, 25, 119.5, 246), Patch(2, 0, 39, 55, 49), Patch(2, 0, 135, 36, 146), Patch(2, 0, 214, 53, 224),
             Patch(2, 64, 140, 128, 144))
