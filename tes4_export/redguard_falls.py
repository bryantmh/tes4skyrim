"""Redguard's waterfalls: the edge each runs over, the way its water falls to the ground on both sides, and its foam.

See: docs/commentary/tes4_export_redguard.md#falls
"""

import math
from dataclasses import dataclass

import numpy as np
from scipy import ndimage

from asset_convert.nif.waterfall import Ribbon

from .redguard_scene import HALF

#: How far out water lands for the square root of its drop: Redguard's own sheet lands 208 out over a drop of 560.
THROW = 208.0 / math.sqrt(560.0)
#: The points down a fall, as shares of its throw.
STEPS = (0.12, 0.24, 0.36, 0.48, 0.6, 0.7, 0.8, 0.9, 1.0)
#: How much farther than its drop a fall's water goes, under the water it lands in.
UNDER = 1.08
#: The points taken along the curve of a model's falling water.
CURVE = 10
#: How far a fall's water is followed sideways to the ground, how far into it, and how far it spreads in the open.
BESIDE, INTO, SPREAD = 224.0, 20.0, 40.0
#: Heights of the ground lie this far apart; a bank stands this far over the water beside it.
NODE, BANK_RISE = 64.0, 14.0
#: How far behind the lip the foam's rows start, and how far past the landing they end.
BEHIND, BEYOND = (192.0, 128.0, 64.0), (40.0, 100.0, 180.0)
#: How white the foam's rows are: behind the lip, at the lip and at the foot of the fall, and past it.
RISING, LIP_FOAM, FOOT_FOAM, SPENT = (0.0, 0.1, 0.22), 0.36, 1.0, (0.75, 0.35, 0.0)
#: The drop water is white after, however far it still falls; and how far aside foam spreads on open water below.
WHITENS, OPEN_WATER = 280.0, 90.0
#: How solid a fall's body is: behind the lip, at the lip and THICKENS further down, and past its foot.
GATHERING, LIP_BODY, FULL_BODY, SPENDING, THICKENS = (0.0, 0.05, 0.2), 0.4, 0.8, (0.3, 0.0, 0.0), 45.0
#: The foam's speed in still water against a fall's, and the drop it takes to get there.
SLOW, FULL_SPEED_DROP = 0.35, 250.0
#: How far apart the points along a model's edge lie.
EDGE_STEP = 64.0
#: FXLargeSplashChurn (no sheet of rapids), its width, the drop it is full size at, its sizes and how close it is laid.
CHURN, CHURN_WIDTH, CHURN_DROP, CHURN_SIZES, CHURN_OVERLAP = '00103966', 600.0, 700.0, (0.2, 0.8), 0.55
#: FXWaterfallMistBlastLite, over drops of at least MIST_DROP, full size over MIST_FULL, one to so much width.
MIST, MIST_DROP, MIST_FULL, MIST_WIDTH = '0001ACAD', 150.0, 1049.0, 600.0
#: How far over a fall's foot its splash lies, clear of the water there.
SPLASH_RISE = 6.0


# ----------------------------------------------------------------------------
# The fall
# ----------------------------------------------------------------------------

@dataclass
class Fall:
    """Water going over an edge: the `edge`'s points at the water (n x 3, right to left looking downstream), the way it
    leaves each (n x 2 unit vectors), the level it lands on, whether its two end points lie inside banks (a stream's) or
    in the open (a model's), the water's heights at BEHIND (3 x n), and its curve: (out, share of the drop) from the lip
    to the foot, thrown water's when None."""
    edge: np.ndarray
    out: np.ndarray
    foot: float
    banked: bool = False
    behind: np.ndarray = None
    curve: np.ndarray = None

    @property
    def lip(self) -> np.ndarray:
        """The middle of the edge."""
        return self.edge.mean(0)

    @property
    def path(self) -> np.ndarray:
        """The curve the water falls along, going on under the water it lands in."""
        shares = np.r_[0.0, STEPS]
        reach = throw((self.edge[:, 2] - self.foot).max())
        curve = np.column_stack([reach * shares, shares ** 2]) if self.curve is None else self.curve
        return np.vstack([curve, [curve[-1, 0] + (curve[-1, 0] - curve[-2, 0]) * (UNDER - 1), UNDER]])

    @property
    def heading(self) -> np.ndarray:
        """The way the whole fall runs."""
        mean = self.out.sum(0)
        return mean / max(np.linalg.norm(mean), 1e-9)


