"""The king's chamber's pages: small glazed tiles in rows round panels of marble, and its tall window."""
from dataclasses import replace
from functools import partial

import numpy as np

from compose import Piece, Set, composed
from overhaul_build import source_image
from relief import Layer, box, carved, every, rim, within
from scans import Stuff, smooth_colors, tiled
from skins import Skin, enlarge, source_pixels, step

GLAZE = Stuff("Concrete034", .6, relief=.8, contrast=.5, gloss=.6, hue=.2)
GROUT = Stuff("Concrete034", .6, relief=1.0, contrast=.6, gloss=.2, hue=.2)
MARBLE = Stuff("Rock030", .8, relief=.4, contrast=.8, gloss=.6, hue=.5)
GLASS = Stuff("Concrete034", .9, relief=.7, contrast=.2, gloss=.8, hue=0)
LEAD = Stuff("Metal023", .5, relief=1.0, contrast=.6, gloss=.4, hue=.1)
TILE = {"lift": 5.0, "corner": .8, "bevel": 2.0, "ragged": .6, "gap": -1.0, "keep": 1.0}
#: How far in from a page's edge the rows of its tiled border lie: (from, to, spacing along the row).
ROWS = ((1, 3, 6), (4, 6, 6), (7, 9, 3), (10, 12, 3), (13, 15, 3), (16, 18, 6), (19, 21, 6))
SIZES = {"116_1": (128, 128), "116_2": (128, 256), "116_3": (128, 128), "116_0": (128, 256)}
GAPS = {"116_1": (74, 94, 84), "116_2": (70, 90, 80), "116_3": (120, 164, 130)}
#: Where the lead bars of the window stand and lie.
UPRIGHT, LEVEL = (33.5, 53, 72.5, 92), (56.5, 92, 129, 165, 202)


def border(wide, tall):
    """Every tile of the border of a page `wide` by `tall`."""
    tiles = []
    for near, far, pitch in ROWS:
        for start in range(near, wide - near, pitch):
            end = min(start + pitch - 1, wide - near)
            tiles += [Piece(start, near, end, far), Piece(start, tall - far, end, tall - near)]
        for start in range(near + pitch, tall - near - pitch, pitch):
            end = min(start + pitch - 1, tall - near)
            tiles += [Piece(near, start, far, end), Piece(wide - far, start, wide - near, end)]
    return tuple(tile for tile in tiles if tile.right > tile.left and tile.bottom > tile.top)


def panel(page):
    """A field of marble in its tiled border."""
    wide, tall = SIZES[page]
    fields = tuple(Piece(x, y, x + 41.8, y + 41.8) for x in (22.2, 64) for y in (22.2, 64)) if page == "116_1" else (Piece(22.2, 22.2, wide - 22.2, tall - 22.2),)
    pixels = source_pixels(source_image(page, "palace00"))
    usual = tuple(255 * pixels[22:tall - 22, 22:wide - 22].mean((0, 1)))
    laid = composed(page, [Set(border(wide, tall), GLAZE, **TILE), Set(fields, MARBLE, paint=usual, lift=3.0, corner=.5, bevel=3.0, ragged=.8, gap=1.0, vary=0.0)], GROUT, blur=6.0, fill=GAPS[page], folder="palace00")
    down, across = (np.mgrid[:tall * 8, :wide * 8] + .5) / 8
    inside, veins = step(-.1, .1, box(22, 22, wide - 22, tall - 22)(across, down))[..., None], smooth_colors(pixels, 1.2)
    shade = laid.color.mean(-1, keepdims=True)
    stone = np.dstack([enlarge(veins[..., i], laid.height.shape) for i in range(3)]) * 1.2 * shade / ((shade * inside).sum() / inside.sum())
    return replace(laid, color=np.clip(laid.color * (1 - inside) + stone * inside, 0, 1))


def panes(x, y):
    """Distance inside the window's lights."""
    return box(22, 22, 106, 234)(x, y)


def window():
    """The window: small leaded panes, brightest in the middle, that shine by themselves."""
    framed = composed("116_0", [Set(border(128, 256), GLAZE, **TILE)], GROUT, blur=6.0, fill=(58, 72, 66), folder="palace00")
    bars = every(rim(box(21, 21, 107, 235), 2.0), *(box(x - 1.1, 21, x + 1.1, 235) for x in UPRIGHT), *(box(21, y - 1.1, 107, y + 1.1) for y in LEVEL))
    leaded = carved("116_0", GLASS, (Layer(bars, .8, LEAD, (70, 78, 82), lift=6.0, dome=5.0, wear=.1),), (190, 190, 190), 8, 5.0)
    sky = smooth_colors(source_pixels(source_image("116_0", "palace00")), 5.0)
    down, across = (np.mgrid[:2048, :1024] + .5) / 8
    lit = step(-.2, .2, panes(across, down))
    color = framed.color * (1 - lit[..., None]) + leaded.color / .75 * np.dstack([enlarge(sky[..., i], lit.shape) for i in range(3)]) * lit[..., None]
    shine = lit * step(.2, -.2, bars(across, down))
    return Skin(color, framed.height * (1 - lit) + leaded.height * lit, (framed.gloss * (1 - lit) + leaded.gloss * lit).astype(np.float32), color * shine[..., None])


#: What the model shows of the window: its lights sunk in the frame, the lead over them.
WINDOW = (Layer(within(box(21, 21, 107, 235), every(rim(box(21, 21, 107, 235), 2.0), *(box(x - 1.1, 0, x + 1.1, 256) for x in UPRIGHT), *(box(0, y - 1.1, 128, y + 1.1) for y in LEVEL))), -1.6, LEAD), Layer(box(21, 21, 107, 235), -2.6, GLASS))
FINE = {"117_1": (128, 256), "113_3": (128, 128), **dict.fromkeys(("113_11", "113_12", "113_13", "113_14"), (64, 256)), "117_2": (64, 128), "113_10": (64, 128)}
SKINS = {**{page: partial(panel, page) for page in ("116_1", "116_2", "116_3")}, "116_0": window, "116_7": partial(tiled, "116_7", "palace00", bright=1.0, fine=1.6), **{page: partial(tiled, page, "palace00", *count, 8, 1.0, 3.0) for page, count in FINE.items()}}
