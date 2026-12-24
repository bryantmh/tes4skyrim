"""The Empire's banners as embroidered cloth: the dragon in its diamond, on the red and blue fields the source paints."""
from PIL import Image, ImageDraw
import numpy as np
from scipy.interpolate import splev, splprep
from scipy.ndimage import distance_transform_edt
from shapely.affinity import affine_transform
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

from scans import Stuff, cut
from skins import Skin, blend, grime, noise, step

CLOTH = Stuff("Fabric030", 1.4, relief=1.0, contrast=.9, gloss=.08)
RED, WINE, NAVY, BLUE, GOLD, SCARLET = (.33, .035, .022), (.17, .022, .018), (.022, .026, .115), (.045, .055, .26), (.62, .37, .11), (.60, .085, .040)


def tapered(line, wide):
    """A stroke along `line`, as wide at each of its points as `wide` says."""
    spots = [Point(p).buffer(w / 2, 8) for p, w in zip(line, wide)]
    return unary_union([unary_union(pair).convex_hull for pair in zip(spots, spots[1:])])


def mirrored(shape, middle):
    """`shape` turned over left to right about the line x = `middle`."""
    return Polygon([(2 * middle - x, y) for x, y in shape.exterior.coords])


def dragon():
    """The dragon of the Imperial seal, about its own middle: head up, neck and body in an S, a folded wing on either side."""
    line, wide = np.array(((2, 32), (-4.4, 26), (-6.6, 19), (-2, 12.4), (4, 7), (5.6, .6), (1.6, -5), (-3, -9), (-2.6, -14))), (7, 6, 5.4, 4.9, 4.7, 4.4, 4.0, 3.5, 3.0)
    bend, places = splprep(line.T, s=0)[0], np.linspace(0, 1, 40)
    body = tapered(np.column_stack(splev(places, bend)), np.interp(places, np.linspace(0, 1, 9), wide))
    head = Polygon(((-4.4, -12.4), (-4.2, -17), (-1.4, -27), (-.3, -18.6), (4.4, -15.8), (1.0, -13.6), (-1, -11.4)))
    left = tapered(((-9.4, 30), (-11.4, 22), (-11.2, 13), (-9.6, 4), (-7.6, -3)), (3.4, 3.2, 2.8, 2.0, .4))
    right = tapered(((9.6, 30), (11.4, 22), (11.4, 13), (10, 4), (8.6, -4)), (3.4, 3.2, 2.8, 2.0, .4))
    claws = [tapered(((side * 10.8, y), (side * 7.6, y + 4.4)), (2.0, .5)) for side, y in ((-1, 6), (1, 11), (1, 19))]
    return unary_union([body, head, left, right, *claws])


def seal(middle, whole):
    """The diamond round the dragon: a pointed ring, its foot solid; `whole` adds the split tail below."""
    x = middle
    left = Polygon(((x - 1.6, 21), (x - 5, 18), (x - 27.4, 76), (x - 27.4, 86), (x - 20, 104), (x, 109), (x, 84), (x - 14.6, 84), (x - 14.6, 70), (x - 11, 50), (x - 6.4, 34)))
    parts = [left, mirrored(left, x), Polygon(((x, 5), (x + 3.4, 11.6), (x, 18.4), (x - 3.4, 11.6)))]
    if whole:
        tail = Polygon(((x - 18, 107), (x - 1.4, 111), (x - 4.4, 124), (x - 3, 140), (x - 1, 158), (x - 6.4, 150), (x - 11, 132)))
        parts += [tail, mirrored(tail, x)]
    return unary_union(parts)


def lozenge(x, y, wide, tall):
    """An upright diamond."""
    return Polygon(((x, y - tall), (x + wide, y), (x, y + tall), (x - wide, y)))


class Canvas:
    """A page `size` source texels large, painted `scale` times as fine."""

    def __init__(self, size, scale, seed):
        """Cloth all over, not yet dyed."""
        self.scale, self.shape = scale, (size[1] * scale, size[0] * scale)
        self.tone, self.relief = cut(CLOTH, self.shape, seed)
        self.color, self.height = np.zeros((*self.shape, 3)), self.relief.copy()
        self.seed = seed

    def mask(self, shape):
        """How far each pixel lies inside `shape`, in pixels; 0 outside."""
        image = Image.new("L", self.shape[::-1])
        draw = ImageDraw.Draw(image)
        for part in getattr(shape, "geoms", [shape]):
            draw.polygon([(x * self.scale, y * self.scale) for x, y in part.exterior.coords], fill=255)
            for hole in part.interiors:
                draw.polygon([(x * self.scale, y * self.scale) for x, y in hole.coords], fill=0)
        return distance_transform_edt(np.asarray(image) > 127)

    def dye(self, shape, paint):
        """Color the cloth itself inside `shape`."""
        self.color = blend(self.color, paint, step(0, 1.5, self.mask(shape)))

    def stitch(self, shape, paint, high=7.0, outline=None):
        """Embroider `shape`: satin stitches lying across it, raised, with a corded edge."""
        far = self.mask(shape)
        inside = step(0, 1.6, far)
        down, across = np.mgrid[:self.shape[0], :self.shape[1]]
        thread = .5 + .5 * np.sin((across * .55 + down * .84) * 1.05 + 2.2 * noise(self.shape, (9, 9), 3, self.seed + 5))
        satin = np.array(paint) * (.82 + .30 * thread)[..., None]
        self.color = blend(self.color * (1 - .45 * np.exp(-distance_transform_edt(far == 0) / 3.0) * (far == 0))[..., None], satin, inside)
        self.height += inside * (high * step(0, 9, far) + 1.4 * thread)
        if outline is not None:
            cord = step(5.6, 4.0, far) * inside
            self.color = blend(self.color, np.array(outline) * (.8 + .35 * thread)[..., None], cord)
            self.height += 2.4 * cord

    def finished(self, dirt=.3):
        """The page: sun-faded, soiled in broad patches."""
        fade = 1 + .16 * noise(self.shape, (3, 5), 4, self.seed + 9)
        worn = self.color * self.tone * fade[..., None]
        worn = blend(worn, worn.mean(-1, keepdims=True) * (1.05, .95, .82), np.clip(.10 + .10 * fade, 0, 1))
        return grime(Skin(np.clip(worn, 0, 1), self.height, np.full(self.shape, .1, np.float32)), dirt, self.seed + 3)