@dataclass
class Effect:
    """A Skyrim effect to place: its Skyrim.esm form, point, (x, y, z) angles and scale."""
    form: str
    point: tuple
    angles: tuple
    scale: float


def facing(heading) -> float:
    """The z angle that turns an effect running along its own -y to run along `heading`."""
    return math.atan2(-heading[0], -heading[1]) % math.tau


def throw(drop):
    """How far out water lands after `drop`."""
    return THROW * np.sqrt(np.maximum(drop, 1.0))


def left_of(ways: np.ndarray) -> np.ndarray:
    """Unit vectors turned a quarter turn left."""
    return np.stack([-ways[..., 1], ways[..., 0]], -1)


def ground_at(fine: np.ndarray, places: np.ndarray) -> np.ndarray:
    """The heights of `fine` (nodes NODE apart, rows from the north) at x, y `places`."""
    rows, cols = (HALF - places[..., 1]) / NODE, (places[..., 0] + HALF) / NODE
    return ndimage.map_coordinates(fine, [rows, cols], order=1, mode='nearest')


# ----------------------------------------------------------------------------
# Edges
# ----------------------------------------------------------------------------

def edge_chains(sides: list) -> list:
    """The runs of `sides`, each (from node, to node, outward x, outward y), that follow on from one another."""
    after, starts = {side[0]: side for side in sides}, {side[0] for side in sides} - {side[1] for side in sides}
    chains = []
    for start in sorted(starts) + sorted(set(after) - starts):
        chain = []
        while start in after:
            chain.append(after.pop(start))
            start = chain[-1][1]
        if chain:
            chains.append(chain)
    return chains


def fall_over(chain: list, points: np.ndarray, foot: float) -> Fall:
    """The fall over a `chain` of an edge's sides, whose nodes' water stands at `points`."""
    nodes = [chain[0][0]] + [side[1] for side in chain]
    ways = np.array([side[2:] for side in chain], float)
    out = np.vstack([ways[:1], ways]) + np.vstack([ways, ways[-1:]])
    for _ in range(2):
        out = out + np.vstack([out[:1], out[:-1]]) + np.vstack([out[1:], out[-1:]])
    return Fall(points[nodes], out / np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-9), foot, True)


def model_fall(polygons: list) -> Fall:
    """The waterfall a model's falling faces draw: over their upstream edge, down to their foot."""
    points = np.concatenate(polygons)
    top, foot = points[:, 2].max(), points[:, 2].min()
    band = (top - foot) / 4
    lip, landing = (points[mask].mean(0) for mask in (points[:, 2] >= top - band / 2, points[:, 2] <= foot + band))
    heading = landing[:2] - lip[:2]
    if np.linalg.norm(heading) < 1:
        heading = np.linalg.eigh(np.cov(points[:, :2].T))[1][:, 0]
    heading = heading / np.linalg.norm(heading)
    left = left_of(heading)
    along, across = points[:, :2] @ heading, points[:, :2] @ left
    start = along.min()
    level = points[along <= start + 1, 2].max()
    side = np.linspace(across.min(), across.max(), max(2, round(np.ptp(across) / EDGE_STEP) + 1))
    edge = np.column_stack([start * heading + side[:, None] * left, np.full(len(side), level)])
    curve = _model_curve(along - start, points[:, 2], level, foot)
    return Fall(edge, np.tile(heading, (len(side), 1)), float(foot), False, np.full((len(BEHIND), len(side)), level), curve)


