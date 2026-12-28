"""Sculpted pages: scrollwork, leaves and faces modeled as a height field on a page, for its model and its texture alike.

A Mold is drawn in source pixels, its heights too. `molded` puts it into a painted Skin and `lay_mold` into the model.
See: docs/commentary/assets_redguard_visual_overhaul.md#sculpted-pages
"""
import numpy as np
from scipy.ndimage import gaussian_filter, zoom
from scipy.spatial import cKDTree

from building import welded
from cage_sculpt import spline
from inlay import read_field
from refine import halve
from relief import on_one_page
from setpiece import add_faces, pinned
from skins import Skin

#: Mold samples per source pixel.
FINE = 4


class Mold:
    """Heights over a page `wide` by `tall` source pixels, zero where nothing is modeled."""

    def __init__(self, wide, tall):
        """An empty page."""
        self.y, self.x = (np.mgrid[:tall * FINE, :wide * FINE] + .5) / FINE
        self.high = np.zeros_like(self.x)

    def fold(self, middle):
        """The same page with everything right of `middle` mirrored to its left."""
        twin = object.__new__(Mold)
        twin.x, twin.y, twin.high = middle + np.abs(self.x - middle), self.y, self.high
        return twin

    def near(self, low, high):
        """The indices of the samples in the box from `low` to `high` (x, y), a little wider."""
        inside = (self.x > low[0] - 1) & (self.x < high[0] + 1) & (self.y > low[1] - 1) & (self.y < high[1] + 1)
        return np.flatnonzero(inside)

    def raise_to(self, height, near, soft=.5):
        """Blend heights in at the samples `near`: the higher of the two, their meeting rounded over `soft`."""
        old = self.high.flat[near]
        gap = np.clip(.5 + (height - old) / (2 * soft), 0, 1)
        self.high.flat[near] = old + (height - old) * gap + soft * gap * (1 - gap)

    def ball(self, x, y, wide, tall, high, base=0.0, turn=0.0, soft=.5, carve=False):
        """A dome of half sizes `wide` and `tall`, `high` above `base`, turned `turn` degrees; or a hollow like it."""
        cos, sin, reach = np.cos(np.radians(turn)), np.sin(np.radians(turn)), max(wide, tall)
        near = self.near((x - reach, y - reach), (x + reach, y + reach))
        left, up = self.x.flat[near] - x, self.y.flat[near] - y
        dome = high * np.sqrt(np.clip(1 - ((left * cos + up * sin) / wide) ** 2 - ((up * cos - left * sin) / tall) ** 2, 0, 1))
        self.apply(dome, near, base, soft, carve)

    def apply(self, dome, near, base, soft, carve):
        """Set the heights `dome` on `base`, or cut them out."""
        if carve:
            self.high.flat[near] -= dome
        else:
            self.raise_to(np.where(dome > 0, base + dome, -9), near, soft)

    def strand(self, points, radii, high=1.0, base=0.0, soft=.4, carve=False):
        """A round stroke along the curve through `points`, its half width `radii` and `high` times that in height."""
        line = spline(np.column_stack([np.asarray(points, float), np.broadcast_to(radii, len(points))]), steps=14)
        reach = line[:, 2].max()
        near = self.near(line[:, :2].min(0) - reach, line[:, :2].max(0) + reach)
        away, spot = cKDTree(line[:, :2]).query(np.column_stack([self.x.flat[near], self.y.flat[near]]))
        wide = np.maximum(line[spot, 2], .05)
        self.apply(high * wide * np.sqrt(np.clip(1 - (away / wide) ** 2, 0, 1)), near, base, soft, carve)

    def leaf(self, x, y, turn, long, wide, high=1.5, base=0.0):
        """A pointed leaf from (x, y) toward `turn` degrees (0 right, 90 down), curling, with a vein cut in it."""
        way, side = (np.array((np.cos(a), np.sin(a))) for a in np.radians((turn, turn + 90)))
        line = [np.array((x, y)) + long * (share * way + .18 * np.sin(2.4 * share) * side) for share in (0, .25, .5, .75, 1)]
        self.strand(line, wide * np.array((.35, .85, 1.0, .65, .12)), high / wide, base)
        self.strand(line[:4], .45, 1.1, carve=True)

    def scroll(self, x, y, size, hand=1, start=90.0, turns=1.6, high=1.0, base=0.0, leaves=4):
        """A spiral stem round (x, y) that ends in a flower, leaves breaking from its outside."""
        turn = np.linspace(0, turns, 26)
        away, angle = size * (1 - .72 * turn / turns), np.radians(start) + hand * turn * 2 * np.pi
        line = np.column_stack([x + away * np.cos(angle), y + away * np.sin(angle)])
        for step in range(leaves):
            at = 1 + int(step * 15 / leaves)
            self.leaf(*line[at], np.degrees(angle[at]) + hand * 48, .55 * size, .15 * size, .16 * size * high, base)
        self.strand(line, size * np.linspace(.13, .10, 26), high, base)
        for petal in range(5):
            spot = np.radians(72 * petal + start)
            self.ball(x + .13 * size * np.cos(spot), y + .13 * size * np.sin(spot), .12 * size, .12 * size, .16 * size * high, base)
        self.ball(x, y, .08 * size, .08 * size, .24 * size * high, base)


