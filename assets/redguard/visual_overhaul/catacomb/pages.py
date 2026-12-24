"""The catacomb pillars' texture pages, redrawn: carved lattice, inlaid zigzags, blind arches, tiles and beading."""
from functools import partial

import numpy as np

from overhaul_build import source_image
from scans import Stuff, aged, cut, leveled, surface
from skins import Skin, noise, source_pixels, step

SLATE = Stuff("Concrete034", relief=2.2, contrast=1.5, gloss=.3, hue=.2)
STONE = Stuff("Travertine009", relief=1.2, contrast=.9, gloss=.35, hue=.2)
GLAZE = Stuff("Concrete034", .6, relief=.4, contrast=.5, gloss=.65, hue=.2)
ROCK = Stuff("Rock030", relief=1.8, contrast=.9, gloss=.12)
SAND = Stuff("Plaster003", relief=2.0, contrast=1.3, gloss=.12)
GRAVE = Stuff("Rock030", relief=1.5, contrast=.6, gloss=.12, hue=.3)


class Page:
    """A page being drawn in source pixels: layers of color and height over a ground."""

    def __init__(self, stem, stuff, color, scale=8, seed=0):
        """Start with `stuff` in `color` (0..255); `scale` texels are drawn per source pixel."""
        self.pixels, self.seed = source_pixels(source_image(stem)), seed
        self.shape = tuple(n * scale for n in self.pixels.shape[:2])
        self.y, self.x = (np.mgrid[:self.shape[0], :self.shape[1]] + .5) / scale
        tone, self.relief = cut(stuff, self.shape, seed, tiling=True)
        self.color = tone * np.array(color, float) / 255
        self.height, self.gloss = np.zeros(self.shape), np.full(self.shape, stuff.gloss, np.float32)

    def lay(self, depth, color, lift, stuff=STONE, soft=.5, dome=0.0):
        """Lay `stuff` in `color` where `depth` (source pixels inside its outline) is above zero, `lift` texels high.

        Its edge slopes over `soft` pixels and it is `dome` texels higher in the middle.
        """
        cover = step(-.12, .12, depth)
        tone, relief = cut(stuff, self.shape, self.seed + 5, tiling=True)
        self.color += (tone * np.array(color, float) / 255 - self.color) * cover[..., None]
        self.height += lift * step(-soft / 2, soft / 2, depth) + dome * (1 - np.exp(-np.clip(depth, 0, None) / 1.5))
        self.relief += (relief - self.relief) * cover
        self.gloss += (stuff.gloss - self.gloss) * cover

    def every(self, wide, tall, x=0.0, y=0.0):
        """(across, down) from the nearest of the points that repeat every `wide` and `tall` pixels from (x, y)."""
        across, down = (np.mod(a - b + c / 2, c) - c / 2 for a, b, c in ((self.x, x, wide), (self.y, y, tall)))
        return across, down

    def band(self, top, bottom):
        """The depth inside a stripe across the page."""
        return np.minimum(self.y - top, bottom - self.y)

    def finished(self):
        """The aged skin, as bright as its source."""
        height = self.height + self.relief
        return leveled(Skin(aged(self.color, height, self.seed), height, self.gloss), self.pixels)


def box(across, down, wide, tall):
    """The depth inside a rectangle of half sizes `wide` and `tall`."""
    return np.minimum(wide - np.abs(across), tall - np.abs(down))


