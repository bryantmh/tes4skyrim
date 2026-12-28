"""Redguard's inland streams: where they run, how high the water stands, and which way it flows.

A stream is ground squares with a water picture up on the land. Its squares fall into reaches, parted by the squares too
steep to hold water; each reach gets one smooth surface, a bed under it, and texture coordinates that run downstream.
See: docs/commentary/tes4_export_redguard.md#streams
"""

import math
from dataclasses import dataclass

import numpy as np
from scipy import ndimage
from scipy.sparse import coo_matrix, diags, identity
from scipy.sparse.csgraph import connected_components, dijkstra
from scipy.sparse.linalg import spsolve
from scipy.spatial.distance import cdist

from asset_convert.nif.waterfall import grid_quads

from .redguard_falls import BEHIND, Rows, bank_heights, edge_chains, fall_over, falling_rows
from .redguard_formats import HEIGHT_TABLE, WLD_CELL, WLD_SIZE
from .redguard_ground import WATER_TILES
from .redguard_scene import HALF

#: A water square standing this high or more is water up on the land, and so is any over the sea that joins it.
INLAND = 80.0
#: A stream square whose corners differ by this much is a waterfall.
FALL_DROP = 200.0
#: Water stands this far over Redguard's ground (its stream rocks' feet are 2 over it), over a bed this far under it.
LIFT, BED = 8.0, 52.0
#: Surface nodes along a square's side, their spacing, and how many more the water reaches under the banks.
FINE = 4
NODE = WLD_CELL / FINE
REACH = 4
#: The share of stream about a vertex at the waterline (two squares touching at a corner hold more), and off the banks.
BANK, SPREAD_END = 0.36, 0.12
#: How many vertices a bank's steps are smoothed over, how fast the ground falls off a bank, and the most it is filled.
BANK_SPREAD, STEEPNESS, FILL = 1.0, 250.0, 16.0
#: How many nodes a step in the land is spread over along the stream.
SMOOTH = 4.0
#: How firmly a lip holds the land's own height there.
PINNED = 200.0
#: Units one texture repeat covers across and along still water, how much faster a slope runs, and the fastest.
ACROSS, ALONG, HASTE, FASTEST = 620.0, 1030.0, 6.0, 2.2
#: Squares within this of a reach's highest are its highest water, and the share of its water that rises along its way.
LEVEL, SEEPAGE = 2.0, 0.05
#: The opacity Skyrim's sloping streams give their deepest water; the shader reads a vertex's as its depth.
DEEP = 0.35
#: How far under the sea the ground lies past a stream's lip there, so the falling water lands beyond the waterline.
PLUNGE = 160.0
#: How many land vertices that depth rises back to the sea's own bed over.
PLUNGE_OUT = 5
AROUND = np.ones((3, 3), bool)
SIDES = ((0, 1), (0, -1), (1, 0), (-1, 0))
#: The corners (row, column) a cell's side on each of SIDES runs between, the outside on the right.
ENDS = (((1, 1), (0, 1)), ((0, 0), (1, 0)), ((1, 0), (1, 1)), ((0, 1), (0, 0)))


# ----------------------------------------------------------------------------
# The land
# ----------------------------------------------------------------------------

@dataclass
class Reach:
    """One surface: its nodes' points, UVs, opacities (their depth), downstream directions and slopes, quads of node
    indices, (row, column, middle node) of its squares, and the (Fall, its Rows) it leaves by. Its quads go on down the
    falls after the first `level`; `spring` is the square its water wells up in, if it does."""
    points: np.ndarray
    uvs: np.ndarray
    alpha: np.ndarray
    flow: np.ndarray
    slope: np.ndarray
    quads: np.ndarray
    squares: list
    falls: list
    level: int
    spring: tuple


