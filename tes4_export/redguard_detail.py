"""Twins of Redguard's grounds: a second look, a thin edge, a steep face, a wet shore, all showing their ground's picture.

A twin takes part of its ground's share and draws the same picture, so Redguard's own look stays; the visual overhaul
gives each twin a texture of its own. See: docs/commentary/tes4_export_redguard.md#ground-twins
"""

import numpy as np
from scipy import ndimage

from .redguard_drift import patches, ramp
from .redguard_ground import MAX_GROUNDS, QUAD_STEP, WATER_TILES, quadrant

#: What a ground's twins show in the overhaul: another cut, its thin rim, a steep face, wet sand, a trail.
WORN, EDGE, STEEP, WET, PATH = TWINS = ('worn', 'edge', 'steep', 'wet', 'path')
#: The twin that looks like its ground and only grows nothing, for what lies under floors.
BARE = 'bare'
#: The order twins are given up in: a rim is narrow, but it is what the eye sees.
FOLDED = (WORN, WET, BARE, STEEP, EDGE, PATH)
SANDS, EARTH, ROCK = frozenset((1, 63)), 3, 4
#: What a ground's worn twin is laid as, so patches of it take no place of their own (the greens': THINNING).
WORN_AS = {1: (3, ''), 3: (3, WORN), 4: (3, WORN), 46: (3, '')}
#: Height over the sea where a beach is all sand, and where earth has come into it.
INLAND = (60.0, 240.0)
#: Vertices round floors and trails where the greens are trodden thin, and how much of that the noise breaks up.
TRODDEN_ROUND, BROKEN = 1.5, 0.13
#: Redguard's own picture of green going brown, which the greens' shared rim and steep show.
THINNING = 37
#: Share of a ground, and least opacity of any, no twin takes: its grass grows only where the ground itself still shows.
KEPT, LEAST = 0.04, 1.5 / 255
#: Rise over run where a steep twin starts and is whole.
SLOPES = (0.62, 1.0)
#: Share of the greens round a vertex under which their rim starts and is whole, and the vertices (a deviation) it means.
RIM, THINS = (0.97, 0.7), 1.7
#: Heights about the sea (0) between which sand is wet, and over which it dries.
WET_TOP, DRY = 10.0, 30.0
#: Rock this far under the sea is the sea floor and gets no twin.
SEA_BED = -60.0
#: Vertices between the hills of the noise that spreads the worn twins, octave by octave, with their weights.
SPREADS = ((14, 1.0), (6, 0.6), (3, 0.35))
#: The same for the ragged edge of trodden ground.
FINE = ((3, 1.0), (2, 0.6))
#: Share of the greens in a vertex under which they are all rim, so grass stops halfway into it.
GROWS = 0.45


def slope(heights: np.ndarray, spacing: float = 128.0) -> np.ndarray:
    """Rise over run of the land at every vertex."""
    return np.hypot(*np.gradient(heights, spacing))


def rim_quadrants(shares: np.ndarray, mean: dict) -> np.ndarray:
    """Which quadrants (row, column) hold a rim of the greens: vertices where they thin out among other grounds."""
    green = shares[[t for t in np.flatnonzero(shares.any((1, 2))) if is_green(mean.get(t))]].sum(0)
    thin = (green > 0) & (green < RIM[0])
    side = (thin.shape[0] - 1) // QUAD_STEP
    return np.array([[thin[quadrant(qx, qy)[1:]].any() for qx in range(side)] for qy in range(side)])


def is_green(colour) -> bool:
    """Whether a mean colour (r, g, b) is that of something growing: greener than red, and a tenth than blue."""
    return colour is not None and colour[1] > max(colour[0], 1.1 * colour[2])


