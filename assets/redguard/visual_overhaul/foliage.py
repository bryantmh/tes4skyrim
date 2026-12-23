"""Leaves and fronds grown from the source's own leaf facets, and the skins they wear.

A source leaf is a few flat triangles. Its outline becomes two smooth edges from base to tip, its fold the midrib; the
new leaf or feathered frond fills exactly that shape. See: docs/commentary/assets_redguard_visual_overhaul.md
"""
from collections import Counter
from dataclasses import dataclass

import numpy as np

from overhaul_build import source_image
from parts import resampled, sheet, sweep
from refine import crosses, unit
from skins import Skin, blend, grid, noise, source_pixels, step, tint


@dataclass
class Leaf:
    """A leaf's left edge, right edge and midrib, each base to tip, and the way its top faces."""

    left: np.ndarray
    right: np.ndarray
    middle: np.ndarray
    way: np.ndarray

    def at(self, count):
        """(left, right, midrib) as `count` even points each."""
        left, right = resampled(self.left, count), resampled(self.right, count)
        middle = resampled(self.middle, count) if len(self.middle) > 2 else (left + right) / 2
        return left, right, middle

    def moved(self, turn, scale, about=(0, 0, 0), rise=1.0):
        """A copy turned `turn` degrees about the vertical through `about`, scaled, its height by `rise` more."""
        c, s = np.cos(np.radians(turn)), np.sin(np.radians(turn))
        matrix = np.array([[c, -s, 0], [s, c, 0], [0, 0, rise]]) * scale
        parts = [(part - about) @ matrix.T + about for part in (self.left, self.right, self.middle)]
        return Leaf(*parts, unit(self.way @ matrix.T))


def outline(piece):
    """The point indices around an open facet group, in order."""
    count = Counter(frozenset(edge) for face in piece.faces for edge in zip(face, np.roll(face, -1)))
    after = {a: b for face in piece.faces for a, b in zip(face, np.roll(face, -1)) if count[frozenset((a, b))] == 1}
    ring = [next(iter(after))]
    while after[ring[-1]] != ring[0]:
        ring.append(after[ring[-1]])
    return ring


def read_leaf(piece, root):
    """The Leaf of a one-sided facet group whose stem is at `root`; four-cornered facets fold across their middle."""
    ring = outline(piece)
    gap = np.linalg.norm(piece.points[ring] - root, axis=1)
    base = int(gap.argmin())
    ring = ring[base:] + ring[:base]
    tip = 2 if len(ring) == 4 else int(np.linalg.norm(piece.points[ring] - piece.points[ring[0]], axis=1).argmax())
    left, right = ring[:tip + 1], [ring[0]] + ring[:tip - 1:-1]
    inner = sorted(set(range(len(piece.points))) - set(ring))
    middle = [ring[0], *inner[:1], ring[tip]]
    way = unit(crosses(piece.points, piece.faces).sum(0))
    return Leaf(*(piece.points[line] for line in (left, right, middle)), way)


def leaves(shell, root_of):
    """Every facet group of `shell` that shares edges, as a Leaf; `root_of(piece)` is where its stem joins."""
    owner = np.arange(len(shell.faces))
    pairs = [sides for sides in shell.edge_faces().values() if len(sides) > 1]
    changed = True
    while changed:
        changed = False
        for sides in pairs:
            low = owner[sides].min()
            if (owner[sides] != low).any():
                owner[sides], changed = low, True
    pieces = [shell.pick(owner == label) for label in np.unique(owner)]
    return [read_leaf(piece, root_of(piece)) for piece in pieces if len(piece.points) > 2]