def frame(wide, tall, thick):
    """The border strip round a page."""
    return Polygon(((0, 0), (wide, 0), (wide, tall), (0, tall)), [((thick, thick), (wide - thick, thick), (wide - thick, tall - thick), (thick, tall - thick))])


def banner(scale=9):
    """150_1: the long banner with its forked tail."""
    page, middle = Canvas((116, 224), scale, 31), 58
    page.dye(Polygon(((0, 0), (116, 0), (116, 224), (0, 224))), WINE)
    page.dye(Polygon(((8, 6), (108, 6), (58, 74))), NAVY)
    page.dye(Polygon(((0, 224), (0, 178), (26, 146), (36, 108), (80, 108), (90, 146), (116, 178), (116, 224))), BLUE)
    for side in (-1, 1):
        for low, bend, wide in ((82, 82, 3.0), (121, 121, 3.0)):
            page.stitch(LineString(((middle + side * 58, low), (middle + side * 24, bend))).buffer(wide / 2, cap_style=2), (.10, .10, .32), 3.0)
        curve = [(middle + side * (22 + 34 * t ** 1.5), 118 + 52 * t) for t in np.linspace(0, 1, 12)]
        page.stitch(LineString(curve).buffer(1.6), GOLD, 4.0)
        page.stitch(LineString([(x + side * 4, y - 5) for x, y in curve]).buffer(.9), (.10, .10, .32), 3.0)
        for x, y, wide, tall in ((30, 18, 3.6, 9), (46, 52, 3.8, 9), (42.6, 130, 6.6, 19)):
            page.stitch(lozenge(middle + side * x, y, wide, tall), SCARLET, 5.0, GOLD)
        for turn in (-.42, 0, .42):
            page.stitch(tapered([(middle + side * (30 + r * np.cos(turn)), 101 + r * np.sin(turn)) for r in (0, 9, 18)], (2.6, 3.0, .6)), SCARLET, 3.4)
        page.stitch(Point(middle + side * 30, 176).buffer(9).difference(Point(middle + side * 30, 176).buffer(7)), GOLD, 3.4)
        page.stitch(lozenge(middle + side * 30, 176, 2.6, 5.6), SCARLET, 4.0)
        page.stitch(lozenge(middle + side * 46, 186, 2.4, 7.0), SCARLET, 4.0)
    page.stitch(unary_union([seal(middle, True), move(dragon(), middle, 56)]), SCARLET, 9.0, GOLD)
    page.stitch(frame(116, 224, 5), RED, 7.0)
    page.stitch(LineString(((-2, 221), (58, 165.5), (118, 221))).buffer(3.6, cap_style=2, join_style=2), GOLD, 7.0)
    return page.finished()


def move(shape, x, y, size=1.0):
    """`shape` with its middle at (x, y), `size` as large."""
    return affine_transform(shape, (size, 0, 0, size, x, y))


def beast(x, y, side):
    """A small running beast facing right (1) or left (-1)."""
    body = Polygon(((-6, -1.6), (4, -2.4), (7, -5), (8.4, -2), (5, 1.4), (-6, 1.6)))
    legs = [Polygon(((a, 0), (a + 2, 0), (a + 2, 5), (a + .4, 5))) for a in (-5.4, 2.4)]
    whole = unary_union([body, *legs])
    return Polygon([(x + side * a, y + b) for a, b in whole.exterior.coords])


def ensign(scale=8):
    """150_0: the ensign flown outdoors, the seal standing on its lower edge between rows of small beasts."""
    page = Canvas((172, 104), scale, 47)
    page.dye(Polygon(((0, 0), (172, 0), (172, 104), (0, 104))), BLUE)
    for x, y in ((15, 18), (15, 52), (15, 84), (141, 18), (141, 84)):
        page.stitch(Point(x, y).buffer(9.4), WINE, 2.6)
        page.stitch(lozenge(x, y, 4, 10), SCARLET, 5.0, GOLD)
    for row in range(5):
        for side in (-1, 1):
            page.stitch(beast(80 + side * (24 + 5.4 * row), 22.4 + 18 * row, -side), (.40, .08, .15), 3.4)
    page.stitch(move(unary_union([seal(0, False), move(dragon(), 0, 56)]), 80, 6, .92), SCARLET, 8.0, GOLD)
    page.stitch(frame(172, 104, 2.6), (.30, .05, .10), 6.0)
    page.stitch(LineString(((168, -2), (145.6, 52), (168, 106))).buffer(1.8, cap_style=2, join_style=2), (.30, .05, .10), 6.0)
    return page.finished(.35)


def strap(scale=8):
    """150_2: the plain red cloth a small banner hangs by, a blue band near its top."""
    page = Canvas((64, 128), scale, 53)
    page.dye(Polygon(((0, 0), (64, 0), (64, 128), (0, 128))), RED)
    page.stitch(Polygon(((0, 20), (64, 20), (64, 32), (0, 32))), NAVY, 4.0, (.16, .05, .16))
    page.stitch(frame(64, 140, 2.4), WINE, 5.0)
    return page.finished()
