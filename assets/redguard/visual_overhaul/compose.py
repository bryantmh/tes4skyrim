"""Pages built of whole pieces: every stone, board or pane traced from the source, with plaster or mortar set between.

See: docs/commentary/assets_redguard_visual_overhaul.md#scanned-materials
"""
from dataclasses import dataclass

import numpy as np
from scipy.ndimage import distance_transform_edt, gaussian_filter, label, median_filter, zoom

from overhaul_build import source_image
from ornament import lay_ornament
from scans import Stuff, aged, cut, drawn_lines, leveled
from skins import Skin, enlarge, noise, source_pixels


@dataclass(frozen=True)
class Piece:
    """One stone, board or pane: its box in source texels, which may run past the page's edge."""

    left: float
    top: float
    right: float
    bottom: float

    @property
    def turn(self):
        """A quarter for an upright piece, for its grain to run along it."""
        return 90.0 if self.bottom - self.top > self.right - self.left else 0.0

    def box(self):
        """(left, top, right, bottom)."""
        return self.left, self.top, self.right, self.bottom

    def sides(self):
        """The four lines (a, b, c) round the box, a*x + b*y + c being negative outside."""
        return [(1, 0, -self.left), (-1, 0, self.right), (0, 1, -self.top), (0, -1, self.bottom)]

    def reach(self, down, across, scale):
        """How far texel places lie outside the box on each axis, negative inside: (down, across)."""
        return (np.abs(down - scale * (self.top + self.bottom) / 2) - scale * (self.bottom - self.top) / 2,
                np.abs(across - scale * (self.left + self.right) / 2) - scale * (self.right - self.left) / 2)


@dataclass(frozen=True)
class Bar:
    """A slanting board from (x0, y0) to (x1, y1), `wide` across, in source texels."""

    x0: float
    y0: float
    x1: float
    y1: float
    wide: float

    def box(self):
        """The box round the board."""
        side = self.wide / 2
        return (min(self.x0, self.x1) - side, min(self.y0, self.y1) - side, max(self.x0, self.x1) + side,
                max(self.y0, self.y1) + side)

    def reach(self, down, across, scale):
        """How far texel places lie outside the board, across it and along it, negative inside."""
        way = np.array([self.x1 - self.x0, self.y1 - self.y0], float)
        long = np.linalg.norm(way)
        way /= long
        x, y = across - scale * (self.x0 + self.x1) / 2, down - scale * (self.y0 + self.y1) / 2
        return np.abs(x * way[1] - y * way[0]) - scale * self.wide / 2, np.abs(x * way[0] + y * way[1]) - scale * long / 2

    def sides(self):
        """The four lines (a, b, c) round the board, a*x + b*y + c being negative outside."""
        way = np.array([self.x1 - self.x0, self.y1 - self.y0], float)
        long = np.linalg.norm(way)
        (x, y), middle = way / long, np.array([self.x0 + self.x1, self.y0 + self.y1]) / 2
        return [(a, b, reach - np.dot((a, b), middle)) for a, b, reach in
                ((x, y, long / 2), (-x, -y, long / 2), (y, -x, self.wide / 2), (-y, x, self.wide / 2))]

    @property
    def turn(self):
        """The slant in degrees, for the grain to follow."""
        return np.degrees(np.arctan2(self.y1 - self.y0, self.x1 - self.x0))


@dataclass(frozen=True)
class Cut:
    """A piece with any number of straight sides, its corners in source texels, clockwise on the page."""

    corners: tuple

    @property
    def turn(self):
        """A quarter for an upright piece, for its grain to run along it."""
        return Piece(*self.box()).turn

    def box(self):
        """The box round the corners."""
        x, y = zip(*self.corners)
        return min(x), min(y), max(x), max(y)

    def sides(self):
        """The lines (a, b, c) of the sides, a*x + b*y + c being negative outside."""
        spots = np.array(self.corners, float)
        way = np.roll(spots, -1, 0) - spots
        out = np.column_stack([-way[:, 1], way[:, 0]]) / np.linalg.norm(way, axis=1, keepdims=True)
        return [(a, b, -np.dot((a, b), spot)) for (a, b), spot in zip(out, spots)]

    def reach(self, down, across, scale):
        """How far texel places lie outside the nearest side, negative inside, as one axis."""
        away = np.max([-(a * across + b * down + c * scale) for a, b, c in self.sides()], axis=0)
        return away, np.full_like(away, -1e3)


