"""The dwarven pillars' texture pages: red enameled plates in copper frames, gilded rings with inlay, carved stone feet."""
from functools import partial
from pathlib import Path
from runpy import run_path

from relief import Layer, box, carved, every, less, mirrored, oval, polygon, rim, stroke, within
from scans import Stuff, surface

COPPER = Stuff("Metal017", relief=1.5, contrast=1.0, gloss=.55, hue=.3)
GOLD = Stuff("Metal007", .6, relief=1.8, contrast=1.1, gloss=.6)
ENAMEL = Stuff("PaintedMetal004", relief=1.6, contrast=.6, gloss=.4, hue=.3)
GEM = Stuff("Metal023", relief=.2, contrast=.4, gloss=.95, hue=.1)
MARBLE = Stuff("Marble012", relief=1.0, contrast=.9, gloss=.3, hue=.3)
STONE = Stuff("Rock030", relief=2.4, contrast=1.1, gloss=.14, hue=.3)
CARVED = Stuff("Rock058", relief=1.6, contrast=.9, gloss=.16, hue=.3)
RED, LIGHT, DARK, FRAME = (150, 48, 26), (172, 66, 36), (52, 15, 9), (176, 92, 56)
GILT, OLD_GILT, INLAY, BLUE = (150, 100, 40), (84, 56, 24), (118, 36, 17), (44, 50, 108)


def framed():
    """The square plate, alike from every side: a copper frame, and a cushion with an eye, a broken ring and a key in each corner."""
    cushion, eye = box(11, 13, 116, 117, 9), (64, 65)
    cross = every(stroke(11, (64, 10), (64, 120)), stroke(11, (8, 65), (120, 65)))
    key = every(stroke(4.4, (22, 48), (22, 24), (46, 24)), stroke(4.4, (32, 44), (32, 34), (42, 34)))
    return (Layer(less(box(-9, -9, 137, 137), box(4.5, 7.5, 123.5, 123.5, 3)), 5.0, COPPER, FRAME),
            Layer(oval(*eye, 7), 7.0, GEM, (60, 30, 40), dome=50.0), Layer(rim(oval(*eye, 13), 5), 6.5, COPPER, FRAME),
            Layer(less(rim(oval(*eye, 30), 6), cross), 4.8, ENAMEL, LIGHT), Layer(mirrored(mirrored(key, 64), 65, 1), 4.8, ENAMEL, LIGHT),
            Layer(cushion, 2.6, ENAMEL, RED, dome=16.0))


def tapered():
    """The leaning plate: its frame narrows upward, and its cushion ends in an arch and is split by a groove."""
    inner = polygon((18.5, 7), (65.5, 7), (79, 116), (75.5, 121), (8.5, 121), (5, 116))
    leaf = every(within(oval(42, 40, 24, 26), box(0, 0, 84, 42)), polygon((18, 40), (66, 40), (72, 108), (67, 113), (17, 113), (12, 108)))
    groove = every(stroke(3.6, (42, 26), (42, 100)), oval(42, 100, 4))
    ribs = mirrored(stroke(3.4, (30, 40), (25, 100)), 42)
    return (Layer(less(box(-9, -9, 93, 137), inner), 5.0, COPPER, FRAME),
            Layer(oval(42, 26, 5.5), 7.0, GEM, (60, 30, 40), dome=40.0),
            Layer(ribs, 2.6, ENAMEL, DARK, lift=-6.0, flat=True), Layer(less(leaf, groove), 4.2, ENAMEL, RED, dome=22.0))


