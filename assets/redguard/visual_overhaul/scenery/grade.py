"""The ground about the moat's walls: dug out under them, and level with their paving behind them.

A land vertex is 128 units from the next, so the ground under the edge of a wall is a slope between vertices on both sides
of it. `settled` finds the heights that hide the ground wherever masonry stands and bring it up to the paving's edge.
See: docs/commentary/assets_redguard_visual_overhaul.md#grade
"""
from dataclasses import dataclass

import numpy as np
from scipy import ndimage
from scipy.optimize import LinearConstraint, milp
from scipy.sparse import coo_matrix, csr_matrix, eye, hstack
import shapely

from scenery.moat import FIRST, RAMPART, REACH, RISE, TOP, TOWER, VERTEX, WALK, WALKS, WATER, WIDE, bed, built, lines, strip, towers, vertices

#: How far behind the paving the ground is level with it, and how little under it the land lies there and beneath it.
APRON, FLUSH, HIDDEN = 80.0, 6.0, 3.0
#: The corners of the four halves that a square of land can be cut into, one way or the other, as (row, column) steps.
HALVES = np.array([[(0, 0), (0, 1), (1, 1)], [(0, 0), (1, 1), (1, 0)], [(0, 0), (0, 1), (1, 0)], [(0, 1), (1, 1), (1, 0)]])


@dataclass
class Samples:
    """Places on the land: the index of the three vertices each lies between, their weights, and the ground they are in."""

    corners: np.ndarray
    weights: np.ndarray
    places: np.ndarray

    def of(self, ids):
        """The matrix that gives the height of each place from the heights of the vertices `ids`."""
        rows = np.repeat(np.arange(len(self.corners)), 3)
        return coo_matrix((self.weights.ravel(), (rows, np.searchsorted(ids, self.corners.ravel()))), (len(self.corners), len(ids))).tocsr()


def dug(heights):
    """The island's heights with the ground under the walls sunk until they hide it, and what rises over the water
    between the palace's walls and the city's dug to its bed; none is raised."""
    out, low, grid = heights.copy(), bed(heights), vertices(len(heights))
    for line in lines().values():
        run = line.run(0, line.along[-1])
        for first, last, level in ((WALK + REACH, TOP, RAMPART - RISE), (REACH, WALK + REACH, WALKS - RISE), (0, REACH, low)):
            out = np.where(shapely.contains_xy(strip(run, first, last), *grid), np.minimum(out, level), out)
    water = shapely.intersection_all([strip(line.run(0, line.along[-1]), -WIDE, 0) for line in lines().values()])
    return np.where(shapely.contains_xy(water, *grid) & (out > low + WATER), low, out)


def behind(depth):
    """The ground `depth` behind the paving, clear of the towers that end the city's."""
    runs = [line.run(*((0, line.along[-1]) if name == "palace" else (TOWER, line.along[-1] - TOWER))) for name, line in lines().items()]
    return shapely.union_all([strip(run, TOP, TOP + depth) for run in runs]).difference(built().buffer(1))


def sampled(region, halves, size):
    """The Samples at the corners of what each of the (n, 3, 2) `halves` of land has in a `region`: the ground there is
    nowhere higher or lower."""
    corners = halves[..., ::-1] * VERTEX + FIRST
    shapes = shapely.polygons(corners)
    held = np.flatnonzero(shapely.intersects(region, shapes))
    parts = shapely.intersection(shapes[held], region)
    solid = shapely.area(parts) > 1
    places, which = shapely.get_coordinates(parts[solid], return_index=True)
    owner = held[solid][which]
    frames = np.concatenate([corners[owner].transpose(0, 2, 1), np.ones((len(owner), 1, 3))], 1)
    weights = np.linalg.solve(frames, np.column_stack([places, np.ones(len(places))])[..., None])[..., 0]
    return Samples(halves[owner] @ (size, 1), weights, places)


def settled(heights, low):
    """The `low` ground that `dug` left of `heights`, brought up behind the walls as near to their paving as it goes unseen."""
    size, apron = len(heights), behind(APRON)
    ring = shapely.union_all([shapely.Polygon(tower.corners) for tower in towers()]).buffer(APRON).difference(built().buffer(1))
    squares = shapely.intersects(apron.union(ring), shapely.box(*(grid[:-1, :-1] + step for step in (0, VERTEX) for grid in vertices(size))))
    halves = (np.argwhere(ndimage.binary_dilation(squares, np.ones((3, 3), bool)))[:, None, None] + HALVES).reshape(-1, 3, 2)
    runs = [line.run(0, line.along[-1]) for line in lines().values()]
    walks, tops = (shapely.union_all([strip(run, *span) for run in runs]) for span in ((-WIDE, WALK), (WALK, TOP - 1)))
    walk, top, level, kept = (sampled(region, halves, size) for region in (walks, tops, apron, ring))
    ids = np.unique(np.concatenate([part.corners.ravel() for part in (walk, top, level, kept)]))
    spots = np.stack([ids % size, ids // size], -1) * VERTEX + FIRST
    now, before = low.ravel()[ids], heights.ravel()[ids]
    front = shapely.contains_xy(shapely.union_all([strip(run, -WIDE, REACH) for run in runs]), *spots.T)
    hidden, seen = shapely.contains_xy(built(), *spots.T) & ~front, np.isin(ids, np.append(level.corners, kept.corners)) & ~front
    least = np.where(hidden, np.minimum(now, bed(heights).ravel()[ids]), np.where(seen, np.minimum(now, before), now))
    most = np.where(seen, np.where(np.isin(ids, level.corners), np.maximum(before, RAMPART), before), now)
    under = [(part.of(ids), limit) for part, limit in ((walk, WALKS - RISE), (top, RAMPART - HIDDEN))]
    wanted = [(level.of(ids), np.full(len(level.places), RAMPART - FLUSH)), (kept.of(ids), np.minimum(kept.of(ids) @ before, RAMPART - FLUSH))]
    out = low.copy()
    out.ravel()[ids] = highest(least, most, [(matrix, np.maximum(limit, matrix @ now)) for matrix, limit in under], wanted)
    return out


def highest(least, most, under, wanted):
    """The heights between `least` and `most`, in steps of the land's, that pass no limit of `under` and lack the least of what is
    `wanted`; both list (matrix, heights at its places)."""
    count, goal = len(least), np.concatenate([heights for _, heights in wanted])
    lacking = eye(len(goal))
    limits = [LinearConstraint(hstack([matrix * RISE, csr_matrix((matrix.shape[0], len(goal)))]), -np.inf, heights) for matrix, heights in under]
    starts = np.cumsum([0] + [len(heights) for _, heights in wanted])
    limits += [LinearConstraint(hstack([matrix * RISE, lacking.tocsr()[start:start + len(heights)]]), heights, np.inf)
               for (matrix, heights), start in zip(wanted, starts)]
    found = milp(np.repeat([0.0, 1.0], (count, len(goal))), constraints=limits, integrality=np.repeat([1, 0], (count, len(goal))),
                 bounds=(np.append(least / RISE, 0 * goal), np.append(most / RISE, goal + np.inf)))
    if not found.success:
        raise ValueError(f"the ground behind the walls cannot be laid: {found.message}")
    return np.round(found.x[:count]) * RISE


def reshaped(heights):
    """The island's heights as they are with the masonry on them, in steps of the land's."""
    return np.round(settled(heights, dug(heights)) / RISE) * RISE