def stud(x, y, radius):
    """A round nail head or disc."""
    turns = np.radians(np.arange(8) * 45 + 22.5)
    return Cut(tuple(zip(x + radius * np.cos(turns), y + radius * np.sin(turns))))


def arched(left, right, spring, apex, bottom, sweep=62):
    """An opening `left` to `right` whose arch rises from `spring` to `apex`: pointed, rounder as `sweep` nears 90."""
    middle, turns, end = (left + right) / 2, np.radians(np.linspace(0, sweep, 6)), np.radians(sweep)
    out = (right - left) / 2 * (np.cos(turns) - np.cos(end)) / (1 - np.cos(end))
    up = spring - (spring - apex) * np.sin(turns) / np.sin(end)
    return Cut(((left, bottom), *zip(middle - out, up), *zip((middle + out)[-2::-1], up[-2::-1]), (right, bottom)))


def strap(left, top, right, bottom, tip):
    """A hinge strap narrowing to a blunt end over its last `tip` texels, on the right when `tip` is negative."""
    middle, half = (top + bottom) / 2, (bottom - top) / 5
    if tip < 0:
        return Cut(((left, top), (right + tip, top), (right, middle - half), (right, middle + half), (right + tip, bottom),
                    (left, bottom)))
    return Cut(((left + tip, top), (right, top), (right, bottom), (left + tip, bottom), (left, middle + half),
                (left, middle - half)))


@dataclass(frozen=True)
class Set:
    """Pieces of one material: how they stand out (texels), corner radius, edge wear, gap, shade and paint.

    `joined` pieces make one shape with a single outline. `keep` is how much of its own source color a piece keeps.
    `arch` curves each piece up toward its upright middle, as a roof tile, in texels.
    `weave` lays a small pattern (ornament.py) over the pieces, drawn in eighths of the page's texels.
    `grain` turns every piece the same way, not along itself; `forged` metal is hammered, worn bright on its edges.
    `hewn` stone is roughly dressed, its face uneven by that many texels.
    """

    pieces: tuple
    stuff: Stuff
    lift: float = 14.0
    corner: float = 14.0
    bevel: float = 12.0
    ragged: float = 5.0
    gap: float = 7.0
    vary: float = .10
    paint: tuple = None
    keep: float = .5
    joined: bool = False
    grain: float = None
    arch: float = 0.0
    weave: object = None
    forged: float = 0.0
    hewn: float = 0.0


def row(top, bottom, *edges):
    """The pieces between neighboring `edges` of one course."""
    return tuple(Piece(left, top, right, bottom) for left, right in zip(edges, edges[1:]))


def column(left, right, *edges):
    """The pieces between neighboring `edges` of one upright strip."""
    return tuple(Piece(left, top, right, bottom) for top, bottom in zip(edges, edges[1:]))


def places(low, high, size, wraps):
    """The texels from `low` to `high` with a margin: all of a page a piece spans, none past the edge of a lone page."""
    if high - low >= size:
        return np.arange(size)
    spots = np.arange(int(low) - 40, int(high) + 40)
    return spots if wraps else spots[(spots >= 0) & (spots < size)]