def ground_grid(world) -> tuple:
    """(heights at the 257 x 257 grid points, water squares, inland water squares) of a WLD, rows from the north."""
    tiles = np.array(world.texture, dtype=np.uint8).reshape(WLD_SIZE, WLD_SIZE) & 0x3F
    raw = np.array(HEIGHT_TABLE, dtype=float)[np.array(world.height, dtype=np.uint8).reshape(WLD_SIZE, WLD_SIZE) & 0x7F]
    index = np.clip(np.arange(WLD_SIZE + 1), 0, WLD_SIZE - 1)
    heights, water = raw[np.ix_(index, index)], np.isin(tiles, list(WATER_TILES))
    lowest = _corners(heights).min(0)
    raised = np.zeros((WLD_SIZE, WLD_SIZE), bool)
    raised[1:-1, 1:-1] = (water & (lowest > 0))[1:-1, 1:-1]
    joined, _ = ndimage.label(raised, AROUND)
    return heights, water, raised & np.isin(joined, joined[raised & (lowest >= INLAND)])


def _corners(heights: np.ndarray) -> np.ndarray:
    """The four corner heights of every square, first axis the corner."""
    return np.stack([heights[:-1, :-1], heights[:-1, 1:], heights[1:, :-1], heights[1:, 1:]])


class Streams:
    """The inland water of one WLD: its reaches, and the land cut under them."""

    def __init__(self, world):
        """Find the reaches of `world` and solve their surfaces."""
        heights, self.water, self.inland = ground_grid(world)
        self.ground = _between(_between(_between(_between(heights)).T)).T
        corners = np.sort(_corners(heights), 0)
        self.level, self.low = (corners[1] + corners[2]) / 2, corners[0]
        self.steep = self.inland & (corners[3] - corners[0] >= FALL_DROP)
        self.sea = self.water & ~self.inland
        self._widen()
        self.drops, _ = ndimage.label(self.steep, AROUND)
        self.bottom = np.where(self.steep, ndimage.minimum(self.low, self.drops, self.drops), self.low)
        labels, count = ndimage.label(self.inland & ~self.steep, AROUND)
        ends = ndimage.binary_dilation(self.steep, AROUND) | self.sea
        self.share = vertex_share(self.inland | ends & (self.water | self.sea), BANK_SPREAD)
        self.solved = [ReachSolver(self, labels == i + 1) for i in range(count)]

    def _widen(self) -> None:
        """Take the dry squares ahead of a stream, beside a fall of it and touching the drop, into the fall."""
        calm = [tuple(square) for square in np.argwhere(self.inland & ~self.steep).tolist()]
        found = [None]
        while found:
            dry = ~(self.water | self.sea | self.steep)
            found = [((z + dz, x + dx), beyond) for z, x in calm for dz, dx in SIDES
                     if dry[z + dz, x + dx] and self._runs_down(z, x, dz, dx) for beyond in (self.sea, self.steep)
                     if any(beyond[z + dz + k * dx, x + dx + k * dz] and self.inland[z + k * dx, x + k * dz]
                            and self._runs_down(z + k * dx, x + k * dz, dz, dx) for k in (-1, 1))]
            for square, beyond in found:
                beyond[square] = True
        self.inland |= self.steep

    def _runs_down(self, z: int, x: int, dz: int, dx: int) -> bool:
        """Whether the square one on from stream square (z, x) falls away under its water."""
        level = self.level[z, x]
        return self.low[z + dz, x + dx] <= level - min(FALL_DROP, level) / 2

    def cut_bed(self, land: np.ndarray) -> np.ndarray:
        """`land` (513 x 513 vertex heights, rows from the south) with the streams' beds cut into it."""
        north = land[::-1]
        for reach in self.solved:
            north = reach.shape_banks(north)
            north = self._plunge(north, reach.landing(north))
            north = reach.raise_banks(north)
        return north[::-1]

    def _plunge(self, north: np.ndarray, landing: np.ndarray) -> np.ndarray:
        """`north` with the `landing` vertices under a fall into the sea cut deep, and the seabed about them down to it."""
        away = ndimage.distance_transform_edt(~landing) if landing.any() else np.full(north.shape, np.inf)
        pit = -PLUNGE * np.clip(1 - away / PLUNGE_OUT, 0, 1)
        open_sea = (north < 0) & ~touched(finer(self.inland, 2))
        return np.where(landing | open_sea, np.minimum(north, pit), north)

    def under_water(self, land: np.ndarray) -> np.ndarray:
        """The vertices of `land` (as `cut_bed` gives it) on a land square with a corner under a stream."""
        north = land[::-1]
        wet = np.zeros(north.shape, bool)
        for reach in self.solved:
            wet |= (reach.ids[::2, ::2] >= 0) & (reach.surface[::2, ::2] > north)
        return ndimage.binary_dilation(wet, AROUND)[::-1]

    def reaches(self, land: np.ndarray) -> list:
        """Every reach's surface over `land`, the vertex heights after `cut_bed`."""
        fine = finer_land(land[::-1])
        return [reach.finish(fine) for reach in self.solved]