def ring_band(low):
    """One gilded band from `low` down: its two moldings, a long inlaid ring, a round one set with blue stones, and studs."""
    middle = low + 30
    long, small = rim(oval(48, middle, 24, 12), 4.2), rim(oval(104, middle, 15, 15), 4.0)
    links = every(stroke(3.2, (-12, middle), (24, middle)), stroke(3.2, (72, middle), (89, middle)), stroke(3.2, (119, middle), (140, middle)))
    leaves = every(*(stroke(2.6, (x - 6, middle + side * 17), (x, middle + side * 10)) for x in (12, 82) for side in (-1, 1)))
    stones, studs = every(oval(104, middle, 6), oval(48, middle, 7, 4)), every(*(oval(x, middle + side * 15, 2.6) for x in (12, 80) for side in (-1, 1)))
    return (Layer(every(box(-9, low + 2, 137, low + 8.5), box(-9, low + 51.5, 137, low + 58)), 6.0, GOLD, GILT, dome=10.0),
            Layer(stones, 5.4, GEM, BLUE, dome=34.0), Layer(every(long, small), 5.0, ENAMEL, INLAY, dome=8.0),
            Layer(studs, 5.0, GEM, BLUE, dome=20.0, flat=True), Layer(every(links, leaves), 4.0, ENAMEL, INLAY, flat=True),
            Layer(box(-9, low + 11, 137, low + 49), 2.4, GOLD, OLD_GILT, lift=5.0))


def roundel():
    """The carved stone foot: a ring round a four-lobed knot, and a leaf in each corner."""
    ring, lobes = rim(oval(32, 33, 25.5), 3.0), every(*(rim(oval(32 + a, 33 + b, 9.5), 3) for a, b in ((-8, -8), (8, -8), (-8, 8), (8, 8))))
    leaf = mirrored(mirrored(polygon((3, 5), (13, 5), (9, 9), (7, 15), (3, 16)), 32), 33, 1)
    return (Layer(every(box(-9, 0, 73, 2.6), box(-9, 61.6, 73, 64.5)), 3.0, CARVED), Layer(oval(32, 33, 4.5), 4.6, CARVED, dome=30.0),
            Layer(ring, 4.0, CARVED), Layer(lobes, 3.0, CARVED, dome=10.0), Layer(leaf, 2.4, CARVED, dome=8.0))


def filigree():
    """The floor slab's plate: a gold frame that steps in round its right side, an S, a hook and two bars on red enamel."""
    frame = mirrored(every(stroke(3.4, (1, 6), (8, 5.5), (14, 3.4), (36, 3.4), (43, 6.6), (46.5, 11), (50, 11.5), (53, 15), (53, 21), (60, 21)), stroke(2.2, (47, 2.6), (60, 2.6))), 32, 1)
    bars = every(stroke(3.0, (2.2, -9), (2.2, 73)), stroke(2.4, (61, -9), (61, 73)), stroke(2.2, (10, 6), (10.5, 18), (7.6, 26), (7.8, 37), (10.5, 45), (10, 58)))
    signs = every(stroke(2.8, (32, 8.6), (26, 9.4), (22.6, 14), (21.8, 19), (25, 24), (28, 31)), stroke(2.4, (44.5, 9), (45, 12), (42, 15), (38, 18)),
                  stroke(2.6, (46.5, 28), (46.5, 36)), oval(24, 48, 5.4, 1.8))
    return (Layer(every(frame, bars, signs), 1.6, GOLD, (182, 128, 48), dome=8.0),)


def lattice():
    """The post's marble: a pierced frame round a sunk square, a band of rough stone, and the start of the next frame."""
    square, holes = box(17, 20, 53, 53), [oval(x, y, 4.6) for x in (24, 43) for y in (11, 64)] + [oval(x, y, 4.8, 5.4) for x in (8, 62) for y in (20, 41, 55)]
    knots = [polygon((x - 4, y), (x, y - 2.4), (x + 4, y), (x, y + 2.4)) for x in (8, 62) for y in (8, 30.5, 68)]
    lower = [oval(x, 135, 4.6) for x in (28, 47)] + [polygon((x - 5, 135), (x, 131), (x + 5, 135), (x, 139)) for x in (9, 65)]
    frame = less(every(box(-9, 3, 81, 73.4), box(-9, 126, 81, 153)), box(18.4, 21.4, 51.6, 51.6), *holes, *knots, *lower)
    return (Layer(rim(square, 3.0), 4.4, MARBLE, (150, 150, 158)), Layer(frame, 3.4, MARBLE, (166, 170, 186)), Layer(square, -2.0, CARVED, (98, 96, 92)))