def demon(mold, x, y, size, high=1.0):
    """A horned, grinning face `size` tall about (x, y)."""
    half = mold.fold(x)

    def spots(*places):
        """Places given in face sizes from its middle."""
        return [(x + a * size, y + b * size) for a, b in places]

    def ball(a, b, wide, tall, up, base=0.0, **how):
        """A form given in face sizes."""
        half.ball(x + a * size, y + b * size, wide * size, tall * size, up * size * high, base * size * high, soft=.04 * size, **how)

    def strand(places, radii, base, up=1.0, **how):
        """A stroke given in face sizes."""
        half.strand(spots(*places), np.array(radii) * size, up * high, base * size * high, **how)

    out = np.linspace(0, 1, 23)
    horn = spline(np.array(((.05, -.40), (.24, -.47), (.50, -.45), (.74, -.31), (.86, -.10), (.84, .06)), float), steps=5)[:23]
    strand([tuple(spot) for spot in horn], .078 * (1 - out) ** .7 * (1 + .13 * np.sin(np.arange(23) * 2.9)) + .006, .05)
    half.leaf(*spots((.33, -.02))[0], 10, .30 * size, .08 * size, .06 * size * high, .03 * size * high)
    ball(0, -.06, .36, .43, .17)
    ball(0, .24, .29, .27, .18)
    ball(.21, .10, .16, .15, .07, .13)
    strand(((.03, -.085), (.12, -.145), (.26, -.185), (.36, -.10)), (.045, .050, .040, .012), .15)
    for line in (-.24, -.29):
        strand(((0, line + .02), (.10, line), (.22, line + .01)), (.012, .012, .004), 0, 1.4, carve=True)
    ball(.165, -.075, .105, .045, .08, turn=-14, carve=True)
    ball(.165, -.072, .07, .028, .05, .09, turn=-14)
    strand(((0, -.12), (0, -.02), (0, .075)), (.034, .042, .066), .18)
    ball(.070, .080, .055, .040, .05, .18)
    strand(((.09, .06), (.17, .13), (.27, .16), (.33, .08)), (.008, .02, .02, .008), 0, 1.2, carve=True)
    strand(((0, .215), (.12, .212), (.23, .175), (.31, .08)), (.020, .022, .020, .006), 0, 3.0, carve=True)
    strand(((0, .172), (.10, .168), (.20, .13)), (.022, .022, .008), .17)
    strand(((0, .275), (.14, .265), (.26, .20), (.33, .09)), (.042, .040, .030, .008), .15)
    strand(((0, .36), (.16, .34), (.30, .22)), (.045, .045, .012), .13)
    for lock, turn in ((0, 90), (.10, 82), (.20, 66), (.29, 44)):
        half.leaf(*spots((lock, .40 - 1.2 * lock ** 2))[0], turn, .24 * size, .065 * size, .07 * size * high, .06 * size * high)


