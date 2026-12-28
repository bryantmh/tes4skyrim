"""The necromancers' texture pages: demon faces and scrollwork in green stone, brick, roof tiles, horn and pale slabs."""
from functools import lru_cache, partial

import numpy as np

from building import Fitting
from compose import Piece, Set, composed, row
from mold import Mold, demon, foliage, molded, weathered
from overhaul_build import source_image
from relief import Layer, box, carved, every, less
from scans import Stuff, surface
from skins import source_pixels

STONE = Stuff("Rock030", relief=2.2, contrast=1.1, gloss=.14, hue=.3)
CARVED = Stuff("Concrete034", relief=2.0, contrast=1.5, gloss=.16, hue=.3)
SLAB = Stuff("Concrete034", relief=1.6, contrast=1.2, gloss=.2, hue=.2)
HORN = Stuff("Wood062", .7, relief=2.6, contrast=1.3, gloss=.3, hue=.3, turn=90.0)
PALE = (132, 146, 130)
BRICKS = {"270_7": (*row(-15.5, 15, -2.5, 40, 84, 125.5), *row(15, 46.5, 19, 62, 105, 147), *row(46.5, 79.5, -2.5, 41, 84, 125.5),
                    *row(79.5, 110.5, 19, 61.5, 105, 147)),
          "270_6": tuple(piece for at, top in enumerate(range(38, 230, 32))
                         for piece in (row(top, top + 32, 19, 61, 104, 147) if at % 2 else row(top, top + 32, -2.5, 40, 82, 125.5)))
          + row(230, 262, -2.5, 40, 82, 125.5)}

#: The long walls of the isle: the rows their blocks lie in, and the edges of the blocks in every other row.
WALLS = {"266_0": (6, 37, 68, 99, 134), "266_1": (4, 36, 70, 102, 134, 166, 197, 228, 260), "266_2": (-6, 44, 80, 120, 122)}
EDGES = ((10, 53, 97, 138), (32, 75, 118, 160))
BRICKS |= {page: tuple(piece for at, (top, bottom) in enumerate(zip(tops, tops[1:])) if bottom - top > 5 for piece in row(top, bottom, *EDGES[at % 2])) for page, tops in WALLS.items()}
PANEL = Piece(15, 14, 113, 112)


def frieze(mold, top, tall):
    """A band of paired scrolls round an upright leaf spray, `tall` source pixels high; it repeats every 128."""
    half, middle = mold.fold(64), top + tall / 2
    foliage(mold, (64, top + 2, 132, top + tall - 2), .36 * tall, 34, 64, 3)
    half.scroll(96, middle, .43 * tall, 1, 200, high=.9)
    half.scroll(80, middle + .1 * tall, .26 * tall, -1, 20, 1.2, .8, leaves=2)
    for turn, long in ((-90, .5), (-55, .46), (-25, .38), (35, .32)):
        half.leaf(64, top + .82 * tall, turn, long * tall, .1 * tall, .1 * tall)
    for turn in (150, 205, -70):
        half.leaf(128, middle + .1 * tall, turn, .42 * tall, .09 * tall, .08 * tall)
    half.ball(128, middle, .1 * tall, .1 * tall, .12 * tall)


@lru_cache(None)
def mold_of(stem):
    """The sculpted relief of a page, in source pixels."""
    mold = Mold(*source_image(stem).size)
    MOLDS[stem](mold)
    left, top, right, bottom, amount = PAINTED[stem]
    light = source_pixels(source_image(stem)).mean(-1)
    inside = np.zeros_like(light)
    inside[top:bottom, left:right] = 1
    weathered(mold, np.where(inside > 0, light, light[inside > 0].mean()), amount)
    return mold


def face_page(mold):
    """The great frieze: a demon among leaves between two bands of scrolls."""
    half = mold.fold(64)
    foliage(mold, (76, 36, 132, 110), 12, 70, 64, 5)
    frieze(mold, 1, 23)
    half.strand(((-6, 30), (134, 30)), 3.2, 1.0)
    half.scroll(108, 58, 14, 1, 150, high=1.0)
    half.scroll(113, 90, 15, -1, 210, high=1.0)
    for y, turn, long in ((104, 15, 24), (99, -12, 26), (108, 40, 16)):
        half.leaf(74, y, turn, long, 5.5, 3.0)
    for x, turn in ((67, 80), (75, 66), (82, 52)):
        half.leaf(x, 94, turn, 19, 5, 3.4)
    demon(mold, 64, 66, 62)
    half.strand(((-6, 116), (134, 116)), 2.4, 1.0)
    for x in range(8, 128, 16):
        mold.ball(x, 123.5, 6.5, 4, 2.6)


