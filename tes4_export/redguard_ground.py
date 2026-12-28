"""Redguard's ground squares as Skyrim land grounds: transition pictures laid as mixes of plain grounds, six a quadrant.

Ported from TamrielMerge's RgTileMix and the ground part of RgPluginBuilder.BuildTerrain, permission granted. Shares
are one (tile, row, column) array per world: row 0 is the south vertex row, 513 vertices each way.
See: docs/commentary/tes4_export_redguard.md#ground-blending
"""

import math

import numpy as np

from .redguard_formats import WLD_SIZE

#: Terrain tiles Redguard draws as water.
WATER_TILES = frozenset((0, 5, 30, 31))
#: The one ground all water tiles are laid as.
WATER_KEY = min(WATER_TILES)
#: Pictures that are steps of one painted transition (mean colors within 14 of 255), laid as the one they are steps of.
ALIKE = {34: 2, 29: 28, 33: 28, 35: 37, 36: 37, 38: 37, 42: 3, 47: 46, 9: 4, 13: 4, 40: 4, 41: 4}
#: Ground tiles a WLD can name (its texture byte's low six bits).
TILES = 64
#: Colour distance (of 255) under which a picture's four corners make it plain ground.
PLAIN_SPREAD = 30
#: Ground textures a quadrant can hold.
MAX_GROUNDS = 6
#: Share of a quadrant under which a ground is a scrap that makes way for the greens' rim, or a trail.
SCRAP = 0.14
#: Rounds after which a crowded quadrant gives up the world's rarest ground instead of its own least.
BY_WORLD_PASS = 30
MAX_PASSES = 2000
#: Vertices along a quadrant's side, and the step between quadrants.
QUAD = 17
QUAD_STEP = 16
VERTS_PER_SIDE = 2 * WLD_SIZE + 1


def corner_at(turn: int, east: int, south: int, way: tuple) -> int:
    """The picture corner (0 TL, 1 TR, 2 BL, 3 BR) at a square's world corner under a laying (mode, rows north)."""
    mode, north = way
    u, v = east, (1 - south) if north else south
    if mode == 2:
        u, v = (1 - u) if turn & 1 else u, (1 - v) if turn & 2 else v
    elif mode == 3:
        u, v = (1 - u) if turn & 2 else u, (1 - v) if turn & 1 else v
    else:
        u = 1 - u if mode >= 4 else u
        for _ in range(turn):
            u, v = (v, 1 - u) if mode % 2 == 1 else (1 - v, u)
    return v * 2 + u


