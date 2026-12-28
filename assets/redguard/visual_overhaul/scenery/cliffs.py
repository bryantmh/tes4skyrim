"""Fit Skyrim's own cliffs to the steep land of the island: which one stands where, how large and how deep.

The meshes are open where Skyrim buries them. Here the rim of every opening must lie in the land, so none shows a hole
and none can float. See: docs/commentary/assets_redguard_visual_overhaul.md#scenery
"""
from dataclasses import dataclass

import numpy as np
from scipy import ndimage
import shapely

from asset_convert.nif.render_shapes import diffuse_of, points_of, shapes_of
from asset_convert.nif.sse_nif import read_nif
from asset_convert.sources.skyrim_assets import get_asset_bytes
from scenery import moat
from tes4_export.redguard_swaps import TABLE

#: Rise over run from which land is a cliff, the lowest that gets rock, and the least height of a cliff.
STEEP, SUNKEN, LEAST = .95, -160.0, 170.0
#: What the texture of the rock itself is named: the other shapes are dirt and gravel lying on it.
STONE = "mountainslab"
#: Side of a cell of the maps of what is covered, and units between the points measured on a mesh.
CELL, GAP = 64.0, 48.0
#: A rock's height as shares of its cliff's, and turns off the fall of the land.
SHARES, TURNS = (1.25, .95, .7), (-.45, 0, .45)
#: The sizes allowed of rocks and mountains on the coast and the hills.
SIZES = {"rockcliff": (.55, 1.7), "mountain": (.18, .5)}
#: Those on the low banks of the moat's canyon, where single boulders lie between them.
LOW_SIZES = {"rockcliff": (.28, 1.3), "mountain": (.18, .4), "rockl": (.5, 1.5)}
#: The canyon: how far from its water its banks reach, how far rocks may stand out into it, and how near to masonry.
BANKS, INTO, JOINT = 800.0, 110.0, 10.0
#: How far in (of its depth) and down (of its height) a rock is tried, the least buried first.
PUSHES, SINKS = np.linspace(-.45, .8, 14), (.03, .12, .25, .4)
#: The rim must be this far under the land.
UNDER = 6.0
#: Units kept free round paths and models, and over a path for the heads of those on it.
CLEAR, HEADROOM = 40.0, 150.0
#: The share of what shows of a rock that must be cliff not yet covered, and the least of it, in cells; then the canyon's.
FRESH, WORTH, LOW_FRESH, LOW_WORTH = .3, 12, .2, 6
#: A rock stands if what shows of it comes this near its cliff's foot; else this share must be on rocks that stand.
STANDS, LEANS = 70.0, .12
#: The most of what shows of a rock that may lie apart from the rest: points of a buried cliff look like loose shards.
SHARDS = .04
#: Nothing stands farther out than this: the land ends at the map's edge.
EDGE = 31000.0


@dataclass
class Rock:
    """One mesh turned to face +y: its rim's and its surface's points, and its low and high corner."""

    turn: float
    rim: np.ndarray
    skin: np.ndarray
    low: np.ndarray
    high: np.ndarray


def triangles(name, only=""):
    """The (n, 3, 3) triangles of the table's piece `name`, from the installed Skyrim: of shapes whose texture's path has `only`."""
    out = []
    for shape in shapes_of(read_nif(get_asset_bytes(f"meshes/{TABLE['scenery'][name]['mesh']}.nif"))):
        if only not in diffuse_of(shape).lower():
            continue
        out.append(np.asarray(points_of(shape))[[(t.v_1, t.v_2, t.v_3) for t in shape.data.triangles]])
    return np.concatenate(out).astype(float)


def rim_of(tris):
    """Points along every edge that no other triangle runs back along: the outline of the mesh's openings.

    Direction matters, for some meshes lay a second shape right on the first, and its triangles close nothing.
    """
    _, own = np.unique(tris.reshape(-1, 3).round(1), axis=0, return_inverse=True)
    own, count = own.reshape(-1, 3), own.max() + 1
    edges = np.concatenate([own[:, [0, 1]], own[:, [1, 2]], own[:, [2, 0]]])
    ends = np.concatenate([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]])
    lone = ~np.isin(edges[:, 0] * count + edges[:, 1], edges[:, 1] * count + edges[:, 0])
    share = np.linspace(0, 1, 7)[:, None, None]
    return (ends[lone, 0] * (1 - share) + ends[lone, 1] * share).reshape(-1, 3)