def outline(piece, shape, scale, group, wobble, wraps):
    """(window, signed distance in texels to the worn outline, rise 0..1 toward the upright middle) round a piece."""
    left, top, right, bottom = (scale * side for side in piece.box())
    rows, cols = places(top, bottom, shape[0], wraps), places(left, right, shape[1], wraps)
    window = np.ix_(rows % shape[0], cols % shape[1])
    inset = group.gap / 2 + group.corner
    down, across = (away + inset for away in piece.reach(*np.meshgrid(rows + .5, cols + .5, indexing="ij"), scale))
    down = np.full_like(down, -1e3) if bottom - top >= shape[0] else down
    across = np.full_like(across, -1e3) if right - left >= shape[1] else across
    away = np.hypot(np.maximum(down, 0), np.maximum(across, 0)) + np.minimum(np.maximum(down, across), 0) - group.corner
    half = scale * (right - left) / 2
    return window, away + wobble[window], np.sqrt(np.clip(1 - (1 + (across - inset) / half) ** 2, 0, 1))


def own_color(pixels, piece):
    """The source's middle color inside a piece, away from its painted edges."""
    left, top, right, bottom = piece.box()
    inset = .18 * min(right - left, bottom - top)
    rows, cols = (np.arange(int(low + inset), max(int(high - inset), int(low + inset) + 1))
                  for low, high in ((top, bottom), (left, right)))
    return np.median(pixels[np.ix_(rows % pixels.shape[0], cols % pixels.shape[1])].reshape(-1, 3), axis=0)


def outlined(pixels, group, shape, scale, seed, wraps):
    """[(window, distance, rise, paint, seed, grain turn)] for the pieces of `group`, or for their one joined shape."""
    wobble = group.ragged * noise(shape, (18, 18), 4, seed + 3)
    colors = np.array([own_color(pixels, piece) for piece in group.pieces])
    paints = colors * group.keep + colors.mean(0) * (1 - group.keep)
    if group.paint:
        paints[:] = np.array(group.paint) / 255
    found = [(*outline(piece, shape, scale, group, wobble, wraps), paint, seed + number,
              piece.turn if group.grain is None else group.grain)
             for number, (piece, paint) in enumerate(zip(group.pieces, paints))]
    if not group.joined:
        return found
    whole = np.full(shape, 60.0, np.float32)
    for window, away, *_ in found:
        whole[window] = np.minimum(whole[window], away)
    return [(np.ix_(*map(np.arange, shape)), whole, np.ones(shape, np.float32), paints.mean(0), seed, 0.0)]


def between_pieces(pixels, sets):
    """The page with every piece painted over in the middle color round it, so only the infill's drawing is left."""
    out = pixels.copy()
    middle = np.median(pixels[free_texels(pixels.shape, sets, 0) > 0], axis=0)
    out[free_texels(pixels.shape, sets, 3) == 0] = middle
    return out


def free_texels(shape, sets, margin):
    """1 where no piece lies within `margin` source texels, 0 elsewhere."""
    free = np.ones(shape[:2], np.float32)
    for piece in (piece for group in sets for piece in group.pieces):
        left, top, right, bottom = piece.box()
        rows, cols = (np.arange(int(np.floor(low)) - margin, int(np.ceil(high)) + margin)
                      for low, high in ((top, bottom), (left, right)))
        free[np.ix_(rows % free.shape[0], cols % free.shape[1])] = 0
    return free


def background(pixels, sets, blur):
    """The source's colors between the pieces, carried smoothly under them."""
    free = free_texels(pixels.shape, sets, 2)
    if free.mean() < .04:
        return np.broadcast_to(np.percentile(pixels, 12, axis=(0, 1)), pixels.shape)
    weight, mean = gaussian_filter(free, blur, mode="wrap") + 1e-4, (pixels * free[..., None]).sum((0, 1)) / free.sum()
    return np.dstack([(gaussian_filter(pixels[..., i] * free, blur, mode="wrap") + 1e-4 * mean[i]) / weight
                      for i in range(3)])