def lattice():
    """The carved screen: jeweled eight-petal flowers linked by square studs, under a row of merlons."""
    page = Page("208_1", SLATE, (14, 17, 16))
    screen = page.band(15, 116)
    across, down = page.every(19.9, 19.9, 13.8, 26.0)
    turn, out = np.arctan2(down, across), np.hypot(across, down)
    petals = 7.9 + 1.4 * np.cos(8 * turn) - out
    page.lay(np.minimum(petals, screen), (150, 153, 160), 16, soft=1.2, dome=6)
    page.lay(np.minimum(4.6 - out, screen), (52, 50, 56), -7, soft=1.0)
    page.lay(np.minimum(3.5 - out, screen), (92, 34, 30), 5, GLAZE, 1.0, dome=9)
    for x, y in ((9.95, 0), (0, 9.95)):
        across, down = page.every(19.9, 19.9, 13.8 + x, 26.0 + y)
        page.lay(np.minimum((3.1 - np.abs(across) - np.abs(down)) * .75, screen), (132, 135, 142), 13, soft=1.0, dome=5)
    page.lay(page.band(-5, 10), (44, 46, 66), 8, SLATE)
    across, _ = page.every(16, 128, 8.6)
    page.lay(np.minimum(9.4 - page.y, (.5 + .62 * page.y - np.abs(across)) * .85), (165, 167, 172), 10, dome=4)
    for top, bottom in ((11.6, 15.6), (115.4, 119.6)):
        page.lay(page.band(top, bottom), (146, 147, 153), 16, soft=1.0, dome=6)
    page.lay(page.band(122, 140), (48, 52, 74), 10, SLATE)
    return page.finished()


def zigzags():
    """Dark slate with two sets of three inlaid bone zigzags."""
    page = Page("208_3", SLATE, (36, 38, 50))
    wave = np.abs(page.every(16, 256)[0]) / 8
    for middle in (41, 57.5, 74, 146, 163, 179.5):
        depth = (2.2 - np.abs(page.y - middle - 6 * wave)) * .8
        page.lay(depth + .9, (18, 20, 27), -5, SLATE)
        page.lay(depth, (176, 172, 168), 11, soft=.8, dome=4)
    return page.finished()


def arches():
    """Blue moldings over rows of small blind arches."""
    page = Page("208_6", SLATE, (62, 69, 94), 16)
    page.lay(page.band(-4, 14.4), (24, 26, 33), -14, SLATE)
    for top, bottom, color in ((2.2, 4.6, (50, 54, 70)), (6.6, 9.2, (66, 72, 98)), (11.4, 13.0, (46, 50, 66))):
        page.lay(page.band(top, bottom), color, 16, SLATE, 1.2, dome=6)
    for row, shift in ((25.5, 0), (42.0, 8), (58.5, 0)):
        across, down = np.mod(page.x + shift, 16) - 8, page.y - row
        arch = np.where(down < -2, 5.6 - np.hypot(across, down + 2), np.minimum(5.6 - np.abs(across), 6.4 - down))
        page.lay(arch + 1.5, (78, 86, 114), 9, SLATE, .8)
        page.lay(arch, (22, 22, 29), -26, SLATE, 1.6)
        page.lay(np.minimum(arch - 2.2, 3.5 - np.abs(down - 1)), (44, 42, 50), 12, SLATE, 1.6, dome=7)
    return page.finished()


def arched_panels(page, low, high, shift, pointed):
    """A row of framed panels, amber and green in turn, each with a small flower."""
    for turn, (field, flower) in enumerate((((104, 82, 40), (142, 112, 62)), ((22, 52, 48), (132, 60, 66)))):
        across, down = page.every(32, 64, 16 * turn + shift, (low + high) / 2 + 1)
        top = low + (.09 * across ** 2 if pointed else 0)
        panel = np.minimum(4.7 - np.abs(across), np.minimum(page.y - top, high - page.y))
        page.lay(panel + 1.7, (92, 104, 134), 7, GLAZE, .6, dome=3)
        page.lay(panel, field, -6, GLAZE, .7, dome=4)
        page.lay((2.3 + .7 * np.cos(5 * np.arctan2(down, across)) - np.hypot(across, down)) * .8, flower, 5, GLAZE, .6, dome=4)


