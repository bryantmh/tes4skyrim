"""The Empire's banners as embroidered cloth: the dragon in its diamond, on the red and blue fields the source paints."""
from functools import lru_cache
from io import BytesIO

import cv2
from PIL import Image, ImageDraw
import numpy as np
from scipy.ndimage import distance_transform_edt
from shapely.affinity import affine_transform
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

from asset_convert.sources.skyrim_assets import get_asset_bytes
from scans import Stuff, cut
from skins import Skin, blend, grime, noise, step

#: The sail the seal is traced from, how red its cloth is at least where the gray dye ends, and the smallest piece kept.
SAIL, DYED, LEAST = "textures/dungeons/ships/shipimperialcloth01.dds", .42, 400
CLOTH = Stuff("Fabric030", 1.4, relief=1.0, contrast=.9, gloss=.08)
RED, WINE, NAVY, BLUE, GOLD, SCARLET = (.33, .035, .022), (.17, .022, .018), (.022, .026, .115), (.045, .055, .26), (.62, .37, .11), (.60, .085, .040)


def tapered(line, wide):
    """A stroke along `line`, as wide at each of its points as `wide` says."""
    spots = [Point(p).buffer(w / 2, 8) for p, w in zip(line, wide)]
    return unary_union([unary_union(pair).convex_hull for pair in zip(spots, spots[1:])])


@lru_cache(None)
def traced():
    """The Imperial dragon seal of Skyrim's ship sails, traced: its middle across at 0, its top at 0, 1 tall, y down."""
    sail = cv2.GaussianBlur(np.asarray(Image.open(BytesIO(get_asset_bytes(SAIL))).convert("RGB"), np.float32), (0, 0), 2.6)
    redness = cv2.resize(1 - sail[..., 1] / (sail[..., 0] + 1), None, fx=4, fy=4, interpolation=cv2.INTER_CUBIC)
    lines, tree = cv2.findContours((redness < DYED).astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    rings = [Polygon(line[:, 0]).buffer(0) for line in lines if len(line) > 40]
    holes = [link[3] >= 0 for line, link in zip(lines, tree[0]) if len(line) > 40]
    shape = unary_union([ring for ring, hole in zip(rings, holes) if not hole]).difference(unary_union([ring for ring, hole in zip(rings, holes) if hole]))
    whole = max(getattr(shape.buffer(24), "geoms", [shape.buffer(24)]), key=lambda part: part.area)
    shape = unary_union([part for part in getattr(shape, "geoms", [shape]) if part.within(whole) and part.area > LEAST]).buffer(-3).buffer(6).buffer(-3).simplify(.8)
    left, top, right, foot = shape.bounds
    return affine_transform(shape, (1 / (foot - top), 0, 0, 1 / (foot - top), -(left + right) / 2 / (foot - top), -top / (foot - top)))


def seal(x, top, tall):
    """The dragon in its diamond, `tall` high from `top` down, about the middle `x`."""
    return affine_transform(traced(), (tall, 0, 0, tall, x, top))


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
    page.stitch(seal(middle, 7, 148), SCARLET, 9.0, GOLD)
    page.stitch(frame(116, 224, 5), RED, 7.0)
    page.stitch(LineString(((-2, 221), (58, 165.5), (118, 221))).buffer(3.6, cap_style=2, join_style=2), GOLD, 7.0)
    return page.finished()



def beast(x, y, side):
    """A small running beast facing right (1) or left (-1)."""
    body = Polygon(((-6, -1.6), (4, -2.4), (7, -5), (8.4, -2), (5, 1.4), (-6, 1.6)))
    legs = [Polygon(((a, 0), (a + 2, 0), (a + 2, 5), (a + .4, 5))) for a in (-5.4, 2.4)]
    whole = unary_union([body, *legs])
    return Polygon([(x + side * a, y + b) for a, b in whole.exterior.coords])


def ensign(scale=8):
    """150_0: the ensign flown outdoors, the whole seal between rows of small beasts, where the source cuts it off at the lower edge."""
    page = Canvas((172, 104), scale, 47)
    page.dye(Polygon(((0, 0), (172, 0), (172, 104), (0, 104))), BLUE)
    for x, y in ((15, 18), (15, 52), (15, 84), (141, 18), (141, 84)):
        page.stitch(Point(x, y).buffer(9.4), WINE, 2.6)
        page.stitch(lozenge(x, y, 4, 10), SCARLET, 5.0, GOLD)
    for row in range(5):
        for side in (-1, 1):
            page.stitch(beast(80 + side * (33.5 + 3.2 * row), 22.4 + 18 * row, -side), (.40, .08, .15), 3.4)
    page.stitch(seal(80, 6, 92), SCARLET, 8.0, GOLD)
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