def composed(stem, sets, infill, scale=8, blur=9.0, inset=4.0, shadow=.45, seed=0, wraps=True, emblems=(), fill=None,
             form=0.0, bright=1.0, folder="island"):
    """A page of whole pieces with `infill` set back between them (plaster, mortar), `inset` texels deep.

    `emblems` are (ornament, x, y, radius); `fill` colors the infill instead of the source.
    `form` keeps the cracks and lumps the source draws in the infill, as relief; `bright` lifts the page.
    `folder` is the scene whose colors it takes.
    """
    pixels = source_pixels(source_image(stem, folder))
    shape = tuple(n * scale for n in pixels.shape[:2])
    layers = [(group, *found) for index, group in enumerate(sets)
              for found in outlined(pixels, group, shape, scale, seed + 101 * index, wraps)]
    nearest = np.full(shape, 60.0, np.float32)
    for _, window, away, *_ in layers:
        nearest[window] = np.minimum(nearest[window], away)
    between = np.broadcast_to(np.array(fill) / 255, pixels.shape) if fill else background(pixels, sets, blur)
    tone, relief = cut(infill, shape, seed + 1, tiling=True)
    tone = tone * (1 + .035 * noise(shape, (4, 4), 5, seed + 2))[..., None]
    close = np.exp(-np.maximum(nearest, 0) / 9)
    color = np.dstack([enlarge(between[..., i], shape) for i in range(3)]) * tone * (1 - shadow * close)[..., None]
    if form:
        drawn = np.tanh(drawn_lines(between_pieces(pixels, sets), shape)[0])
        color *= (1 + .2 * form * drawn)[..., None]
        relief = relief + 9 * form * drawn
    height, gloss = relief - inset - 5 * close, np.full(shape, infill.gloss, np.float32)
    for group, window, *piece in layers:
        lay_piece((color, height, gloss), group, window, *piece)
    for number, (draw, x, y, radius) in enumerate(emblems):
        lay_ornament((color, height, gloss), draw, scale, x, y, radius, seed + number)
    return leveled(Skin(aged(color, height, seed), height, gloss), pixels, bright)


