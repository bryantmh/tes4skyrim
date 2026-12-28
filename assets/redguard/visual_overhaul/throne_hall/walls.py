"""The throne hall's walls: glazed mosaics, green marble under carved terracotta friezes, and the lion in glazed brick."""
from functools import lru_cache, partial

import numpy as np

from building import Fitting
from compose import Piece, Set, composed, row
from joinery import material
from throne_hall.lion import lion
from mold import Mold, molded
from relief import Layer, box, carved, every, oval, polygon, rim
from scans import Stuff, surface, tiled
from skins import Skin, step

PLASTER = Stuff("PaintedPlaster006", .7, relief=1.6, contrast=.8, hue=.1)
MARBLE = Stuff("Rock030", .8, relief=.5, contrast=.7, gloss=.5, hue=.3)
CLAY = Stuff("Rock051", .7, relief=1.4, contrast=.8, gloss=.15, hue=.2)
GLAZE = Stuff("Concrete034", .6, relief=.8, contrast=.6, gloss=.6, hue=.2)
ROUGH = Stuff("Plaster003", relief=4.0, contrast=1.8, hue=.1)
EARTH = Stuff("Ground048", .8, relief=5.0, contrast=1.2, gloss=.08, hue=.3)
COBALT, RUST, TAWNY = (22, 74, 122), (152, 98, 66), (196, 136, 90)
#: The dome's plaster fields between its tiled ribs, as corners on each page.
FIELDS = {"114_1": (((60, 18), (60, 105), (11, 105)), ((70, 18), (118, 104), (70, 105))), "114_2": (((27, -4), (100, -4), (121, 116), (8, 116)),), "114_3": (((20, 36), (24, 54), (16, 54)),),
          "114_4": (((60, 17), (60, 77), (24, 83)), ((69, 17), (106, 85), (69, 77)), ((14, 103), (25, 94), (60, 86), (60, 116)), ((69, 86), (100, 92), (113, 104), (69, 116)))}


def strip(top, bottom):
    """A band across the page."""
    return box(-9, top, 137, bottom)


def paisley(x):
    """The curled leaf between two flowers of the tile frieze: (its rim, its field, its heart)."""
    round_ = [(x - .5 + 5.4 * np.cos(t), 18.6 + 5.4 * np.sin(t)) for t in np.linspace(-.25, 1.12 * np.pi, 14)]
    outline = polygon(*round_, (x - 4.6, 13), (x - 1.4, 9.4), (x + 2.4, 7.6), (x + 5.4, 8.6), (x + 2.6, 10.4), (x + 2, 13))
    return rim(outline, 1.5), outline, oval(x - .5, 18.6, 1.9, 2.4)


def flower(x):
    """An eight-petaled flower of the tile frieze."""
    return every(oval(x, 16, 4.6), *(oval(x + 5.4 * np.cos(t), 16 + 5.4 * np.sin(t), 2.5) for t in np.radians(range(0, 360, 45))))


FLOWERS, CURLS = (-12, 26, 64, 102, 140), (7, 45, 83, 121)
LAYERS = {
    "127_6": (Layer(every(*(oval(x, 16, 2.4) for x in FLOWERS), *(paisley(x)[2] for x in CURLS)), .3, GLAZE, (170, 112, 62), lift=4.0, flat=True, wear=0),
              Layer(every(*(flower(x) for x in FLOWERS), *(paisley(x)[0] for x in CURLS)), .3, GLAZE, (198, 200, 204), lift=5.0, flat=True, wear=0),
              Layer(every(*(paisley(x)[1] for x in CURLS)), .2, GLAZE, (44, 60, 100), lift=3.0, flat=True, wear=0), Layer(strip(5, 27), 1.0, GLAZE, (20, 50, 86), lift=3.0, wear=0),
              Layer(strip(-9, 5), 4.0, PLASTER, (212, 210, 206), lift=8.0, dome=4.0), Layer(strip(27, 31), 3.0, CLAY, (104, 66, 44), lift=8.0, dome=4.0)),
    "125_0": (Layer(every(*(oval(x, 235, 13, 7) for x in (32, 96)), *(oval(x + a, 235 + b, 3) for x in (32, 96) for a in (-18, 18) for b in (-7, 7))), 1.4, CLAY, (130, 112, 98), lift=8.0, dome=8.0),
              Layer(every(*(rim(box(x - 25, 221, x + 25, 249), 2.6) for x in (32, 96))), 1.6, CLAY, (112, 100, 92), lift=6.0), Layer(strip(209, 215), 5.0, CLAY, (104, 82, 66), lift=9.0, dome=4.0),
              Layer(strip(215, 260), 2.4, CLAY, (74, 58, 48), lift=6.0)),
    **{page: (Layer(every(*(polygon(*field) for field in fields)), -2.2, PLASTER, (176, 118, 74), lift=8.0),) for page, fields in FIELDS.items()}}


