"""Leaves and fronds grown from the source's own leaf facets, and the skins they wear.

A source leaf is a few flat triangles. Its outline becomes two smooth edges from base to tip, its fold the midrib; the
new leaf or feathered frond fills exactly that shape. See: docs/commentary/assets_redguard_visual_overhaul.md
"""
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from scipy.ndimage import (binary_erosion, distance_transform_edt, find_objects, gaussian_filter, gaussian_filter1d, label,
                           map_coordinates)

from overhaul_build import source_image
from parts import resampled, sheet, sweep
from refine import crosses, unit
from scans import Stuff, cut, scan_maps
from skins import Skin, blend, grid, grime, noise, source_pixels, step

#: Straight fine grain, for the fibers of blades and stems, and the color of a withered one.
FIBER, STRAW = Stuff("Wood058", .5, relief=.8, contrast=1.3, hue=0), (.38, .31, .13)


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


@lru_cache(None)
def scanned_leaf(name, number, turns, calm, shape):
    """(color, height) of one leaf of the scanned set `name`, spread to fill `shape`: tip up, its edges at the page's sides.

    `number` counts the set's leaves in reading order after `turns` quarter turns to the left; `calm` smooths the outline
    it is spread by, as a share of its length.
    """
    color, height, solid = (np.rot90(a, turns) for a in scan_maps(name, "2K", ("Color", "Displacement", "Opacity")))
    marks, _ = label(solid.mean(-1) > .5)
    boxes = [(box, i + 1) for i, box in enumerate(find_objects(marks)) if (marks[box] == i + 1).sum() > marks.size / 400]
    boxes.sort(key=lambda found: (round(found[0][0].start / marks.shape[0] * 4), found[0][1].start))
    box, mark = boxes[number]
    inside = marks[box] == mark
    wide = inside.sum(1)
    rows = np.arange(np.argmax(wide > .06 * wide.max()), np.flatnonzero(wide > .34 * wide.max())[-1] + 1)
    ends = np.array([np.flatnonzero(inside[row])[[0, -1]] for row in rows], float)
    ends = np.column_stack([gaussian_filter1d(side, calm * len(ends) + 1, mode="nearest") for side in ends.T])
    nearest = distance_transform_edt(~binary_erosion(inside, iterations=6), return_distances=False, return_indices=True)
    u, v = grid(shape)
    down = v * (len(ends) - 1)
    left, right = (np.interp(down, np.arange(len(ends)), side) for side in ends.T)
    spot = np.stack([down + rows[0], left + (right - left) * (.03 + .94 * u)])
    layers = np.dstack([color[box], height[box][..., :1]])[tuple(nearest)]
    out = np.dstack([map_coordinates(layers[..., i], spot, order=1, mode="nearest") for i in range(4)])
    return out[..., :3], (out[..., 3] - out[..., 3].mean()) / max(out[..., 3].std(), 1e-6)


def greens(stem, mute=.30):
    """(dark, bright) leaf colors of the source texture `stem`."""
    pixels = source_pixels(source_image(stem)).reshape(-1, 3)
    order = pixels.mean(1).argsort()
    return [muted(pixels[part].mean(0), mute) for part in (order[:len(order) // 2], order[-len(order) // 5:])]


def leaf_skin(stem, leaf, seed=0, size=(1024, 512), light=1.0):
    """A leaf in the colors of source texture `stem`, with the veins and flaws of the scanned `leaf` (scanned_leaf's first four)."""
    dark, bright = greens(stem)
    color, height = scanned_leaf(*leaf, size)
    tone = color / color.mean((0, 1))
    gray = tone.mean(-1, keepdims=True)
    tone = np.clip(1 + (gray + .45 * (tone - gray) - 1) * 1.25, .2, 1.9)
    patch = noise(size, (4, 3), 4, seed)
    base = blend(np.broadcast_to(dark, (*size, 3)), bright, np.clip(.48 + .12 * patch, 0, 1))
    relief = 3 * np.clip(height, -2.5, 2.5) + 14 * (gray[..., 0] - gaussian_filter(gray[..., 0], 12))
    return Skin(base * tone * light, relief, .36 + .05 * patch)


def blade_skin(dark, bright, seed=0, size=(512, 128), ribs=0, withered=0.0):
    """A long leaf of scanned fiber between two greens: a pale fold, `ribs` faint folds beside it, a dry tip and base.

    `withered` 1 is all straw.
    """
    u, v = grid(size)
    tone, relief = cut(FIBER, size, seed, tiling=True)
    side, patch = np.abs(2 * u - 1), noise(size, (5, 2), 4, seed + 1)
    color = blend(np.broadcast_to(dark, (*size, 3)), bright, np.clip(.42 + .16 * patch, 0, 1))
    color = blend(color, bright * 1.12, .6 * step(.10, .03, side))
    folds = np.cos(2 * np.pi * u * ribs) if ribs else 0
    dry = step(.88, 1.05, side + .08 * patch) * .45 + step(.10, 0, v + .05 * patch) * .7
    color = blend(color, STRAW, np.maximum(np.clip(dry, 0, .8), withered))
    skin = Skin(color * tone * (1 + .05 * folds)[..., None] if ribs else color * tone,
                relief + 7 * step(.35, 0, side) + 1.2 * folds + 2 * patch, np.full(size, .34 - .18 * withered) + .04 * patch)
    return grime(skin, .12 + .18 * withered, seed + 3)


def stem_skin(stem_color, seed=0, mute=.3):
    """A stem of scanned fiber in the source's flat stem color (0..255)."""
    shape = (512, 128)
    tone, relief = cut(FIBER, shape, seed, tiling=True)
    patch = noise(shape, (6, 2), 3, seed + 1)
    color = blend(muted(np.array(stem_color) / 255, mute) * (1 + .10 * patch)[..., None], (.32, .24, .11), .5 * step(.6, 1.6, patch))
    return Skin(color * tone, 1.5 * relief, np.full(shape, .3))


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
