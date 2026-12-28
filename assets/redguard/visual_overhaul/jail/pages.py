"""The jail's pages: mossy squared stone, the arch of its passages, and the wrought gratings in its floors."""
from dataclasses import replace
from functools import partial

import numpy as np

from catacomb_rooms.pages import borrowed
from compose import Cut, Piece, Set, composed
from joinery import material
from overhaul_build import source_image
from relief import Layer, box, carved, every, oval, polygon, rim, stroke, within
from scans import Stuff, smooth_colors, surface
from skins import Skin, enlarge, source_pixels

STONE = Stuff("Rock030", .8, relief=3.4, contrast=1.1, gloss=.14, hue=.6)
MORTAR = Stuff("Ground048", .6, relief=3.0, contrast=1.0, gloss=.06, hue=.2)
ROCK = Stuff("Rock051", .8, relief=2.6, contrast=1.0, gloss=.14, hue=.3)
RUST = Stuff("Metal023", .6, relief=2.0, contrast=.9, gloss=.35, hue=.35)
BOARDS = Stuff("Wood067", .8, relief=3.0, contrast=1.2, gloss=.12, hue=.3, turn=90.0)
VIEW = Stuff("PaintedPlaster006", .7, relief=.5, contrast=.3, gloss=.05, hue=0)
HEWN = {"corner": 5.0, "ragged": 4.0, "bevel": 7.0, "gap": 13.0, "lift": 12.0, "keep": .7, "hewn": 5.0}
#: Where the stones of the four courses end, and where each course begins, in source pixels of one repeat.
ENDS, TOPS = ((15, 45, 84, 114), (63, 127), (44, 86), (63, 127)), range(-18, 270, 32)
ARCH = (((54, 101), (75, 101), (72, 122), (56, 122)), ((33, 114), (53, 106), (55, 123), (41, 130)), ((20, 127), (32, 115), (40, 131), (30, 144)), ((9, 144), (19, 129), (29, 146), (23, 156)), ((1, 165), (8, 146), (22, 157), (18, 169)),
        ((1, 167), (18, 171), (16, 184), (1, 184)), ((1, 187), (16, 187), (16, 220), (1, 220)), ((1, 222), (16, 222), (16, 256), (1, 256)))
ARCH += tuple(tuple((129 - x, y) for x, y in reversed(stone)) for stone in ARCH[1:])
MOUTH = tuple(corner for corner in ((16, 254), (16, 184), (18, 170), (23, 156), (30, 144), (41, 130), (55, 123), (64, 122), (74, 123), (88, 130), (99, 144), (106, 156), (111, 170), (113, 184), (113, 254)))