def leaf_rows(leaf, rows=11, across=7, fold=.16, ruffle=.05):
    """Corner rows of a smooth leaf: edges lifted from the midrib by `fold` and waved by `ruffle` of its width."""
    left, right, middle = leaf.at(rows)
    s, t = np.linspace(-1, 1, across), np.linspace(0, 1, rows)
    rim = np.where(s[None, :, None] < 0, left[:, None], right[:, None])
    points = middle[:, None] + (rim - middle[:, None]) * np.abs(s)[None, :, None]
    wide = np.linalg.norm(right - left, axis=1)
    lift = leaf.way * (1 if leaf.way[2] >= 0 else -1)
    height = np.abs(s) ** 1.6 * (fold + ruffle * np.sin(t * 17 + wide.max())[:, None]) - .5 * fold
    points = points + (wide[:, None] * height)[..., None] * lift + .3 * leaf.way
    uv = np.dstack(np.broadcast_arrays((.5 + .5 * s)[None], (1 - t)[:, None]))
    normal = np.cross(points[-2, 0] - points[1, 0], points[rows // 2, -1] - points[rows // 2, 0])
    return sheet(points, uv, flip=normal @ leaf.way < 0)


def frond_rows(leaf, count=22, droop=.10, wide=1.3, thick=1.5):
    """(leaflet rows, stalk rows) of a feathered frond: leaflets run from the midrib to the source's edges."""
    fine = 60
    left, right, middle = leaf.at(fine)
    middle = middle + leaf.way * (np.linalg.norm(right - left, axis=1) * .07)[:, None]
    size, out = np.linalg.norm(np.diff(middle, axis=0), axis=1).sum(), []
    starts = np.linspace(.07, 1, count) ** .88 * .985
    for turn, rim in ((1, left), (-1, right)):
        for i, start in enumerate(starts):
            end = min(start + .08 + .16 * (1 - start), 1.0)
            root, tip = middle[int(start * (fine - 1))], rim[int(end * (fine - 1))]
            out.append(leaflet(root, tip, leaf.way,
                               (size * wide / count * (1.05 - .6 * start ** 3), droop, turn, i)))
    stalk = sweep(middle[::6], np.linspace(thick, .25, len(middle[::6])), 5, (.2, 60.0))
    return np.concatenate(out), stalk


def leaflet(root, tip, way, shape):
    """One pointed, folded leaflet; `shape` is (width, droop share, side, a number that varies it)."""
    width, droop, side, seed = shape
    t = np.array([0, .3, .68, 1.0])
    line = root + (tip - root) * t[:, None]
    size = np.linalg.norm(tip - root)
    wobble = np.sin(seed * 2.4) * .05
    line[:, 2] += size * ((droop + wobble) * 1.6 * t * (1 - t) * 2 - (droop + wobble) * t ** 2)
    across = unit(np.cross(way, tip - root)) * side
    half = width * np.array([.24, .5, .34, .02])[:, None]
    points = np.stack([line - across * half, line + way * half * .45, line + across * half], 1)
    uv = np.dstack(np.broadcast_arrays(np.array([[.02, .5, .98]]), (1 - t)[:, None]))
    return sheet(points, uv, flip=np.cross(points[1, 1] - points[0, 1], across) @ way < 0)


def muted(color, amount=.30):
    """A source green brought a little toward the gray of the same lightness and warmed."""
    color = np.asarray(color, float)
    gray = color @ (.3, .59, .11)
    return color * (1 - amount) + amount * gray * np.array((1.15, 1.05, .7))


def leaf_skin(stem, kind, count=9, seed=0, size=(1024, 512), light=1.0):
    """A leaf in the colors of source texture `stem`: veins run along a "blade" or out from a "feather" midrib."""
    pixels = source_pixels(source_image(stem)).reshape(-1, 3)
    order = pixels.mean(1).argsort()
    dark, bright = (muted(pixels[part].mean(0)) for part in (order[:len(order) // 2], order[-len(order) // 5:]))
    u, v = grid(size)
    s = np.abs(2 * u - 1)
    place = u * count + .5 if kind == "blade" else (v + .20 * s ** 1.4) * count
    near = np.abs(np.mod(place, 1) - .5) * 2
    vein = step(.80, 1, near) * (.55 if kind == "blade" else step(1.0, .75, s))
    ridge = np.sqrt(np.clip(1 - near ** 2, 0, 1))
    rib = step(.055 * (.35 + .65 * v), .015, s)
    fiber = noise(size, (3, 60), 3, seed) if kind == "blade" else noise(size, (40, 40), 3, seed)
    patch = noise(size, (5, 4), 4, seed + 1)
    color = blend(np.broadcast_to(dark, (*size, 3)), bright, np.clip(.40 + .22 * ridge + .16 * patch + .10 * fiber, 0, 1))
    color = blend(color, bright * 1.25 + .03, np.maximum(.55 * vein, .85 * rib))
    dry = step(.93, 1.05, s + .12 * patch) * .5 + step(.05, 0, v + .03 * patch) * .5
    color = blend(color, (.36, .30, .10), np.clip(dry, 0, .75))
    height = 9 * ridge * (kind == "blade") + 5 * ridge * (kind != "blade") + 3 * vein + 9 * rib + 1.2 * fiber + 3 * patch
    return Skin(tint(color, np.full(size, light)), height, .42 + .08 * patch - .2 * np.clip(dry, 0, 1))


def stem_skin(stem_color, seed=0):
    """A fibrous green stem in the source's flat stem color (0..255)."""
    shape = (512, 128)
    fiber, patch = noise(shape, (3, 16), 4, seed), noise(shape, (6, 2), 3, seed + 1)
    base = np.broadcast_to(muted(np.array(stem_color) / 255, .3), (*shape, 3))
    color = blend(tint(base, 1 + .16 * fiber + .10 * patch), (.32, .22, .10), step(.6, 1.6, patch) * .5)
    return Skin(color, 2 * fiber, .35 + .05 * fiber)


def stem_rows(shell, pages, tile=40.0):
    """The source's three-sided stems rounded into smooth ones, with a UV around and along them."""
    stems = shell.on(*pages).rounded(crease=180, pull=1.0, longest=9.0)
    spots = stems.points[stems.faces]
    stems.uv = np.dstack([(spots[:, :, 0] + spots[:, :, 1]) / 14, spots[:, :, 2] / tile])
    return stems.rows(180)


def trunk_path(shell, page):
    """(ring middles bottom to top, their mean radii) of a three-sided trunk."""
    points = shell.on(page).points
    points = points[points[:, 2].argsort()]
    rings = points[:len(points) // 3 * 3].reshape(-1, 3, 3)
    middles = rings.mean(1)
    radii = np.linalg.norm(rings - middles[:, None], axis=2)
    return middles, radii.min(1)