def _model_curve(out: np.ndarray, z: np.ndarray, level: float, foot: float) -> np.ndarray:
    """The curve of a model's falling water: over the outermost of its points (`out` from the lip, at `z`) at each height,
    its corners rounded, never over the water's `level`."""
    outer = [(0.0, level)]
    for height in sorted(set(np.round(np.minimum(z, level))), reverse=True):
        far = out[np.minimum(z, level) >= height - 0.5].max()
        if far > outer[-1][0] or height < outer[-1][1]:
            outer.append((far, height))
    line = np.array(outer + [(outer[-1][0], foot)])
    for _ in range(3):
        cut = np.stack([0.75 * line[:-1] + 0.25 * line[1:], 0.25 * line[:-1] + 0.75 * line[1:]], 1).reshape(-1, 2)
        line = np.vstack([line[:1], cut, line[-1:]])
    length = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))]
    at = np.linspace(0, length[-1], CURVE)
    return np.column_stack([np.interp(at, length, line[:, 0]), (level - np.interp(at, length, line[:, 1])) / (level - foot)])


def bank_heights(top: float, foot: float) -> list:
    """The least heights of the land's vertices out along a fall's side, 128 apart from its lip on, for its water to
    meet ground all the way down."""
    drop, reach = top - foot, throw(top - foot)

    def level(out):
        """The falling water's height `out` from the lip."""
        return top - drop * min(out / reach, 1.0) ** 2
    heights = [top + BANK_RISE]
    for out in (128.0, 256.0):
        if out == 128.0 or out < reach:
            heights.append(max(level(out), 2 * level(out - 64) + BANK_RISE - heights[-1]) + BANK_RISE)
    return [min(height, heights[0]) for height in heights]


# ----------------------------------------------------------------------------
# The water
# ----------------------------------------------------------------------------

@dataclass
class Rows:
    """Rows of points across a fall, right to left (rows x columns x 3), how far left of its first middle point each
    lies, and whether its two ends meet the ground (rows x 2)."""
    points: np.ndarray
    across: np.ndarray
    met: np.ndarray


def _to_ground(start: np.ndarray, aside: np.ndarray, level: float, most: float, fine: np.ndarray) -> tuple:
    """(how far `aside` of `start` the ground stands over water at `level`, and a little into it; whether it does)."""
    far = np.arange(0.0, most + 1, 4.0)
    over = ground_at(fine, start + far[:, None] * aside) >= level
    return (far[over.argmax()] + INTO, True) if over.any() else (most, False)


def _rows(fall: Fall, out: np.ndarray, levels: np.ndarray, fine: np.ndarray, most) -> Rows:
    """The rows `out` (rows,) from the lip of `fall` at `levels` (rows x columns), run out to the ground `fine` within
    `most` (rows,) of the edge's ends."""
    inner = slice(1, -1) if fall.banked else slice(None)
    edge, ways, levels = fall.edge[inner], fall.out[inner], levels[:, inner]
    left = left_of(ways)
    along = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(edge[:, :2], axis=0), axis=1))]
    points, across, met = [], [], []
    for row, (step, level) in enumerate(zip(out, levels)):
        places = edge[:, :2] + step * ways
        (right, hit), (last, hit_last) = (_to_ground(places[end], turn * left[end], level[end], most[row], fine)
                                          for end, turn in ((0, -1), (-1, 1)))
        places = np.vstack([places[0] - right * left[0], places, places[-1] + last * left[-1]])
        points.append(np.column_stack([places, np.r_[level[0], level, level[-1]]]))
        across.append(np.r_[-right, along, along[-1] + last])
        met.append((hit, hit_last))
    return Rows(np.array(points), np.array(across), np.array(met))