def spread(corners, gap):
    """Points no farther than `gap` apart over (n, 3, 3) triangles."""
    longest = np.linalg.norm(corners - np.roll(corners, 1, 1), axis=2).max(1)
    counts, out = np.clip(np.ceil(longest / gap), 1, 60).astype(int), []
    for count in np.unique(counts):
        a, b = np.divmod(np.arange((count + 1) ** 2), count + 1)
        share = np.column_stack([a, b])[a + b <= count] / count
        out.append(np.einsum("kc,ncj->nkj", np.column_stack([share, 1 - share.sum(1)]), corners[counts == count]).reshape(-1, 3))
    return np.concatenate(out)


def turned(points, angle):
    """Points turned about z by `angle`, counterclockwise."""
    c, s = np.cos(angle), np.sin(angle)
    return points @ np.array([[c, s, 0], [-s, c, 0], [0, 0, 1]])


def rock(name):
    """The piece `name`, its closed side to +y. An open mesh's normals add up to the way it faces."""
    tris = triangles(name)
    face = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]).sum(0)
    turn = np.pi / 2 - np.arctan2(face[1], face[0])
    size = 3 if name.startswith("mountain") else 1
    skin = turned(spread(tris, GAP * size), turn)
    return Rock(turn, turned(rim_of(triangles(name, STONE)), turn), skin, skin.min(0), skin.max(0))


def cliff_at(heights, spot, down):
    """(foot height, brow height, middle place) of the cliff that `spot` lies on, along the way `down` it."""
    off = np.arange(-2200, 2201, 64.0)
    line = moat.land_at(heights, spot + down * off[:, None])
    falls, low = -np.diff(line) / 64 > .55, len(off) // 2
    high = low
    while low > 0 and falls[low - 1]:
        low -= 1
    while high < len(falls) and falls[high]:
        high += 1
    return line[high], line[low], spot + down * (off[low] + off[high]) / 2


class Ground:
    """The land, what must stay clear on it, and what is covered so far, in cells of CELL units."""

    def __init__(self, heights, paths, models, ways=None):
        """Map the cliffs away from the moat, or those of its canyon with the `ways` up it, and the (n, 3) points of those, of
        `paths` and of `models`."""
        self.heights, side = heights, int(65536 / CELL)
        middles = (np.arange(side) + .5) * CELL + moat.FIRST
        self.land = moat.land_at(heights, np.stack(np.meshgrid(middles, middles), -1))
        slope = np.hypot(*np.gradient(ndimage.gaussian_filter(self.land, .7), CELL))
        inside, canyon = np.abs(middles) < EDGE, ways is not None
        self.closed = ~(inside & inside[:, None])
        self.sizes, self.fresh, self.worth = (LOW_SIZES, LOW_FRESH, LOW_WORTH) if canyon else (SIZES, FRESH, WORTH)
        self.steep = (slope > STEEP) & (self.land > SUNKEN) & ~self.closed
        if canyon:
            grid = moat.middles(side, CELL)
            self.closed |= shapely.contains_xy(shapely.union(moat.built().buffer(JOINT), moat.channel().buffer(-INTO)), *grid)
            self.steep &= shapely.contains_xy(moat.channel().buffer(BANKS), *grid) & ~self.closed
        else:
            trench = ndimage.binary_dilation(moat.near(self.land.shape, CELL), iterations=4)
            self.closed |= trench
            self.steep &= ~trench
        self.floor, self.roof = np.full(self.land.shape, np.inf), np.full(self.land.shape, -np.inf)
        reach = int(np.ceil(CLEAR / CELL))
        for points, over in ((paths, HEADROOM), (models, 0.0)):
            at = self.cells(points)
            np.minimum.at(self.floor, at, points[:, 2])
            np.maximum.at(self.roof, at, points[:, 2] + over)
        self.floor, self.roof = ndimage.minimum_filter(self.floor, 2 * reach + 1), ndimage.maximum_filter(self.roof, 2 * reach + 1)
        if canyon:
            np.minimum.at(self.floor, self.cells(ways), ways[:, 2])
            np.maximum.at(self.roof, self.cells(ways), ways[:, 2] + HEADROOM)

    def cells(self, points):
        """(rows, columns) of the cells of places."""
        at = np.clip(((points[:, :2] - moat.FIRST) / CELL).astype(int), 0, len(self.land) - 1)
        return at[:, 1], at[:, 0]

    def shown(self, points):
        """((rows, columns), tops) of the cells where a rock of these points shows over the land; None if it is in the way or in pieces."""
        points = points[points[:, 2] > moat.land_at(self.heights, points[:, :2])]
        if not len(points):
            return None
        rows, cols = self.cells(points)
        order = np.lexsort((points[:, 2], rows * len(self.land) + cols))
        key = (rows * len(self.land) + cols)[order]
        last = np.append(np.flatnonzero(np.diff(key)), len(key) - 1)
        at, tops = np.divmod(key[last], len(self.land)), points[order[last], 2]
        lows = np.minimum.reduceat(points[order, 2], np.append(0, last[:-1] + 1))
        blocked = self.closed[at] | (tops > self.floor[at]) & (lows < self.roof[at])
        return None if blocked.any() or self.shards(at) > SHARDS else (at, tops)

    @staticmethod
    def shards(at):
        """The share of the cells `at` that lie apart from the largest patch of them."""
        rows, cols = (axis - axis.min() for axis in at)
        patch = np.zeros((rows.max() + 1, cols.max() + 1), bool)
        patch[rows, cols] = True
        sizes = np.bincount(ndimage.label(patch, np.ones((3, 3)))[0].ravel())[1:]
        return 1 - sizes.max() / sizes.sum()