def _between(grid: np.ndarray) -> np.ndarray:
    """The rows of `grid` with their mean between every two."""
    out = np.repeat(grid, 2, 0)[:-1].astype(float)
    out[1::2] = (grid[:-1] + grid[1:]) / 2
    return out


def finer_land(north: np.ndarray) -> np.ndarray:
    """The land's vertices (rows from the north) as heights at every fine node."""
    return _between(_between(north).T).T


def touched(cells: np.ndarray) -> np.ndarray:
    """The grid points on the corners of `cells`."""
    pad = np.pad(cells, 1)
    return pad[:-1, :-1] | pad[:-1, 1:] | pad[1:, :-1] | pad[1:, 1:]


def _nearer(some: np.ndarray, others: np.ndarray) -> np.ndarray:
    """The cells at least as near to `some` as to `others`."""
    if not some.any():
        return some
    return ndimage.distance_transform_edt(~some) <= ndimage.distance_transform_edt(~others)


def finer(squares: np.ndarray, times: int) -> np.ndarray:
    """Every square as `times` by `times` cells."""
    return np.kron(squares, np.ones((times, times), squares.dtype))


def vertex_share(squares: np.ndarray, spread: float) -> np.ndarray:
    """The share of `squares` about each land vertex (rows from the north), smoothed over `spread` vertices."""
    cells = np.pad(finer(squares.astype(float), 2), 1, 'edge')
    at = (cells[:-1, :-1] + cells[1:, :-1] + cells[:-1, 1:] + cells[1:, 1:]) / 4
    return ndimage.gaussian_filter(at, spread, mode='nearest')


def _unit(vectors: np.ndarray) -> np.ndarray:
    """Row vectors at length 1 (zero ones stay)."""
    return vectors / np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-12)


# ----------------------------------------------------------------------------
# One reach
# ----------------------------------------------------------------------------