def stones(width):
    """The squared stones of a wall `width` pixels wide."""
    found = []
    for number, top in enumerate(TOPS):
        ends = [x + 128 * lap for lap in range(-1, width // 128 + 1) for x in ENDS[number % 4]]
        found += [Piece(left, top, right, top + 32) for left, right in zip(ends[:-1], ends[1:]) if right > -9 and left < width + 9]
    return tuple(found)


def joints(width):
    """The seams between those stones, as a shape."""
    lines = [box(-9, top - 1.6, width + 9, top + 1.6) for top in TOPS]
    lines += [box(x + 128 * lap - 1.7, top, x + 128 * lap + 1.7, top + 32) for number, top in enumerate(TOPS) for lap in range(width // 128) for x in ENDS[number % 4]]
    return every(*lines)


def stained(skin, page, plain):
    """`skin` with the moss and rust of `page`, and the light and soot it has over the bare wall `plain`."""
    pixels, bare = source_pixels(source_image(page)), source_pixels(source_image(plain))
    bare = np.tile(bare, (1, pixels.shape[1] // bare.shape[1], 1))
    broad, usual = smooth_colors(pixels, 5.0), smooth_colors(bare, 5.0)
    moss = np.clip((smooth_colors(pixels, 1.6) + .03) / (broad + .03), .6, 1.7)
    light = np.clip((broad + .02) / (usual + .02), .2, 5.0) * moss
    return replace(skin, color=np.clip(skin.color * np.dstack([enlarge(light[..., i], skin.height.shape) for i in range(3)]), 0, 1))


def masonry(page):
    """A wall of mossy squared stone, each cut and worn on its own, under what lies on `page`."""
    laid = composed("70_9", [Set(stones(128), STONE, **HEWN)], MORTAR, blur=7.0, fill=(20, 20, 14))
    lap = (1, source_image(page).width // 128)
    return stained(Skin(np.tile(laid.color, (*lap, 1)), np.tile(laid.height, lap), np.tile(laid.gloss, lap)), page, "70_9")


def passage():
    """The arch of a passage set over the same masonry, black within."""
    arch = composed("70_16", [Set(stones(128), STONE, **HEWN), Set((Cut(MOUTH),), MORTAR, paint=(3, 4, 3), lift=-20.0, corner=1.0, bevel=2.0, ragged=1.0),
                              Set(tuple(Cut(stone) for stone in ARCH), STONE, **{**HEWN, "gap": 3.0, "lift": 18.0, "corner": 3.0})], MORTAR, blur=5.0, fill=(20, 20, 14))
    return stained(arch, "70_16", "70_16")


def star(x, y, size, wide):
    """Wrought strapwork round (x, y): a ring, an eight-pointed star and quarter rings from the corners."""
    turn = np.radians(np.arange(8) * 135 + 22.5)
    points = [(x + 1.06 * size * np.cos(t), y + 1.06 * size * np.sin(t)) for t in (*turn, turn[0])]
    corners = every(*(rim(oval(x + a * size, y + b * size, size), wide) for a in (-1, 1) for b in (-1, 1)))
    ring, inside = rim(oval(x, y, .72 * size), wide), box(x - size, y - size, x + size, y + size)
    return within(inside, every(stroke(wide, *points), ring, corners, rim(oval(x, y, .3 * size), wide)))


def grating(scale):
    """The layers of the page's gratings: one, or four at half the size."""
    middles, half = ((64, 64),) if scale == 1 else ((32, 32), (96, 32), (32, 96), (96, 96)), 64 * scale
    frames = every(*(rim(box(x - half, y - half, x + half, y + half), 5 * scale) for x, y in middles), *(rim(box(x - .8 * half, y - .8 * half, x + .8 * half, y + .8 * half), 3.4 * scale) for x, y in middles))
    return (Layer(frames, 1.4, RUST, (118, 74, 52), lift=7.0, dome=4.0, wear=.3), Layer(every(*(star(x, y, .77 * half, 2.8 * scale) for x, y in middles)), 1.0, RUST, (106, 66, 46), lift=6.0, dome=4.0, flat=True, wear=.3))


GRATES = {**dict.fromkeys(("70_1", "70_17"), grating(1)), **dict.fromkeys(("70_4", "70_6"), grating(.5))}
DEEP = Layer(polygon(*MOUTH), -14.0, MORTAR, (3, 4, 3))
LAYERS = {**GRATES, **{page: (Layer(joints(width), -2.2, MORTAR),) for page, width in (("70_9", 128), ("70_5", 128), ("70_8", 128), ("70_3", 128), ("276_0", 256))}, "70_16": (DEEP, Layer(every(*(polygon(*stone) for stone in ARCH)), 3.0, STONE))}


def grate(page):
    """A wrought grating over the dark."""
    return carved(page, RUST, GRATES[page], (13, 15, 11), 8, 6.0)


SKINS = {**{page: partial(masonry, page) for page in ("70_9", "70_5", "70_8", "70_3")}, "276_0": partial(masonry, "276_0"), "70_16": passage, **{page: partial(grate, page) for page in GRATES},
         "70_11": partial(surface, "70_11", BOARDS, blur=2.0, joints=3.0), "70_0": partial(surface, "70_0", VIEW, blur=.7), "266_4": partial(surface, "266_4", ROCK, blur=3.0, form=.7), "266_2": partial(borrowed, "necropolis/pages.py", "266_2"),
         "262_2": partial(borrowed, "ngasta_halls/pages.py", "262_2"), **{page: partial(borrowed, "town/pages.py", page) for page in ("16_7", "132_1", "131_0")}, "148_12": partial(surface, "148_12", RUST, scale=16, blur=2.0),
         "fff667": partial(material, VIEW, (255, 246, 103), 1), "b1c3ff": partial(material, VIEW, (177, 195, 255), 1), "b87453": partial(material, STONE, (184, 116, 83), 1)}