def tilework():
    """Glazed tiles: two rows of arched panels, a chain of diamonds between them, checks at the edges."""
    page = Page("208_7", GLAZE, (34, 50, 64), 16)
    arched_panels(page, 10, 24.5, 16, False)
    arched_panels(page, 38, 55, 0, True)
    across, down = page.every(16, 64, 0, 31.2)
    chain = 4.6 - np.abs(across) * .62 - np.abs(down)
    page.lay(chain, (116, 122, 148), 8, GLAZE, .6, dome=3)
    page.lay(chain - 2.2, (40, 74, 78), -4, GLAZE, .6, dome=4)
    for top, bottom in ((3.6, 6.6), (57.2, 60.2)):
        page.lay(page.band(top, bottom), (112, 118, 146), 9, GLAZE, .6, dome=4)
    across, _ = page.every(4, 64, 1)
    for low, high in ((-3, 2.6), (61, 67)):
        page.lay(np.minimum(1.35 - np.abs(across), page.band(low, high)), (118, 124, 150), 6, GLAZE, .5, dome=3)
    return page.finished()


def beading():
    """Two strings of red glass beads beside a strip of small green and tan checks."""
    page = Page("208_8", SLATE, (58, 32, 32), 16)
    page.lay(np.maximum(1.2 - page.x, page.x - 28.6), (34, 31, 30), 12, SLATE)
    for middle in (8.4, 23.4):
        page.lay(4.9 - np.abs(page.x - middle), (48, 24, 26), -6, SLATE)
        across, down = page.x - middle, page.every(32, 8, 0, 4)[1]
        page.lay(4.05 - np.hypot(across, down * 1.03), (138, 66, 72), 6, GLAZE, 1.0, dome=22)
    strip = np.minimum(page.x - 13.2, 18.6 - page.x)
    page.lay(strip + .7, (38, 33, 22), 6, SLATE)
    odd = (np.floor(page.x / 1.8) + np.floor(page.y / 2)) % 2
    tile = np.minimum(box(np.mod(page.x, 1.8) - .9, np.mod(page.y, 2) - 1, .78, .86), strip)
    for kind, color in enumerate(((86, 88, 52), (128, 108, 68))):
        page.lay(np.where(odd == kind, tile, -1), color, 7, GLAZE, .4, dome=3)
    return page.finished()


def panels():
    """Rough stone with a band of framed panels let into it."""
    page = Page("206_7", ROCK, (70, 55, 36), 16)
    page.lay(page.band(15.5, 48), (24, 20, 17), -8, ROCK, 1.0)
    for low, high, frame, field in ((2, 18.4, (74, 58, 42), (112, 88, 62)), (21.5, 65.5, (62, 84, 106), (196, 188, 158)),
                                    (68.5, 84, (62, 50, 38), (100, 80, 56)), (87.5, 126, (112, 60, 36), (34, 48, 66))):
        depth = box(page.x - (low + high) / 2, page.y - 32, (high - low) / 2, 11.2)
        page.lay(depth, frame, 12, GLAZE, .8, dome=4)
        page.lay(depth - 3.4, (30, 26, 22), -9, GLAZE, .6)
        page.lay(depth - 4.2, field, 11, STONE, .6, dome=4)
    for low, high in ((16, 19.6), (44.2, 47.6)):
        page.lay(page.band(low, high), (158, 146, 112), 15, STONE, .8, dome=5)
    return page.finished()


def carnelian(size=512):
    """The oval stones: clouded orange carnelian."""
    cloud, fleck = noise((size, size), (5, 7), 6, 3, .62), noise((size, size), (17, 13), 5, 4, .7)
    pale = np.clip(cloud, -1, 1)[..., None] * (.20, .15, .09) + np.clip(fleck, 0, 1)[..., None] * (.10, .12, .10)
    color = (pale + (.60, .29, .09)) * (1 - .35 * step(.2, .9, -fleck)[..., None])
    return Skin(np.clip(color, 0, 1), 1.5 * fleck, np.full((size, size), .7, np.float32))


def ruby(size=256):
    """The red gem: deep red glass with a little cloud in it."""
    cloud = noise((size, size), (4, 4), 5, 6, .55)
    color = np.array((.50, .015, .012)) * (1 + .5 * np.clip(cloud, -1, 1.4))[..., None]
    return Skin(np.clip(color, 0, 1), .4 * cloud, np.full((size, size), .9, np.float32))