def frieze_page(mold):
    """The brick page's narrow band of scrolls."""
    frieze(mold, 1, 28)
    mold.strand(((-6, 33), (134, 33)), 2.6, 1.0)


def cornice(mold):
    """The crypt's cornice: rings and crossing stems over a row of small scrolls."""
    half = mold.fold(70)
    foliage(mold, (70, 60, 134, 114), 8, 90, 70, 6)
    for x, y, size in ((70, 74, 9), (134, 48, 9)):
        half.strand([(x + size * np.cos(a), y + size * np.sin(a)) for a in np.linspace(0, 2 * np.pi, 14)], 2.0, 1.0)
        half.ball(x, y, .5 * size, .5 * size, 3.0)
    half.strand(((58, 104), (70, 92), (84, 78), (100, 62), (118, 58), (134, 66)), (1.6, 2.2, 2.4, 2.2, 1.8, 1.4), 1.0)
    half.strand(((74, 66), (80, 54), (82, 44), (77, 38)), (2.4, 2.4, 1.8, .5), 1.1)
    half.scroll(104, 86, 15, 1, 230, high=1.0)
    half.scroll(92, 107, 8, -1, 250, 1.3, leaves=3)
    half.scroll(112, 108, 7.5, 1, 250, 1.3, leaves=3)
    half.scroll(128, 100, 9, -1, 200, 1.3, leaves=3)
    for x, y, turn in ((88, 60, -70), (98, 54, -40), (112, 50, -60), (74, 106, 20), (72, 98, -20), (120, 78, 60)):
        half.leaf(x, y, turn, 13, 3.4, 2.2)


def crypt_panel(mold):
    """The sunken panels round the crypt's walls: a demon's head between scrolls."""
    half = mold.fold(65)
    foliage(mold, (72, 35, 113, 59), 5, 60, 65, 7)
    half.scroll(97, 47, 12, 1, 170, high=.9)
    half.scroll(80, 50, 8, -1, 20, 1.2, .9, leaves=3)
    half.leaf(110, 38, 20, 9, 2.6, 1.8)
    half.leaf(110, 56, -20, 9, 2.6, 1.8)
    demon(mold, 65, 46, 22, .8)


def pavilion_panel(mold):
    """The pavilion's panels: a demon's head between two broad scrolls."""
    half = mold.fold(62)
    foliage(mold, (72, 15, 113, 47), 7, 50, 62, 8)
    half.scroll(93, 31, 14.5, 1, 190, high=.9, leaves=6)
    for x, y, turn in ((112, 18, 40), (113, 44, -40), (76, 46, 30), (108, 47, 200)):
        half.leaf(x, y, turn, 10, 2.8, 1.8)
    demon(mold, 62, 30, 30, .8)


def seal(mold):
    """The crypt door's round seal: a horned face, its horns, whiskers and fangs reaching to a double ring."""
    half = mold.fold(128)
    ring = np.linspace(-np.pi / 2, np.pi / 2, 24)
    for size, wide in ((61, 3.2), (52, 2.4)):
        half.strand([(128 + size * np.cos(a), 87 + size * np.sin(a)) for a in ring], wide, .9)
    for angle in np.arange(-84, 90, 9.4):
        half.ball(128 + 56.6 * np.cos(np.radians(angle)), 87 + 56.6 * np.sin(np.radians(angle)), 2, 2, 1.8)
    for line, wide in ((((132, 74), (146, 62), (160, 56), (166, 46)), 5.5), (((136, 80), (152, 70), (170, 66), (184, 70)), 5.5), (((140, 92), (152, 90), (164, 94), (172, 88)), 4.5),
                       (((136, 98), (146, 106), (152, 118), (166, 124)), 5.0), (((132, 104), (136, 116), (134, 130), (130, 137)), 4.2)):
        half.strand(line, wide * np.array((1, .95, .6, .1)), .9)
    for x, y, turn in ((156, 80, 20), (150, 108, 10), (142, 54, -70), (158, 106, -30)):
        half.leaf(x, y, turn, 12, 3.4, 2.0)
    demon(mold, 128, 86, 46, .75)
    mold.high[:] -= 3 * (np.abs(mold.x - 128) < .9) * (mold.high > .1)


MOLDS = {"270_8": face_page, "270_6": frieze_page, "269_0": cornice, "269_1": crypt_panel, "271_9": pavilion_panel, "269_5": seal}
#: Where on each page the source's own carving is kept as worn detail (left, top, right, bottom), and how deep in pixels.
PAINTED = {"270_8": (0, 0, 128, 128, 1.6), "270_6": (0, 0, 128, 36, .8), "269_0": (0, 34, 128, 117, .9), "269_1": (15, 31, 115, 63, .6),
           "271_9": (9, 10, 115, 52, .7), "269_5": (64, 22, 192, 152, .7)}