def lay_piece(page, group, window, away, rise, paint, seed, turn):
    """Set one piece into the `page` (color, height, gloss): its own cut of the scan and shade, its edges worn round."""
    color, height, gloss = page
    tone, relief = cut(group.stuff, away.shape, seed, turn=turn)
    cover = 1 / (1 + np.exp(np.clip(away * 1.6, -40, 40)))
    if group.arch:
        tone, relief = tone * (.42 + .62 * rise)[..., None], relief + group.arch * rise
    if group.weave:
        shade, laid = group.weave(*np.meshgrid(*(spots.ravel() / 8 for spots in window), indexing="ij"))
        tone, relief = tone * shade, relief + laid
    if group.hewn:
        lumps = noise(away.shape, [max(2, side // 70) for side in away.shape], 4, seed + 5, .55)
        tone, relief = tone * (1 + .07 * lumps)[..., None], relief + group.hewn * lumps
    if group.lift < 0:
        tone = tone * (1 - .75 * np.exp(np.minimum(away, 0) / 12))[..., None]
    round_off = np.clip(1 + away / group.bevel, 0, 1) ** 2
    shade = 1 + group.vary * np.random.default_rng(seed).uniform(-1, 1)
    under = .5 * np.exp(-np.maximum(away, 0) / 7) * min(1, group.lift / 16)
    color[window] *= (1 - under * (1 - cover))[..., None]
    if group.forged:
        paint, relief = forged(paint, relief, away, group, seed)
    worn = shade * (1 - .22 * round_off + .10 * np.exp(-((away + group.bevel) / 5) ** 2))
    color[window] = color[window] * (1 - cover[..., None]) + paint * tone * (worn * cover)[..., None]
    height[window] = height[window] * (1 - cover) + (group.lift * (1 - round_off) + relief * (1 - .5 * round_off)) * cover
    gloss[window] = gloss[window] * (1 - cover) + group.stuff.gloss * cover


def forged(paint, relief, away, group, seed):
    """(color, relief) of hammered metal: dents, edges and high spots worn to bare metal, hollows darker."""
    dents = noise(away.shape, [max(2, side // 22) for side in away.shape], 2, seed + 7)
    rim = np.exp(-((away + group.bevel * .6) / (group.bevel * .6)) ** 2)
    rubbed = np.clip(noise(away.shape, [max(2, side // 60) for side in away.shape], 4, seed + 11), 0, 1)
    bright = np.clip(.6 * rim * rubbed + .10 * dents, -.3, .5) * group.forged
    metal = paint * (1 + np.minimum(bright, 0))[..., None]
    return metal + (np.array((.40, .395, .385)) - metal) * np.maximum(bright, 0)[..., None], relief + 2.2 * dents


def rubble(stem, stuff, mortar, sets=(), scale=8, seed=0):
    """A wall of irregular stones, each found between the joints the source draws, with `sets` laid over it."""
    pixels = source_pixels(source_image(stem))
    shape = tuple(n * scale for n in pixels.shape[:2])
    stones, away = stones_of(pixels, shape)
    tone, relief = cut(stuff, shape, seed, tiling=True)
    rng = np.random.default_rng(seed)
    middle = np.median(pixels.reshape(-1, 3), axis=0)
    paints = middle * rng.uniform(.86, 1.12, (stones.max() + 1, 1)) * rng.uniform(.98, 1.02, (stones.max() + 1, 3))
    face = np.clip(away / 26, 0, 1) ** .5
    color = paints[stones] * tone * (.55 + .5 * face)[..., None]
    height = relief + 16 * face
    joint = 1 / (1 + np.exp(np.clip((away - 5) * 1.2, -40, 40)))
    grit, bed = cut(mortar, shape, seed + 1, tiling=True)
    color = color * (1 - joint[..., None]) + np.array((.66, .53, .40)) * grit * joint[..., None]
    height = height * (1 - joint) + (bed + 2) * joint
    gloss = np.full(shape, stuff.gloss, np.float32)
    for index, group in enumerate(sets):
        for window, *found in outlined(pixels, group, shape, scale, seed + 101 * index, True):
            lay_piece((color, height, gloss), group, window, *found)
    return leveled(Skin(aged(color, height, seed), height, gloss), pixels)


def stones_of(pixels, shape):
    """(stone number, distance in texels from its edge) over a page of `shape`, from the joints in `pixels`."""
    light = pixels.mean(-1)
    edges = np.abs(light - median_filter(light, 9, mode="wrap"))
    lines = gaussian_filter(edges, 1.1, mode="wrap") > .052
    tall, wide = light.shape
    tiled = np.tile(lines, (3, 3))
    inner = distance_transform_edt(~tiled)
    cores, count = label(inner > 1.8)
    cores[np.isin(cores, np.flatnonzero(np.bincount(cores.ravel(), minlength=count + 1) < 45))] = 0
    near = distance_transform_edt(cores == 0, return_distances=False, return_indices=True)
    whole = cores[tuple(near)]
    fine = zoom(whole[tall - 8:2 * tall + 8, wide - 8:2 * wide + 8], shape[0] // tall, order=0)
    border = np.zeros(fine.shape, bool)
    for axis in (0, 1):
        border |= fine != np.roll(fine, 1, axis)
    away = distance_transform_edt(~border)
    away = away + 5 * noise(fine.shape, (24, 24), 3, 7)
    margin = 8 * shape[0] // tall
    crop = slice(margin, margin + shape[0]), slice(margin, margin + shape[1])
    return fine[crop], away[crop].astype(np.float32)


def burnt(skin, stem):
    """`skin` charred where the source page is painted black, with soot fading out of the edge."""
    light = source_pixels(source_image(stem)).mean(-1)
    calm = median_filter(light, 7, mode="nearest") / np.median(light[:, :light.shape[1] // 2], axis=1, keepdims=True)
    left = np.clip(enlarge(gaussian_filter(np.clip(calm, .06, 1), 1.5, mode="nearest"), skin.height.shape), .06, 1)
    torn = np.clip(left + .16 * noise(skin.height.shape, (12, 6), 5, 3) * (4 * left * (1 - left)), .05, 1)
    skin.color = skin.color * torn[..., None] ** 1.2
    skin.gloss = skin.gloss * (.4 + .6 * torn)
    return skin