def _corner_colours(img, palette: np.ndarray) -> list:
    """The mean colour of a quarter-wide patch in each corner of a picture (TL, TR, BL, BR)."""
    rgb = palette[np.frombuffer(img.pixels, np.uint8).reshape(img.height, img.width)]
    pw, ph = max(1, img.width // 4), max(1, img.height // 4)
    return [rgb[y:y + ph, x:x + pw].reshape(-1, 3).mean(0)
            for y, x in ((0, 0), (0, img.width - pw), (img.height - ph, 0), (img.height - ph, img.width - pw))]


def _spread(colours: list) -> float:
    """The widest colour distance between two of a picture's corners."""
    return max(float(np.linalg.norm(a - b)) for a in colours for b in colours)


class TileMix:
    """Each square's picture read at its corners as plain grounds, laid the way neighbours agree most (RgTileMix)."""

    def __init__(self, world, bank: dict, palette: list, usable):
        """Read the pictures `world` uses from `bank` through `palette`; `usable(tile)` says a ground can be laid."""
        raw = np.array(world.texture, np.uint8).reshape(WLD_SIZE, WLD_SIZE)
        self.tiles, self.turns = raw & 0x3F, raw >> 6
        pal = np.array(palette, float)
        colour = {t: _corner_colours(bank[t], pal) for t in sorted(set(self.tiles.flat))
                  if t in bank and bank[t].width >= 4 and bank[t].height >= 4}
        self.mean = {t: sum(c) / 4 for t, c in colour.items()}
        plain = {t: self.mean[t] for t, c in colour.items() if _spread(c) < PLAIN_SPREAD and usable(t)}
        self.table = np.repeat(np.arange(TILES)[:, None], 4, 1)
        for t, c in colour.items():
            if t not in plain and plain:
                self.table[t] = [min(plain, key=lambda p, cc=cc: float(np.linalg.norm(plain[p] - cc))) for cc in c]
        self.way = max(((m, n) for m in range(6) for n in (False, True)), key=lambda w: self._agree(self._squares(w)))
        self.points = self._points(self._squares(self.way))

    def _squares(self, way: tuple) -> dict:
        """{(east, south): each square's plain ground at that corner} under a laying."""
        out = {}
        for east in (0, 1):
            for south in (0, 1):
                pick = np.array([corner_at(turn, east, south, way) for turn in range(4)])
                out[(east, south)] = self.table[self.tiles, pick[self.turns]]
        return out

    @staticmethod
    def _agree(sq: dict) -> int:
        """Grid points whose four squares give the same ground there."""
        a, b, c, d = sq[(1, 1)][:-1, :-1], sq[(0, 1)][:-1, 1:], sq[(1, 0)][1:, :-1], sq[(0, 0)][1:, 1:]
        return int(((a == b) & (b == c) & (c == d)).sum())

    @staticmethod
    def _points(sq: dict) -> np.ndarray:
        """The four squares' grounds at every grid point (gz, gx), 257 x 257 x 4, squares clamped to the map."""
        n = WLD_SIZE + 1
        lo, hi = np.clip(np.arange(n) - 1, 0, WLD_SIZE - 1), np.clip(np.arange(n), 0, WLD_SIZE - 1)
        return np.stack([sq[(1, 1)][np.ix_(lo, lo)], sq[(0, 1)][np.ix_(lo, hi)],
                         sq[(1, 0)][np.ix_(hi, lo)], sq[(0, 0)][np.ix_(hi, hi)]], -1)

    def nearest(self, tile: int, among) -> int:
        """The ground among these nearest a ground in colour (the lowest, of a ground with no picture)."""
        among = sorted(among)
        if tile not in self.mean:
            return among[0]
        return min(among, key=lambda t: float(np.linalg.norm(self.mean[t] - self.mean[tile]))
                   if t in self.mean else math.inf)


def ground_shares(mix: TileMix, usable) -> np.ndarray:
    """(tile, row, column) shares of every vertex: its grid points' grounds by nearness, summing to 1; water is one
    ground, and so are pictures that look alike."""
    n = VERTS_PER_SIDE
    gx = np.broadcast_to(np.arange(n) / 2.0, (n, n))
    gz = np.broadcast_to((WLD_SIZE - np.arange(n) / 2.0)[:, None], (n, n))
    x0, z0 = np.floor(gx).astype(int), np.floor(gz).astype(int)
    fx, fz = gx - x0, gz - z0
    shares = np.zeros((TILES, n, n), np.float32)
    rows, cols = np.indices((n, n))
    for dx, dz, f in ((0, 0, (1 - fx) * (1 - fz)), (1, 0, fx * (1 - fz)), (0, 1, (1 - fx) * fz), (1, 1, fx * fz)):
        grounds = mix.points[np.clip(z0 + dz, 0, WLD_SIZE), np.clip(x0 + dx, 0, WLD_SIZE)]
        for k in range(4):
            np.add.at(shares, (grounds[..., k], rows, cols), f / 4)
    for tile, laid in (dict.fromkeys(WATER_TILES - {WATER_KEY}, WATER_KEY) | ALIKE).items():
        if usable(laid):
            shares[laid] += shares[tile]
            shares[tile] = 0
    for tile in range(TILES):
        if shares[tile].any() and not usable(tile):
            shares[tile] = 0
    total = shares.sum(0)
    np.divide(shares, total, out=shares, where=total > 0)
    return shares


def quadrant(qx: int, qy: int) -> tuple:
    """The (tile, row, column) slice of quadrant (qx, qy) of the world's 32 x 32."""
    return np.s_[:, qy * QUAD_STEP:qy * QUAD_STEP + QUAD, qx * QUAD_STEP:qx * QUAD_STEP + QUAD]


def whole_shares(shares: np.ndarray) -> np.ndarray:
    """A quadrant's `shares` (a row a ground, first the BASE, which takes what the rest leave) as whole 255ths adding up
    to 255 at every vertex, so a ground of no share shows nowhere. See: docs/commentary/tes4_export_redguard.md#grass-hair
    """
    parts = np.array(shares, float)
    parts[0] += np.maximum(1 - parts.sum(0), 0)
    parts *= 255 / parts.sum(0)
    whole = np.floor(parts)
    rank = np.argsort(np.argsort(whole - parts, axis=0, kind='stable'), axis=0, kind='stable')
    return (whole + (rank < np.round(255 - whole.sum(0)))).astype(int)


class Crowding:
    """Grounds taken out of quadrants holding more than six, from the vertices themselves so neighbours stay alike."""

    def __init__(self, shares: np.ndarray, mix: TileMix, rims: np.ndarray, trail=(None, None)):
        """Work on `shares` in place; quadrants of `rims` leave a twin room, the `trail`'s keep its ground."""
        self.shares, self.mix, self.rims, self.trail = shares, mix, rims, trail
        self.common = shares.sum((1, 2))
        self.side = (shares.shape[1] - 1) // QUAD_STEP

    def run(self) -> int:
        """Pass over the quadrants until none holds more than six grounds; the grounds taken out."""
        merged = 0
        for pass_no in range(MAX_PASSES):
            done = merged
            for qy in range(self.side):
                for qx in range(self.side):
                    merged += self._settle(qx, qy, pass_no >= BY_WORLD_PASS)
            if merged == done:
                break
        return merged

    def _settle(self, qx: int, qy: int, by_world: bool) -> int:
        """Take grounds out of one quadrant until it holds six, and in the early passes a rim's scrap too; how many."""
        block, taken = self.shares[quadrant(qx, qy)], 0
        trod = self.trail[0] is not None and bool(self.trail[1][quadrant(qx, qy)[1:]].any())
        while True:
            totals = block.sum((1, 2))
            if trod:
                totals[self.trail[0]] = np.inf
            kept = [int(t) for t in np.flatnonzero(totals)]
            room = int(self.rims[qy, qx]) + trod
            scrap = (not by_world and len(kept) > MAX_GROUNDS - room and totals[kept].min() < SCRAP * QUAD * QUAD)
            if len(kept) <= MAX_GROUNDS and not scrap:
                return taken
            least = min(kept, key=lambda t: (self.common[t], t) if by_world else (totals[t], t))
            kept.remove(least)
            kind = [t for t in kept if (t in WATER_TILES) == (least in WATER_TILES)] or kept
            self._take(block, least, kind, (qx, qy, by_world))
            taken += 1

    def _take(self, block: np.ndarray, least: int, kind: list, where: tuple) -> None:
        """Share `least` out among each vertex's other grounds; a vertex of it alone takes a kept ground."""
        has = block[least] > 0
        block[least] = 0
        rest = block.sum(0)
        mixed = has & (rest > 0)
        block[:, mixed] /= rest[mixed]
        stand = self.mix.nearest(least, kind)
        for ly, lx in zip(*np.nonzero(has & (rest <= 0))):
            block[self._lone_ground(least, kind, stand, where, (int(ly), int(lx))), ly, lx] = 1

    def _lone_ground(self, least: int, kind: list, stand: int, where: tuple, at: tuple) -> int:
        """A lone vertex's new ground: on the quadrant's edge, one its neighbour quadrants hold too where there is one."""
        qx, qy, by_world = where
        ly, lx = at
        if by_world or 0 < ly < QUAD - 1 and 0 < lx < QUAD - 1:
            return stand
        shared = set(kind)
        for oy in range(-1 if ly == 0 else 0, (1 if ly == QUAD - 1 else 0) + 1):
            for ox in range(-1 if lx == 0 else 0, (1 if lx == QUAD - 1 else 0) + 1):
                if (ox or oy) and 0 <= qx + ox < self.side and 0 <= qy + oy < self.side:
                    shared &= self.grounds_of(qx + ox, qy + oy)
        return self.mix.nearest(least, shared) if shared else stand

    def grounds_of(self, qx: int, qy: int) -> set:
        """The grounds quadrant (qx, qy) holds."""
        return {int(t) for t in np.flatnonzero(self.shares[quadrant(qx, qy)].any((1, 2)))}