def beast():
    """The verdigrised roundel's ring and the leaves in its corners; the beast stays in low relief."""
    leaf = mirrored(mirrored(polygon((6, 8), (30, 8), (20, 16), (13, 26), (6, 34)), 64), 64, 1)
    return (Layer(rim(oval(64, 62, 58), 5.5), 1.5, CARVED), Layer(leaf, 1.8, CARVED, dome=8.0, flat=True))


def medallion():
    """The arch's gilded shield: a rim, a dome in a rolled ring, four studs, a bow over it and the rune under it."""
    outline = polygon((48, -1), (97, 24), (97, 76), (46, 118), (-1, 76), (-1, 24))
    runes = every(stroke(2.2, (41, 103), (42, 87), (53, 87), (50, 103)), stroke(1.6, (11, 59), (12, 52), (17, 52), (16, 59)), stroke(1.6, (78, 50), (84, 54), (81, 59)))
    gold = (168, 102, 24)
    return (Layer(rim(outline, 5.0), 3.0, GOLD, gold, dome=4.0), Layer(oval(48.5, 51, 12, 12), 8.0, GOLD, (190, 122, 30), dome=40.0),
            Layer(rim(oval(48.5, 55, 28, 28), 7.0), 5.0, GOLD, (138, 76, 20), dome=16.0), Layer(rim(oval(48.5, 54, 19, 19), 3.0), 2.6, GOLD, gold, dome=6.0),
            Layer(every(*(oval(x, y, 3.0) for x, y in ((30, 26.5), (67, 26.5), (23, 81), (70, 81)))), 3.4, GOLD, gold, dome=14.0),
            Layer(stroke(1.8, (31, 24), (38, 19), (48.5, 17.5), (59, 19), (66, 24)), 1.6, GOLD, gold, dome=3.0), Layer(runes, -1.4, GOLD, (52, 26, 8)))


LAYERS = {"21_3": medallion(), "283_4": filigree(), "236_1": lattice(), "283_0": beast(), "224_1": framed(), "224_2": tapered(), "238_0": ring_band(1) + ring_band(197), "283_3": roundel()}


def drawn(stem, ground, **how):
    """The page `stem` with its own layers, looked up here so a worker can paint it."""
    return carved(stem, ground, LAYERS[stem], **how)


def from_bridge(page):
    """A page the dwarven bridge draws as well."""
    return run_path(str(Path(__file__).resolve().parents[1] / "dwarven_bridge/pages.py"))["SKINS"][page]()


SKINS = {"21_3": partial(drawn, "21_3", GOLD, color=(176, 104, 24), scale=12), "224_1": partial(drawn, "224_1", ENAMEL, color=DARK), "224_2": partial(drawn, "224_2", ENAMEL, color=DARK),
         "238_0": partial(drawn, "238_0", STONE, blur=1.0, form=1.0), "283_3": partial(drawn, "283_3", CARVED, scale=16, blur=4.0),
         "283_5": partial(surface, "283_5", CARVED, blur=4.0),
         "223_0": partial(surface, "223_0", STONE, blur=1.2, form=1.2), "223_1": partial(surface, "223_1", STONE, blur=1.2, form=1.2),
         "231_0": partial(from_bridge, "231_0"),
         "237_0": partial(surface, "237_0", STONE, blur=1.2, form=.8),
         "283_4": partial(drawn, "283_4", ENAMEL, color=(104, 34, 14), scale=16), "236_1": partial(drawn, "236_1", STONE, blur=3.0, form=.6),
         "283_0": partial(drawn, "283_0", CARVED, blur=2.0, form=1.6), "225_0": partial(surface, "225_0", STONE, blur=1.2, form=1.6),
         **{page: partial(surface, page, STONE, blur=1.4, form=1.3) for page in ("220_0", "220_1", "230_0", "244_0", "236_0", "283_6")}}