def fan(mold, x, y, size, high=1.0):
    """A palmette standing at (x, y): seven leaves spread over a pair of curling stems."""
    for turn in np.linspace(-165, -15, 7):
        mold.leaf(x, y, turn, size, .17 * size, .16 * size * high)
    for hand in (-1, 1):
        mold.scroll(x + hand * .72 * size, y - .02 * size, .42 * size, hand, 90 + 80 * hand, 1.1, 1.1, leaves=2)
    mold.ball(x, y, .16 * size, .16 * size, .18 * size)


@lru_cache(None)
def frieze(page):
    """The mold of a marble wall's terracotta frieze: palmettes over a key pattern, or roundels in a running scroll over daisies."""
    mold = Mold(128, 256)
    if page == "129_2":
        for x in (-21.3, 21.3, 64, 106.7, 149.3):
            fan(mold, x, 24, 18)
        for x in np.arange(-8, 136, 8):
            mold.strand([(x, 36), (x, 31.5), (x + 5, 31.5), (x + 5, 34), (x + 2.4, 34)], .7, 1.1)
        edges = (2.4, 28.6, 38.2)
    else:
        for number, x in enumerate(np.arange(-19.2, 150, 25.6)):
            turn = np.linspace(0, 2 * np.pi, 33)
            for radius, wide in ((7.6, 1.2), (4.0, .8)):
                mold.strand(np.column_stack([x + radius * np.cos(turn), 41 + radius * np.sin(turn)]), wide, 1.1)
            mold.ball(x, 41, 2.0, 2.0, 1.6)
            way = 1 if number % 2 else -1
            mold.strand([(x - 12.8, 41 + 11 * way), (x - 6, 41 + 10 * way), (x, 41 + 9.4 * way), (x + 6, 41 + 10 * way), (x + 12.8, 41), (x + 12.8, 41 - 11 * way)][:5], 1.1, 1.1)
            for turn_ in (-130, -90, -50):
                mold.leaf(x + 12.8, 41 + 5 * way, -turn_ * way, 9, 2.0, 1.6)
        for x in np.arange(0, 129, 16):
            for turn in range(0, 360, 60):
                mold.leaf(x, 68, turn, 4.4, 1.3, 1.1)
            mold.ball(x, 68, 1.2, 1.2, 1.2)
        edges = (22, 27, 57, 61, 75)
    for y in edges:
        mold.strand([(-6, y), (40, y), (90, y), (134, y)], 1.2, 1.0)
    return mold


def banded(base, mold, spans, pale=(230, 180, 142), dark=1.8, strong=1.6):
    """`base` with the carved terracotta of `mold` in place of its rows `spans`, in source pixels."""
    down = (np.arange(len(base.color)) + .5) / 8
    inside = sum(step(top, top + .4, down) * step(bottom, bottom - .4, down) for top, bottom in spans)[:, None]
    clay = material(CLAY, RUST, 4, max(base.height.shape))
    clay = Skin(*(field[:base.height.shape[0], :base.height.shape[1]] for field in (clay.color, clay.height, clay.gloss)))
    worked = molded(clay, mold, pale, dark, strong)
    return Skin(base.color * (1 - inside[..., None]) + worked.color * inside[..., None], base.height * (1 - inside) + (worked.height + 5) * inside, (base.gloss * (1 - inside) + .16 * inside).astype(np.float32))