class Details:
    """A world's ground shares with the twins taken out of them: row i of `shares` was tile `rows[i][0]`'s, and is laid
    as the ground `laid[i]`, (tile, twin or ''); the greens lay their rims and steeps as one."""

    def __init__(self, shares: np.ndarray, mean: dict, heights: np.ndarray, cover: np.ndarray, grassy,
                 trail=(None, None)):
        """Split `shares` ((tile, row, column), each vertex summing to 1); `mean` is each tile's colour, and at the
        vertices under a floor (`cover`) the `grassy` tiles are laid as twins that grow nothing; `trail` is `lift_trails`' answer."""
        self.tiles = [int(t) for t in np.flatnonzero(shares.any((1, 2))) if t not in WATER_TILES]
        self.greens = [t for t in self.tiles if is_green(mean.get(t))]
        self.cover, self.grassy, self.trail = cover, grassy, trail
        self.noise, self.steep = patches(shares.shape[1], SPREADS), ramp(*SLOPES, slope(heights))
        self.heights, self.green = heights, shares[self.greens].sum(0)
        near = ndimage.gaussian_filter(self.green, THINS)
        self.thin = ramp(*RIM, near + (near < .995) * BROKEN * patches(len(cover), FINE))
        trodden = np.maximum(cover, 0 if trail[1] is None else trail[1]).astype(float)
        self.trodden = ramp(0.08, 0.4, ndimage.gaussian_filter(trodden, TRODDEN_ROUND) + BROKEN * patches(len(cover), FINE))
        self.trodden *= ndimage.binary_dilation(trodden > 0, iterations=4)
        parts = {(t, ''): shares[t].copy() for t in np.flatnonzero(shares.any((1, 2)))}
        for tile in self.tiles:
            self._split(parts, tile)
        self.rows = [(int(t), twin) for t, twin in parts]
        self.shares = np.stack(list(parts.values()))
        self.parent = np.array([self.rows.index((t, '')) for t, _ in self.rows])
        shared = THINNING if THINNING in self.greens else max(self.greens, default=None)
        self.laid = [self._laid_as(tile, twin, shared) for tile, twin in self.rows]
        self.side = (shares.shape[1] - 1) // QUAD_STEP

    def _laid_as(self, tile: int, twin: str, shared) -> tuple:
        """The (tile, twin) a row is laid as; `shared` is the green whose rim, steep and worn look all greens take."""
        if tile in self.greens and twin in (EDGE, STEEP, WORN):
            return (shared, '' if twin == WORN and tile != shared else twin)
        stand = WORN_AS.get(tile, (tile, twin))
        return stand if twin == WORN and stand[0] in self.tiles else (tile, twin)

    def wants(self, tile: int) -> list:
        """(twin, its 0..1 pull at every vertex) for a ground, the strongest claim first."""
        worn = (WORN, ramp(-0.1, 0.7, self.noise))
        if tile in self.greens:
            return [(STEEP, self.steep), (EDGE, np.maximum(self.thin, self.trodden)), worn]
        if tile == 1:
            worn = (WORN, 0.85 * worn[1] * ramp(*INLAND, self.heights))
        if tile in SANDS:
            return [(WET, ramp(DRY, WET_TOP, self.heights)), (STEEP, self.steep), worn]
        if tile == EARTH:
            return [(STEEP, self.steep), worn]
        return [(WORN, worn[1] * (self.heights > SEA_BED))] if tile in (ROCK, 46) else []

    def _split(self, parts: dict, tile: int) -> None:
        """Take a ground's twins out of its share, each from what the ones before left."""
        whole = parts[tile, '']
        if tile == self.trail[0]:
            parts[tile, PATH] = whole * (self.trail[1] > 0)
            whole -= parts[tile, PATH]
        bare = self.cover | (self.green < GROWS) if tile in self.greens else self.cover
        if tile in self.grassy and (whole * bare).any():
            under = whole * bare
            parts[tile, EDGE if tile in self.greens else BARE] = under
            whole -= under
        room = np.where(self.cover, 0, np.maximum(whole - np.maximum(whole * KEPT, LEAST), 0))
        for twin, pull in self.wants(tile):
            took = (room * pull).astype(np.float32)
            if took.any():
                parts[tile, twin] = parts.get((tile, twin), 0) + took
                room = room - took
                whole -= took

    def settle(self) -> int:
        """Fold twins back into their grounds until no quadrant holds more than six; how many went. The fold is in the
        vertices, so neighbors share it."""
        folded, busy = 0, True
        while busy:
            busy = False
            for qy in range(self.side):
                for qx in range(self.side):
                    if self._fold(self.shares[quadrant(qx, qy)]):
                        folded, busy = folded + 1, True
        return folded

    def _fold(self, block: np.ndarray) -> bool:
        """Give a crowded quadrant's least twin, in FOLDED's order, back to its ground; False when it is not crowded or
        holds none."""
        totals = self.grounds(block)
        shown = [i for i in np.flatnonzero(block.any((1, 2)))]
        plain = {self.laid[i] for i in shown if not self.rows[i][1]}
        twins = {self.laid[i]: self.rows[i][1] for i in shown if self.laid[i] not in plain}
        if len(totals) <= MAX_GROUNDS or not twins:
            return False
        least = min(twins, key=lambda ground: (FOLDED.index(twins[ground]), totals[ground].sum(), ground))
        for i in (i for i, ground in enumerate(self.laid) if ground == least):
            block[self.parent[i]] += block[i]
            block[i] = 0
        return True

    def grounds(self, block: np.ndarray) -> dict:
        """{ground: its share of every vertex} for the grounds that show in a `block` of the shares."""
        out = {}
        for i in np.flatnonzero(block.any((1, 2))):
            out[self.laid[i]] = out.get(self.laid[i], 0) + block[i]
        return out