def foliage(mold, area, size, count, middle, seed=0, high=.3):
    """Leaves strewn thickly over the box `area`, each about `size` long, mirrored about `middle`, under everything else."""
    rng, half = np.random.default_rng(seed), mold.fold(middle)
    left, top, right, bottom = area
    for x, y in zip(rng.uniform(left, right, count), rng.uniform(top, bottom, count)):
        half.leaf(x, y, rng.uniform(0, 360), size * rng.uniform(.7, 1.3), .24 * size, high * size)


def weathered(mold, image, amount=1.0):
    """Add what the source `image` (tall, wide) paints in light and shadow as shallow, worn carving."""
    light = gaussian_filter(np.asarray(image, float), .6)
    drawn = light - gaussian_filter(light, 4)
    drawn = zoom(drawn / max(np.percentile(np.abs(drawn), 95), 1e-6), FINE, order=3)
    mold.high[:] += amount * np.tanh(drawn)


def scaled(mold, shape):
    """The mold's heights at `shape` texels."""
    return zoom(mold.high, [n / m for n, m in zip(shape, mold.high.shape)], order=1)


def molded(skin, mold, pale=None, dark=1.0, strong=1.0):
    """`skin` with a mold's forms in its shading and normals; its high places turn toward the color `pale` (0..255)."""
    shape = skin.height.shape
    scale = shape[0] * FINE / mold.high.shape[0]
    high = scaled(mold, shape)
    broad, fine = gaussian_filter(high, 3.2 * scale, mode="wrap"), gaussian_filter(high, .5 * scale, mode="wrap")
    hollow = np.tanh((fine - broad) / 2.6)
    worked = np.clip(np.abs(gaussian_filter(np.abs(high), 2 * scale, mode="wrap")) * 2, 0, 1)
    color = skin.color * (1 + worked * np.where(hollow > 0, .25, dark) * hollow)[..., None]
    if pale is not None:
        light = worked * np.clip(hollow, 0, 1) * .8
        grain = skin.color.mean(-1, keepdims=True) / max(skin.color.mean(), 1e-6)
        color += (np.array(pale) / 255 * grain ** .7 - color) * light[..., None]
    height = skin.height * (1 - .3 * worked) + strong * scale * (high - .55 * broad)
    return Skin(np.clip(color, 0, 1), height.astype(np.float32), skin.gloss * (1 - .4 * np.clip(-hollow, 0, 1)))


def refined(shell, field, busy, coarse, fineness, off):
    """`shell` split to `coarse` where the page is `busy`, then toward `fineness` where a straight edge misses the field by `off`.

    The rounds are counted: a long edge beside a marked one can go on making thin faces for ever.
    """
    def worked(uv):
        """Edges lying in the modeled part of the page."""
        return read_field(busy, (uv + np.roll(uv, -1, 1)) / 2) > .02

    def missed(uv):
        """Edges whose middle lies far from the field."""
        ends, middle = read_field(field, uv), read_field(field, (uv + np.roll(uv, -1, 1)) / 2)
        return np.abs((ends + np.roll(ends, -1, 1)) / 2 - middle) > off

    for longest, near in ((coarse, worked), (coarse, worked), (coarse, worked), *3 * ((fineness, missed),)):
        shell = halve(shell, longest, near)
    return shell


def lay_mold(model, shell, page, mold, share=1.0, fineness=7.0, coarse=20.0, off=.9, stain=.05):
    """The faces of `page` pushed out by a mold, `share` world units for each source pixel, held still along their edges."""
    part, field = shell.on(page), gaussian_filter(mold.high, .8 * FINE)
    busy = gaussian_filter((np.hypot(*np.gradient(gaussian_filter(mold.high, 2))) > .01).astype(np.float32), 3)
    fine = refined(welded(on_one_page(part), page).split(56), field, busy, coarse, fineness, off)
    height = read_field(field, fine.uv.reshape(-1, 2)) * share
    add_faces(model, fine.displaced(pinned(fine, part, height, 1.0)), 60, stain)