def buried(ground, piece, spot, foot, way, scale):
    """The place of the origin of `piece` at which its whole rim is in the land, the least buried found; None without one."""
    turn = np.arctan2(way[1], way[0]) - np.pi / 2
    rim, size = turned(piece.rim, turn) * scale, (piece.high - piece.low) * scale
    middle = turned((piece.low + piece.high)[None] / 2, turn)[0] * scale
    for sink in SINKS:
        base = np.array([*(spot - middle[:2]), foot - piece.low[2] * scale - sink * size[2]])
        for push in PUSHES:
            at = base - np.array([*way, 0]) * push * size[1]
            spots = rim + at
            if (moat.land_at(ground.heights, spots[:, :2]) - spots[:, 2]).min() > UNDER:
                return at, turn
    return None


def candidates(job):
    """Every rock that fits the cliff at one place: [(name, origin, turn, scale, foot height)]."""
    ground, pieces, spot, way = job
    foot, brow, middle = cliff_at(ground.heights, spot, way)
    tall, out = brow - foot, []
    for name, piece in pieces.items() if tall >= LEAST else ():
        low, high = next((sizes for kind, sizes in ground.sizes.items() if name.startswith(kind)), (np.inf, 0))
        for scale in (share * tall / (piece.high - piece.low)[2] for share in SHARES):
            for turn in TURNS if low <= scale <= high else ():
                facing = turned(np.array([[*way, 0]]), turn)[0, :2]
                found = buried(ground, piece, middle, foot, facing, scale)
                if found and ground.shown(turned(piece.skin, found[1]) * scale + found[0]):
                    out.append((name, *found, scale, foot))
    return out


def chosen(ground, pieces, found, covered):
    """The rocks of `found` that cover the cliffs, each time the one that covers most of what is not `covered` (a map) yet."""
    shows = [ground.shown(turned(pieces[name].skin, turn) * scale + at) for name, at, turn, scale, _ in found]
    out = []
    for _ in range(2):
        worth = np.array([ground.steep[cells].sum() for cells, _ in shows], float)
        while worth.max() >= ground.worth:
            i = int(worth.argmax())
            cells, tops = shows[i]
            fresh = (ground.steep[cells] & ~covered[cells]).sum()
            if fresh < worth[i]:
                worth[i] = fresh
                continue
            worth[i] = 0
            stands = ground.land[cells].min() - found[i][4] < STANDS or covered[cells].mean() > LEANS
            if stands and fresh >= ground.fresh * len(tops):
                covered[cells] = True
                out.append(found[i])
    print(f"{len(out)} cliffs cover {(covered & ground.steep).sum() / ground.steep.sum():.0%} of the steep land")
    return out