def falling_rows(fall: Fall, fine: np.ndarray) -> Rows:
    """The water of `fall` down from its edge (its first row, exactly) into the water below, side to side to the ground
    whose heights are `fine`; a model's, falling in the open, spreads a little."""
    out, shares = fall.path.T
    levels = fall.edge[:, 2] - np.outer(shares, fall.edge[:, 2] - fall.foot)
    rows = _rows(fall, out, levels, fine, np.full(len(out), BESIDE) if fall.banked else SPREAD * shares)
    if fall.banked:
        rows.across[0, [0, -1]] = (-np.linalg.norm(fall.edge[1] - fall.edge[0]),
                                   rows.across[0, -2] + np.linalg.norm(fall.edge[-1] - fall.edge[-2]))
        rows.points[0] = fall.edge
    return rows


def foam_ribbon(fall: Fall, falling: Rows, fine: np.ndarray) -> Ribbon:
    """The foam on `fall`: it gathers on the stream behind the lip, whitens down the `falling` water and spreads out over
    the water below."""
    before = _rows(fall, -np.array(BEHIND), fall.behind, fine, np.full(len(BEHIND), BESIDE if fall.banked else 1.0))
    curve = fall.path[:-1]
    after = _rows(fall, curve[-1, 0] + np.array(BEYOND), np.full((len(BEYOND), len(fall.edge)), fall.foot), fine,
                  np.full(len(BEYOND), BESIDE if fall.banked else OPEN_WATER))
    down = len(curve)
    points = np.concatenate([before.points, falling.points[:down], after.points])
    across = np.concatenate([before.across, falling.across[:down], after.across])
    met = np.concatenate([before.met, falling.met[:down], after.met])
    fallen = curve[:, 1] * (fall.lip[2] - fall.foot)
    broken = np.maximum(np.sqrt(np.maximum(curve[:, 1], 0)), np.minimum(fallen / WHITENS, 1))
    white = np.r_[RISING, LIP_FOAM + (FOOT_FOAM - LIP_FOAM) * broken, SPENT]
    body = np.r_[GATHERING, LIP_BODY + (FULL_BODY - LIP_BODY) * np.minimum(fallen / THICKENS, 1), SPENDING]
    fallen = np.r_[np.zeros(len(BEHIND)), fallen, np.zeros(len(BEYOND))]
    speed = SLOW + (1 - SLOW) * np.sqrt(np.minimum(fallen / FULL_SPEED_DROP, 1))
    steps = np.linalg.norm(np.diff(points[:, 1:-1], axis=0), axis=2).mean(1)
    path = np.r_[0.0, np.cumsum(steps * 2 / (speed[1:] + speed[:-1]))]
    clump = 0.8 + 0.2 * np.sin(points[..., 0] / 37.0 + points[..., 1] / 53.0) * np.sin(points[..., 1] / 29.0 + 1)
    foam, body = white[:, None] * clump, np.repeat(body[:, None], across.shape[1], 1)
    for part in (foam, body):
        part[:, [0, -1]] *= met
    return Ribbon(points, across, np.broadcast_to(path[:, None], across.shape), foam, body)


def fall_effects(fall: Fall, falling: Rows) -> list:
    """Splashes along the whole landing of `fall`, close enough to run together, and mist over all but a low one."""
    drop, turn = fall.lip[2] - fall.foot, facing(fall.heading)
    size = float(np.clip(drop / CHURN_DROP, *CHURN_SIZES))
    ends = falling.points[-2, [0, -1], :2]
    width = np.linalg.norm(ends[1] - ends[0])

    def along(form, count, scale, twist):
        """`count` of an effect evenly along the landing, each turned by `twist` more."""
        places = ends[0] + np.outer((np.arange(count) + 0.5) / count, ends[1] - ends[0])
        return [Effect(form, (float(x), float(y), fall.foot + SPLASH_RISE), (0.0, 0.0, (turn + twist * i) % math.tau), scale)
                for i, (x, y) in enumerate(places)]
    churn = along(CHURN, max(1, round(width / (CHURN_WIDTH * size * CHURN_OVERLAP))), size, 2.4)
    mist = along(MIST, max(1, round(width / MIST_WIDTH)), max(drop / MIST_FULL, 0.4), 0.0)
    return churn + mist if drop >= MIST_DROP else churn