def bead_glass(size=256):
    """The torch plate's beads: dusky red glass, clouded and scratched."""
    cloud = noise((size, size), (5, 5), 4, 8, .6)
    color = np.array((.46, .17, .19)) * (1 + .22 * np.clip(cloud, -1, 1.2))[..., None]
    return Skin(np.clip(color, 0, 1), .5 * cloud, np.full((size, size), .8, np.float32))


def medallions():
    """Cream stone cut with an eight-sided frame round a dished disc."""
    page = Page("208_4", STONE, (150, 134, 106))
    across, down = np.abs(page.x - 64), np.abs(page.y - 64)
    frame = np.minimum(np.minimum(51.5 - across, 51.5 - down), (77 - across - down) * .707)
    page.lay(frame + 4.5, (104, 90, 68), -5, STONE, 1.0)
    page.lay(frame + 2.6, (172, 154, 124), 9, STONE, 1.2, dome=4)
    page.lay(frame - 1.5, (108, 92, 70), -7, STONE, .8)
    page.lay(frame - 3.4, (196, 172, 140), 12, STONE, 1.6, dome=6)
    out = np.hypot(page.x - 64, page.y - 64)
    page.lay(34 - out, (112, 95, 72), -14, STONE, 1.6)
    page.lay(2.2 - np.abs(out - 31), (182, 160, 130), 12, STONE, 1.2, dome=5)
    page.lay(26 - out, (158, 138, 108), 9, STONE, 3.0, dome=9)
    across, down = np.mod(page.x, 128), np.mod(page.y, 128)
    for line in (across - down, across + down - 128):
        page.lay(np.minimum(1.1 - np.abs(line) * .707, -frame - 5), (100, 86, 64), -6, STONE, .8)
    return page.finished()


def bordered():
    """A rough slab of dark stone in a frame of small dark-eyed tiles."""
    page = Page("208_5", ROCK, (76, 76, 80))
    edge = np.minimum.reduce([page.x, 128 - page.x, page.y, 128 - page.y])
    page.lay(11.6 - edge, (22, 24, 22), -10, SLATE, 1.4)
    strip = np.minimum(edge - 1.4, 9.4 - edge)
    along = np.where(np.minimum(page.y, 128 - page.y) < np.minimum(page.x, 128 - page.x), page.x, page.y)
    tile = np.minimum(strip, 2.45 - np.abs(np.mod(along, 5.565) - 2.78))
    page.lay(tile, (142, 146, 146), 10, GLAZE, .7, dome=3)
    page.lay(np.minimum(tile - 1.0, 1.4 - np.abs(edge - 5.4)), (28, 58, 58), -5, GLAZE, .6)
    return page.finished()


def slate(stem):
    """Dressed slate, without the medallion some of its pages show."""
    return Page(stem, SLATE, (52, 53, 64)).finished()


SKINS = {
    "208_0": partial(slate, "208_2"), "208_2": partial(slate, "208_2"), "208_10": partial(slate, "208_10"),
    "208_4": medallions, "208_5": bordered, "208_1": lattice, "208_3": zigzags, "208_6": arches, "208_7": tilework, "208_8": beading, "206_7": panels,
    "carnelian": carnelian, "glass": bead_glass, "210_9": ruby,
    "206_5": partial(surface, "206_5", STONE, blur=.8, form=.5), "205_0": partial(surface, "205_0", SAND, blur=4.0),
    "208_9": partial(surface, "208_9", SAND, blur=4.0, scale=16), "210_7": partial(surface, "210_7", GRAVE, blur=1.2),
    "210_5": partial(surface, "210_5", GRAVE, blur=1.6, form=.6), "210_8": partial(surface, "210_8", GRAVE, blur=1.6, form=.6),
    "210_6": partial(surface, "210_6", GRAVE, blur=3.0, scale=16), "210_10": partial(surface, "210_10", GRAVE, blur=3.0, scale=16),
    "210_11": partial(surface, "210_11", GRAVE, blur=4.0)}