def marble(page):
    """Veined green marble with its carved terracotta frieze."""
    return banded(surface(page, MARBLE, blur=3.0, form=.1), frieze(page), ((-5, 39),) if page == "129_2" else ((18, 77),))


def vault(page):
    """A panel of the dome: tawny plaster between ribs of blue tile."""
    scale = 16 if page == "114_3" else 8
    fields, tiles = carved(page, PLASTER, LAYERS[page], COBALT, scale), tiled("113_6", "palace00", 8, 64, 8)
    shape = fields.height.shape
    rows, cols = (np.arange(n) % m for n, m in zip(shape, (64, 512)))
    down, across = (np.mgrid[:shape[0], :shape[1]] + .5) / scale
    inside = step(-.2, .2, every(*(polygon(*field) for field in FIELDS[page]))(across, down))
    pick, share = np.ix_(rows, cols), inside[..., None]
    plaster = fields.color * np.array(TAWNY) / 255 / ((fields.color * share).sum((0, 1)) / share.sum())
    return Skin(np.clip(plaster, 0, 1) * share + tiles.color[pick] * (1 - share), fields.height * inside + tiles.height[pick] * (1 - inside), (fields.gloss * inside + .6 * (1 - inside)).astype(np.float32))


def drawn(page):
    """A plastered page with what stands on it."""
    return carved(page, PLASTER if page == "127_6" else ROUGH, LAYERS[page], None, 8, 9.0, form=.4, bright=1.0)


FINE_TILES = {"113_0": (128, 128), "113_2": (128, 128), "114_6": (64, 128), "113_7": (128, 64), "113_5": (64, 64)}
#: The red floorboards of the cellars: each one's edges and where its joint lies.
BOARDS = tuple(Piece(left, joint + shift, right, joint + shift + 128) for left, right, joint in ((0, 13.4, 108), (13.4, 31, 83), (31, 47.6, 38), (47.6, 64.6, 97), (64.6, 77.6, 43), (77.6, 94.6, 65), (94.6, 111.6, 102), (111.6, 128, 33)) for shift in (-128, 0))
SKINS = {"119_14": partial(composed, "119_14", [Set(BOARDS, Stuff("Wood067", .8, relief=2.4, contrast=1.05, gloss=.2, hue=.25), corner=1.0, ragged=1.4, bevel=4.0, gap=4.0, lift=7.0, keep=.8)], EARTH, blur=4.0, fill=(18, 9, 6)), **{page: partial(tiled, page, "palace00", *count, 16 if page in ("113_5", "113_7") else 8, 1.0, 3.0) for page, count in FINE_TILES.items()}, **{page: partial(vault, page) for page in FIELDS},
         **{page: partial(marble, page) for page in ("129_2", "129_4")}, **{page: partial(drawn, page) for page in ("127_6", "125_0")}, "129_1": lion,
         "112_1": partial(surface, "112_1", PLASTER, blur=8.0), "125_1": partial(surface, "125_1", ROUGH, blur=9.0, form=.5), "119_9": partial(surface, "119_9", EARTH, blur=6.0),
         "125_3": partial(surface, "125_3", Stuff("Wood067", .8, relief=2.4, contrast=1.1, gloss=.15, hue=.2, turn=90.0), scale=16, blur=1.0), "125_4": partial(surface, "125_4", Stuff("Wood067", .8, relief=2.4, contrast=1.1, gloss=.15, hue=.2, turn=90.0), scale=16, blur=2.0)}
FITTINGS = {"129_2": Fitting(0.0, ((row(-5, 39, -20, 150), 3.0), (row(26, 31, -20, 150), 4.0))), "129_4": Fitting(0.0, ((row(18, 77, -20, 150), 3.0), (row(18, 24, -20, 150), 5.0), (row(56, 62, -20, 150), 4.0)))}