RAILS = (Layer(every(box(-9, -2, 137, 5), box(-9, 77, 137, 82)), 4.0, CARVED, dome=8.0), Layer(every(box(-9, 6.5, 137, 12), box(-9, 84, 137, 95)), 2.6, CARVED, dome=4.0))
LAYERS = {"269_4": RAILS, "269_1": (*RAILS, Layer(less(box(9, 25, 121, 69), box(14, 30, 116, 64)), 2.6, CARVED, dome=8.0), Layer(box(14, 30, 116, 64), -3.0, CARVED)),
          "271_9": (Layer(less(box(3, 4, 122, 58), box(8, 9, 116, 53)), 3.0, CARVED, dome=8.0), Layer(box(8, 9, 116, 53), -3.0, CARVED)),
          "269_0": (Layer(box(-9, 118, 137, 123), 3.0, CARVED, dome=8.0), Layer(box(-9, 29, 137, 32.5), 2.4, CARVED, dome=6.0)),
          "269_5": (Layer(every(box(-9, -9, 126.8, 265, 3), box(129.2, -9, 265, 265, 3)), 2.0, SLAB, lift=7.0),)}


def bricked(stem):
    """Rough green bricks with deep joints."""
    laid = Set(BRICKS[stem], STONE, lift=12.0, corner=5.0, bevel=9.0, ragged=4.0, gap=5.0, hewn=5.0, keep=.5)
    band = (Set((Piece(-20, -3, 150, 31), Piece(-20, 31, 150, 37.5)), CARVED, lift=6.0, corner=3.0, bevel=6.0, keep=0.0, paint=(46, 56, 45)),)
    return composed(stem, [laid, *(band if stem == "270_6" else ())], CARVED, fill=(16, 20, 15))


def drawn(stem, ground, **how):
    """The page `stem` with its own layers, looked up here so a worker can paint it."""
    return carved(stem, ground, LAYERS.get(stem, ()), **how)


def sculpted(stem, painter, pale=PALE, **how):
    """A painted page with its mold worked in."""
    return molded(painter(stem), mold_of(stem), pale, **how)


def walled(stem):
    """The isle walls' long blocks, laid nearly dry."""
    return composed(stem, [Set(BRICKS[stem], STONE, lift=10.0, corner=5.0, bevel=8.0, ragged=3.5, gap=4.0, hewn=5.0, keep=.6)], CARVED, fill=(18, 24, 18))


#: The arches and turrets are parted by real joints between their courses; the long walls carry theirs in relief.
FITTINGS = {"266_2": Fitting(0.0, holes=((tuple(Piece(-1, top - 1.5, 129, top + 1.5) for top in (44, 80, 121)), 4.0),)), "266_3": Fitting(0.0, holes=(((PANEL,), 10.0),))}
SKINS = {**{page: partial(walled, page) for page in WALLS}, "266_3": partial(surface, "266_3", STONE, blur=2.0, form=.8), "270_8": partial(sculpted, "270_8", partial(drawn, ground=CARVED, color=(84, 94, 82)), (158, 160, 152)),
         "270_6": partial(sculpted, "270_6", bricked, (124, 130, 120)), "270_7": partial(bricked, "270_7"),
         "269_0": partial(sculpted, "269_0", partial(drawn, ground=CARVED, color=(84, 104, 85)), (136, 156, 136)),
         "269_1": partial(sculpted, "269_1", partial(drawn, ground=CARVED, blur=5.0, form=.5), (120, 140, 120)),
         "269_4": partial(drawn, "269_4", CARVED, blur=5.0, form=.5), "269_2": partial(surface, "269_2", CARVED, blur=5.0, form=.5),
         "271_9": partial(sculpted, "271_9", partial(drawn, ground=CARVED, color=(58, 66, 58)), (104, 116, 102)),
         "269_5": partial(sculpted, "269_5", partial(drawn, ground=SLAB, blur=1.2, form=.9), (170, 170, 168)),
         "267_5": partial(surface, "267_5", SLAB, blur=1.6, form=.45), "270_1": partial(surface, "270_1", STONE, blur=2.0, form=.8),
         "271_5": partial(surface, "271_5", STONE, blur=1.0, form=.9), "271_6": partial(surface, "271_6", STONE, blur=2.0, form=.4),
         "271_3": partial(surface, "271_3", HORN, blur=4.0), "260_3": partial(surface, "260_3", HORN, blur=4.0)}