class ReachSolver:
    """Solves one reach's surface height, flow and texture coordinates on the nodes of its fine grid."""

    def __init__(self, streams: Streams, squares: np.ndarray):
        """`squares`: the reach's squares of `streams`."""
        self.streams, self.squares = streams, squares
        self.mouths = ndimage.binary_dilation(squares) & streams.sea
        self.foot = self._foot()
        self.core = finer(squares | self.foot, FINE)
        blocked = finer(streams.water & ~squares & ~self.foot, FINE)
        self.past = _nearer(finer(self.mouths | streams.steep & ~self.foot, FINE), self.core)
        self.cells = ndimage.binary_dilation(self.core, AROUND, REACH) & ~blocked & ~self.past
        nodes = touched(self.cells)
        self.rows, self.cols = np.nonzero(nodes)
        self.ids = np.full(nodes.shape, -1)
        self.ids[nodes] = np.arange(len(self.rows))
        self.places = np.stack([self.cols * NODE - HALF, HALF - self.rows * NODE], 1)
        self.edges = self._edges()
        self.height = self._heights()
        self.surface = np.zeros(nodes.shape)
        self.surface[nodes] = self.height
        self.outlets, self.brinks = self._leave()
        self.flow = self._flow()

    def _foot(self) -> np.ndarray:
        """The steep squares of the falls that land in this reach: its water lies under them, up to the cliff."""
        streams = self.streams
        beside = ndimage.binary_dilation(self.squares) & streams.steep
        foot = np.zeros_like(self.squares)
        for drop in np.unique(streams.drops[beside]):
            squares = streams.drops == drop
            level = streams.level[ndimage.binary_dilation(squares) & self.squares].min()
            if level - streams.bottom[squares].min() < FALL_DROP / 2:
                foot |= squares
        return foot

    def _edges(self) -> tuple:
        """(from, to, dx, dy) of every pair of nodes next to each other along a side of one of the cells."""
        pad = np.pad(self.cells, 1)
        across, down = pad[:-1, 1:-1] | pad[1:, 1:-1], pad[1:-1, :-1] | pad[1:-1, 1:]
        a = np.concatenate([self.ids[:, :-1][across], self.ids[:-1][down]])
        b = np.concatenate([self.ids[:, 1:][across], self.ids[1:][down]])
        east = np.arange(len(a)) < across.sum()
        return a, b, np.where(east, NODE, 0.0), np.where(east, 0.0, -NODE)

    def _laplacian(self, keep=slice(None)):
        """The graph Laplacian over the edges `keep` marks."""
        a, b = (v[keep] for v in self.edges[:2])
        n, one = len(self.rows), np.ones(2 * len(a))
        joined = coo_matrix((one, (np.r_[a, b], np.r_[b, a])), (n, n)).tocsr()
        return coo_matrix((one, (np.r_[a, b], np.r_[a, b])), (n, n)).tocsr() - joined

    def _heights(self) -> np.ndarray:
        """Each node's water height: Redguard's ground there, smoothed along the reach but for its lips.

        A lip's level goes on into its banks.
        """
        wet = touched(self.core)[self.rows, self.cols].astype(float)
        ground, lips = self.streams.ground[self.rows, self.cols], []
        for beyond in (self.mouths, self.streams.steep):
            lips += [node for lip in self._lips(beyond) for node in self._lip_nodes(lip)]
        wet[lips] = PINNED
        brink = np.flatnonzero((touched(self.past) & touched(self.cells))[self.rows, self.cols])
        if len(brink):
            wet[brink] = PINNED
            ground[brink] = ground[np.array(lips)[cdist(self.places[brink], self.places[lips]).argmin(1)]]
        if self.foot.any():
            under = touched(finer(self.foot, FINE))[self.rows, self.cols]
            ground = np.where(under, self.streams.bottom[self.foot].min(), ground)
        spread = (diags(wet) + SMOOTH ** 2 * self._laplacian()).tocsc()
        return spsolve(spread, wet * ground) + LIFT

    def shape_banks(self, north: np.ndarray) -> np.ndarray:
        """The land's vertices (rows from the north) with the reach's bed cut and its stepped banks rounded.

        The waterline runs where the `share` of stream about a vertex is BANK: a step's inner corner is cut back to it,
        its outer one filled.
        """
        surface, share = np.where(self.ids >= 0, self.surface, np.nan)[::2, ::2], self.streams.share
        depth = np.clip((share - BANK) * STEEPNESS, -FILL, LIFT + BED)
        shaped = np.where(depth > 0, np.minimum(north, surface - depth), np.maximum(north, surface - depth))
        brink = touched(finer(self.streams.inland & ~self.streams.steep & ~self.squares, 2))
        return np.where(np.isnan(surface) | (share < SPREAD_END) | brink, north, shaped)

    def landing(self, north: np.ndarray) -> np.ndarray:
        """The vertices of the shaped land `north` (rows from the north) that the reach falls to the sea past.

        They are its sea squares' own, and the first one out from all of its edge that shows; never its lip's.
        """
        first = np.zeros_like(self.ids, bool)
        shown = self._shown(finer_land(north))
        sides = np.array([side for chain, foot in self._drops(shown) if foot == 0 for side in chain], int).reshape(-1, 4)
        for nodes in sides[:, :2].T:
            nodes, (dx, dy) = nodes[shown[nodes]], sides[shown[nodes], 2:].T
            first[self.rows[nodes] - 2 * dy, self.cols[nodes] + 2 * dx] = True
        sea = finer(self.mouths & self.streams.water, 2)
        return (touched(sea) | first[::2, ::2]) & ~touched(finer(self.squares, 2))

    def raise_banks(self, north: np.ndarray) -> np.ndarray:
        """The shaped land `north` with ground beside every fall, high enough for its water to meet it all the way down."""
        north, shown = north.copy(), self._shown(finer_land(north))
        for chain, foot in self._drops(shown):
            nodes = [chain[0][0]] + [side[1] for side in chain]
            for order, (_, _, dx, dy), turn in ((nodes, chain[0], 1), (nodes[::-1], chain[-1], -1)):
                last = next(node for node in order if shown[node])
                at, aside, out = np.array([self.rows[last], self.cols[last]]), turn * np.array([dx, dy]), np.array([-dy, dx])
                at = at + aside * (2 - (at @ np.abs(aside)) % 2)
                for i, height in enumerate(bank_heights(self.height[last], foot)):
                    row, col = at // 2 + i * out
                    north[row, col] = max(north[row, col], height)
        return north

    def _basis(self, value: np.ndarray, keep=slice(None)) -> np.ndarray:
        """The slope of a node `value` along x and y, from the edges `keep` marks."""
        a, b, dx, dy = (v[keep] for v in self.edges)
        out = np.zeros((len(value), 2))
        for k, step in enumerate((dx, dy)):
            along = step != 0
            rise = (value[b] - value[a])[along] / step[along]
            ends = np.r_[a[along], b[along]]
            count = np.bincount(ends, minlength=len(value))
            out[:, k] = np.bincount(ends, np.r_[rise, rise], len(value)) / np.maximum(count, 1)
        return out

    # ------------------------------------------------------------------------
    # Where it leaves
    # ------------------------------------------------------------------------

    def _leave(self) -> tuple:
        """(nodes the water leaves by, the level each node of a brink falls to)."""
        out, brinks = set(), {}
        for beyond, sea in ((self.mouths, True), (self.streams.steep, False)):
            for lip in self._lips(beyond):
                below = 0.0 if sea else min(self.streams.bottom[over] for _, over in lip) + LIFT
                nodes, squares = self._lip_nodes(lip), [square for square, _ in lip]
                brink = sea or self.height[nodes].mean() - below >= FALL_DROP / 2
                if brink:
                    brinks.update(dict.fromkeys(nodes, float(below)))
                if brink or self._falls_low() and self._is_low(squares):
                    out.update(nodes)
        return np.array(sorted(out) or [int(self.height.argmin())]), brinks

    def _lips(self, beyond: np.ndarray) -> list:
        """The sides the reach shares with squares of `beyond`, as groups of (square, square beyond) that touch."""
        pairs = [((z, x), (z + dz, x + dx)) for z, x in np.argwhere(self.squares).tolist() for dz, dx in SIDES
                 if beyond[z + dz, x + dx]]
        groups = []
        for pair in pairs:
            near = [g for g in groups if any(max(abs(pair[0][0] - z), abs(pair[0][1] - x)) <= 1 for (z, x), _ in g)]
            groups = [g for g in groups if g not in near] + [sum(near, []) + [pair]]
        return groups

    def _lip_nodes(self, lip: list) -> list:
        """The nodes along the sides of `lip`."""
        found = set()
        for (z, x), (bz, bx) in lip:
            rows = range(z * FINE, (z + 1) * FINE + 1) if bz == z else [max(z, bz) * FINE]
            cols = range(x * FINE, (x + 1) * FINE + 1) if bx == x else [max(x, bx) * FINE]
            found.update(int(self.ids[r, c]) for r in rows for c in cols)
        return sorted(found)

    def _falls_low(self) -> bool:
        """Whether the fall that lands in this reach lands below its highest water."""
        level = self.streams.level
        beside = ndimage.binary_dilation(self.foot) & self.squares
        return bool(beside.any()) and level[beside].min() < level[self.squares].max() - LEVEL

    def _is_low(self, foot: list) -> bool:
        """Whether the level ground at a fall's `foot` has no lower water beside it."""
        level = self.streams.level
        labels, _ = ndimage.label(self.squares & (np.abs(level - level[foot[0]]) < 1), AROUND)
        here = labels == labels[foot[0]]
        beside = ndimage.binary_dilation(here, AROUND) & self.squares & ~here
        return not beside.any() or level[beside].min() > level[foot[0]]

    # ------------------------------------------------------------------------
    # Flow
    # ------------------------------------------------------------------------

    def _source(self) -> tuple:
        """(the nodes the reach's water rises at, the square of the spring that takes, None when it comes from elsewhere).

        It comes off the fall that lands on the reach's highest water; else in at the blind end of the channel there; else
        out of a spring, at the highest square farthest from where it leaves.
        """
        level, (z, x) = self.streams.level, np.nonzero(self.squares)
        if self.foot.any() and not self._falls_low():
            return np.flatnonzero(touched(finer(self.foot, FINE))[self.rows, self.cols]), None
        top = [s for s in zip(z.tolist(), x.tolist()) if level[s] >= level[self.squares].max() - LEVEL]
        joined = self.squares | self.streams.steep | self.mouths
        blind = [(z, x) for z, x in top if sum(joined[z + dz, x + dx] for dz, dx in SIDES) == 1]
        a, b = self.edges[:2]
        near = coo_matrix((np.ones(len(a)), (a, b)), (len(self.rows),) * 2).tocsr()
        away = dijkstra(near, directed=False, indices=self.outlets, unweighted=True, min_only=True)
        z, x = max(blind or top, key=lambda s: away[self.ids[s[0] * FINE + FINE // 2, s[1] * FINE + FINE // 2]])
        nodes = self.ids[z * FINE:(z + 1) * FINE + 1, x * FINE:(x + 1) * FINE + 1].ravel()
        return nodes, None if blind else (z, x)

    def _flow(self) -> np.ndarray:
        """Each node's unit downstream direction: water that rises at the source, and a little everywhere, leaving by the
        outlets, each taking its width's share. It parts nowhere but at the source and round an island."""
        source, self.spring = self._source()
        push = np.full(len(self.rows), SEEPAGE / len(self.rows))
        push[source] += 1 / len(source)
        push[self.outlets] -= push.sum() / len(self.outlets)
        matrix, still = self._laplacian(), identity(len(push))
        head = spsolve((matrix + 1e-9 * still).tocsc(), push)
        held = np.zeros(len(push), bool)
        held[self.outlets] = True
        self.basin = self._basins(head, held) if self.spring else np.zeros(len(push), int)
        self.spring = self.spring if np.ptp(self.basin) else None
        keep = self.basin[self.edges[0]] == self.basin[self.edges[1]]
        rough = _unit(self._basis(-head, keep))
        smooth = (still + self._laplacian(keep)).tocsc()
        return _unit(np.stack([spsolve(smooth, rough[:, k]) for k in range(2)], 1))

    def _basins(self, depth: np.ndarray, held: np.ndarray) -> np.ndarray:
        """Which outlet, numbered, each node's water runs to, going always to the lowest `depth` beside it."""
        a, b = np.r_[self.edges[0], self.edges[1]], np.r_[self.edges[1], self.edges[0]]
        order = np.lexsort((depth[b], a))
        first = np.unique(a[order], return_index=True)
        down = np.arange(len(depth))
        down[first[0]] = b[order][first[1]]
        down[held] = np.flatnonzero(held)
        for _ in range(int(math.log2(len(depth))) + 1):
            down = down[down]
        a, b = self.edges[:2]
        joined = held[a] & held[b]
        n = len(depth)
        return connected_components(coo_matrix((np.ones(joined.sum()), (a[joined], b[joined])), (n, n)))[1][down]

    def _coordinate(self, slope: np.ndarray, owned: np.ndarray, used: np.ndarray) -> np.ndarray:
        """Values of the `used` nodes whose slope is nearest the wanted `slope` of the ones a basin has `owned`."""
        place = np.full(len(slope), -1)
        place[used] = np.arange(len(used))
        a, b, dx, dy = (v[(place[self.edges[0]] >= 0) & (place[self.edges[1]] >= 0)] for v in self.edges)
        weight = np.stack([owned[a], owned[b]]).astype(float)
        mean = (slope[a] * weight[0, :, None] + slope[b] * weight[1, :, None]) / np.maximum(weight.sum(0), 1)[:, None]
        want, a, b, n = (mean * np.stack([dx, dy], 1)).sum(1), place[a], place[b], len(used)
        one = np.ones(2 * len(a))
        matrix = (coo_matrix((one, (np.r_[a, b], np.r_[a, b])), (n, n)).tocsr()
                  - coo_matrix((one, (np.r_[a, b], np.r_[b, a])), (n, n)).tocsr() + 1e-9 * identity(n))
        return spsolve(matrix.tocsc(), np.bincount(b, want, n) - np.bincount(a, want, n))

    def _shown(self, fine: np.ndarray) -> np.ndarray:
        """Which nodes inside the waterline stand over the land's `fine` heights."""
        near = _between(_between(self.streams.share).T).T >= BANK
        return (self.height > fine[self.rows, self.cols]) & near[self.rows, self.cols]

    def _drops(self, shown: np.ndarray) -> list:
        """(the sides of a surface edge the water falls over, the level it lands on) of each, `shown` the nodes over land.

        An edge goes on one node into each bank.
        """
        sides = []
        for (dz, dx), (first, then) in zip(SIDES, ENDS):
            z, x = np.nonzero(self.cells & np.roll(self.past, (-dz, -dx), (0, 1)))
            pairs = zip(*(self.ids[z + dz_, x + dx_].tolist() for dz_, dx_ in (first, then)))
            sides += [(a, b, dx, -dz) for a, b in pairs if shown[a] or shown[b]]
        found = [(chain, [self.brinks[a] for a, *_ in chain if a in self.brinks]) for chain in edge_chains(sides)]
        return [(chain, min(feet)) for chain, feet in found if feet]

    def finish(self, fine: np.ndarray) -> Reach:
        """The surface over the land's `fine` heights, without the quads the land wholly covers.

        Each basin of a spring has nodes and texture of its own: Skyrim's water textures are never mirrored, so one cannot
        turn round where the flow divides. See: docs/commentary/tes4_export_redguard.md#streams
        """
        slope = -(self._basis(self.height) * self.flow).sum(1)
        haste = np.clip(1 + HASTE * np.maximum(slope, 0), 1, FASTEST)
        along = self.flow / (ALONG * haste)[:, None]
        across = np.stack([-self.flow[:, 1], self.flow[:, 0]], 1) / ACROSS
        shown = self._shown(fine)
        z, x = np.nonzero(self.cells)
        quads = np.stack([self.ids[z + 1, x], self.ids[z + 1, x + 1], self.ids[z, x + 1], self.ids[z, x]], 1)
        seen = shown[quads].any(1)
        rim = shown & (np.bincount(quads[seen].ravel(), minlength=len(shown)) < 4)
        depth = DEEP * np.clip((self.height - fine[self.rows, self.cols]) / (LIFT + BED), 0, 1)
        drops, points = self._drops(shown), np.column_stack([self.places, self.height])
        rim[[node for chain, _ in drops for side in chain for node in side[:2]]] = False
        nodes, uvs, faces, middle = [], [], [], np.zeros(len(shown), int)
        for basin in np.unique(self.basin[quads[:, 0]]):
            mine, start = self.basin[quads[:, 0]] == basin, sum(map(len, nodes))
            used, owned = np.unique(quads[mine]), self.basin == basin
            uvs.append(np.stack([self._coordinate(v, owned, used) for v in (across, along)], 1))
            place = np.zeros(len(shown), int)
            place[used] = start + np.arange(len(used))
            faces.append(place[quads[mine & seen]])
            middle[used] = np.where(owned[used] | (middle[used] == 0), place[used], middle[used])
            nodes.append(used)
        every = np.concatenate(nodes)
        squares = [(gz, gx, int(middle[self.ids[gz * FINE + FINE // 2, gx * FINE + FINE // 2]]))
                   for gz, gx in np.argwhere(self.squares | self.foot).tolist()]
        faces = np.concatenate(faces)
        reach = Reach(points[every], np.concatenate(uvs), np.where(rim, 0.0, depth)[every], self.flow[every],
                      slope[every], faces, squares, [], len(faces), self.spring)
        for chain, foot in drops:
            fall = fall_over(chain, points, foot)
            fall.behind = self._water_behind(fall)
            lip = middle[[chain[0][0]] + [side[1] for side in chain]]
            _run_down(reach, fall, falling_rows(fall, fine), lip)
        return reach

    def _water_behind(self, fall) -> np.ndarray:
        """The water's heights at BEHIND of each point of a fall's edge; the edge's own where the surface ends."""
        places = fall.edge[:, :2] - np.array(BEHIND)[:, None, None] * fall.out
        at = np.round((HALF - places[..., 1]) / NODE).astype(int), np.round((places[..., 0] + HALF) / NODE).astype(int)
        return np.where(self.ids[at] >= 0, self.surface[at], fall.edge[:, 2])


# ----------------------------------------------------------------------------
# Down a fall
# ----------------------------------------------------------------------------

def falling_uvs(rows: Rows, first: np.ndarray) -> np.ndarray:
    """The texture coordinates (rows x columns x 2) of falling water, going on from its lip's (`first`)."""
    down = np.diff(rows.points[:, 1:-1], axis=0).mean(1)
    steps, out = np.linalg.norm(down, axis=1), np.linalg.norm(down[:, :2], axis=1)
    haste = np.clip(1 + HASTE * -down[:, 2] / np.maximum(out, 1), 1, FASTEST)
    along = np.r_[0.0, np.cumsum(steps / (ALONG * haste))]
    return np.stack([first[:, 0] + (rows.across - rows.across[0]) / ACROSS, first[:, 1] + along[:, None]], 2)


def _run_down(reach: Reach, fall, rows: Rows, lip: np.ndarray) -> None:
    """Run the surface of `reach` on from its points `lip` down the `rows` of `fall`, and note the fall."""
    high, wide = rows.across.shape
    alpha = np.full((high, wide), DEEP)
    alpha[:, [0, -1]] *= rows.met
    new, count = (high - 1) * wide, len(reach.points)
    index = np.r_[lip, count + np.arange(new)]
    reach.uvs = np.vstack([reach.uvs, falling_uvs(rows, reach.uvs[lip])[1:].reshape(-1, 2)])
    reach.points = np.vstack([reach.points, rows.points[1:].reshape(-1, 3)])
    reach.alpha = np.r_[reach.alpha, alpha[1:].ravel()]
    reach.flow = np.vstack([reach.flow, np.tile(fall.heading, (new, 1))])
    reach.slope = np.r_[reach.slope, np.zeros(new)]
    reach.quads = np.vstack([reach.quads, index[grid_quads(high, wide)]])
    reach.falls.append((fall, rows))
