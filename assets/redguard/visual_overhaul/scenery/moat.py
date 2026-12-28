"""The walls on both sides of the palace moat: where they stand, and what is solid of them.

`moat_lines.json` draws the foot of the `palace`'s and the `city`'s wall as straight runs along the water's edge: a walk, and
behind it a rampart. The other `shores` of the water stay as the land has them. `stonework.py` lays the stones that are seen.
See: docs/commentary/assets_redguard_visual_overhaul.md#moat
"""
from dataclasses import dataclass
import json
from pathlib import Path

import numpy as np
from scipy import ndimage
from scipy.ndimage import map_coordinates
import shapely

from parts import sheet
from refine import unit
from skins import step

LINES = json.loads(Path(__file__).with_name("moat_lines.json").read_text("utf-8"))
#: Units between land vertices, the first one's place, the side of a cell, and the step of a height.
VERTEX, FIRST, CELL, RISE = 128.0, -32768.0, 4096.0, 8.0
#: The farthest apart two vertices of one triangle of land can lie: the land needs this much room to rise unseen.
REACH = 182.0
#: The most units of water between the palace's walls and the city's.
WIDE = 400.0
#: How deep a walk is, how far behind the water the rampart's top ends, and the heights of the two.
WALK, TOP, WALKS, RAMPART = 284.0, 566.0, 800.0, 1328.0
TOPS = (WALKS, RAMPART)
#: How far down the back of a wall goes, where the land behind it dips.
SKIRT = 200.0
#: The water stands this far over the bed, the walls' feet this far under the bed.
WATER, FOOT = 60.0, 40.0
#: Units between a wall's stations.
STATION = 128.0
#: How much of a straight stretch its corners keep free of buttresses.
ENDING = 168.0
#: Buttresses: units between two, half their width, how far they stand out, and how far under the top they end.
APART, HALF, OUT, ENDS = 640.0, 58.0, 36.0, (128.0, 56.0)
#: Across the water under the drawbridge, where its heads take the place of buttresses.
BRIDGE = np.array([(10600.0, 11136.0), (11190.0, 11136.0)])
#: Towers that end a wall: half their width, how far they stand out and reach back, and their height over the rampart.
TOWER, FORE, AFT, TALLER = 200.0, 20.0, 600.0, 51.0
#: Stairs: how far they stand out, a step's rise and tread, the landing's length and how far it lies under the walk.
STAIR, STEP, LANDING, LOWER = 122.0, (16.0, 24.0), 90.0, 8.0
#: The height over the water that stays wet, and the light the stones have there.
DAMP, WET = 46.0, (.52, .56, .46)


# ----------------------------------------------------------------------------
# The lines
# ----------------------------------------------------------------------------

@dataclass
class Run:
    """A stretch of one line: its points, the way behind the wall at each (toward its corners' miters), and how far along they lie."""

    points: np.ndarray
    back: np.ndarray
    along: np.ndarray

    def at(self, depth):
        """The line `depth` units behind the water's edge."""
        return self.points + self.back * depth

    def squared(self):
        """The run with its way behind the wall square to it, not toward its corners."""
        way = unit((self.points[-1] - self.points[0])[None])[0]
        return Run(self.points, self.back - np.outer(self.back @ way, way), self.along)


class Line:
    """The foot of one bank's walls: its corners, with the land on the left."""

    def __init__(self, corners, closed):
        """Measure the line through `corners`, which goes on from the last to the first if `closed`."""
        corners = np.array(corners, float)
        self.corners = np.vstack([corners, corners[:1]]) if closed else corners
        ways = unit(np.diff(self.corners, axis=0))
        self.out = np.column_stack([-ways[:, 1], ways[:, 0]])
        before = np.vstack([self.out[-1:] if closed else self.out[:1], self.out])
        after = np.vstack([self.out, self.out[:1] if closed else self.out[-1:]])
        miter = before + after
        self.miter = miter / (miter * after).sum(1)[:, None]
        self.along = np.append(0, np.cumsum(np.linalg.norm(np.diff(self.corners, axis=0), axis=1)))

    def run(self, start, end):
        """The part from `start` to `end` units along, with a point at every corner and station."""
        inner = self.along[(self.along > start + 1) & (self.along < end - 1)]
        marks = np.concatenate([[start], inner, [end]])
        spots = [np.linspace(a, b, max(int(np.ceil((b - a) / STATION)), 1) + 1)[:-1] for a, b in zip(marks[:-1], marks[1:])]
        along = np.append(np.concatenate(spots), end)
        points = np.column_stack([np.interp(along, self.along, axis) for axis in self.corners.T])
        back = np.column_stack([np.interp(along, self.along, axis) for axis in self.miter.T])
        return Run(points, back, along)

    def beside(self, spots):
        """How far along the (n, 2) `spots` lie, by the one straight stretch nearest to their middle."""
        ways = np.diff(self.corners, axis=0) / np.diff(self.along)[:, None]
        middle = spots.mean(0) - self.corners[:-1]
        nearest = np.clip((middle * ways).sum(1), 0, np.diff(self.along))[:, None] * ways
        best = np.linalg.norm(middle - nearest, axis=1).argmin()
        return self.along[best] + (spots - self.corners[best]) @ ways[best]


def lines(depth=0.0):
    """{name: line} of the two walls, `depth` behind the water."""
    out = {}
    for name in ("palace", "city"):
        closed = name == "palace"
        line = Line(LINES[name], closed)
        out[name] = Line((line.corners + line.miter * depth)[:-1 if closed else None], closed)
    return out


def shores(depth):
    """The lines along the water, `depth` before every bank."""
    edges = [Line(corners, False) for corners in LINES["shores"]]
    return [Line(edge.corners - edge.miter * depth, False) for edge in edges] + [lines(-depth)["palace"]]


def towers():
    """The outlines of the towers that end the city's wall, each a closed line from the middle of its back."""
    line, out = lines()["city"], []
    for end in (0, -1):
        way, back = np.array([line.out[end][1], -line.out[end][0]]), line.out[end]
        sides = ((0, AFT), (-TOWER, AFT), (-TOWER, -FORE), (TOWER, -FORE), (TOWER, AFT))
        out.append(Line([line.corners[end] + way * along + back * depth for along, depth in sides], True))
    return out


# ----------------------------------------------------------------------------
# The land
# ----------------------------------------------------------------------------

def land_at(heights, spots):
    """The land's height at (..., 2) places."""
    place = (np.moveaxis(spots, -1, 0)[::-1] - FIRST) / VERTEX
    return map_coordinates(heights, place, order=1, mode="nearest")


def bed(heights):
    """The height of the water's bed for all its banks: the lowest ground three vertices round each."""
    return ndimage.minimum_filter(heights, 7)


def strip(run, near, far):
    """The ground between two depths behind a run."""
    quads = zip(run.at(near)[:-1], run.at(near)[1:], run.at(far)[1:], run.at(far)[:-1])
    return shapely.union_all([shapely.Polygon(quad).buffer(.01) for quad in quads])


def channel():
    """The water between the shores and the palace."""
    return shapely.Polygon(np.vstack(LINES["shores"])).difference(shapely.Polygon(LINES["palace"]))


def built():
    """The ground under all the masonry."""
    walls = [strip(line.run(0, line.along[-1]), 0, TOP) for line in lines().values()]
    return shapely.union_all([*walls, *(shapely.Polygon(tower.corners) for tower in towers())])


def middles(size, cell):
    """The (x, y) maps of the middles of `size` by `size` cells of `cell` units over the island."""
    return np.meshgrid(*[(np.arange(size) + .5) * cell + FIRST] * 2)


def near(shape, cell):
    """Which cells of a map with cells of `cell` units belong to the moat."""
    return shapely.contains_xy(channel().buffer(TOP), *middles(shape[0], cell))


def vertices(size):
    """The (x, y) maps of the island's land vertices."""
    return np.meshgrid(*[np.arange(size) * VERTEX + FIRST] * 2)


def paved(size):
    """Which of `size` by `size` land vertices lie under masonry."""
    return shapely.contains_xy(built(), *vertices(size))


# ----------------------------------------------------------------------------
# What is solid
# ----------------------------------------------------------------------------

def damp(rows, water):
    """The tint of corner rows: dark and green to a ragged line over the `water` at each, clean above it."""
    height = rows[:, 2] - water + 14 * np.sin(rows[:, 0] / 71) + 11 * np.sin(rows[:, 1] / 53)
    dry = step(0, DAMP, height)[:, None]
    broad = .06 * np.sin(rows[:, 0] / 410 + rows[:, 1] / 530 + rows[:, 2] / 290)
    return np.clip(np.array(WET) * (1 - dry) + (.94 + broad)[:, None] * dry, 0, 1)


def cell_of(place):
    """The cell a place lies in."""
    return tuple(np.floor(np.asarray(place)[:2] / CELL).astype(int).tolist())


class Mason:
    """Builds the solid bodies of the walls, one model a cell; `stonework` lays the stones on them."""

    def __init__(self, heights, make):
        """Build on the island's `heights`; `make` gives an empty model."""
        self.low, self.make, self.parts = bed(heights), make, {}

    def bed_at(self, points):
        """The height of the bed beside places on the water's edge."""
        return land_at(self.low, points)

    def lay(self, corners, look):
        """Add one quad of (2, 2, 3) corners that faces `look`."""
        normal = np.cross(corners[1, 0] - corners[0, 0] + corners[1, 1] - corners[0, 1], corners[0, 1] - corners[0, 0] + corners[1, 1] - corners[1, 0])
        self.parts.setdefault(cell_of(corners.mean((0, 1))), self.make()).add("solid", sheet(corners, np.zeros((2, 2, 2)), flip=normal @ look < 0))

    def sweep(self, run, outline, closed=(True, True)):
        """Extrude an `outline` of (depth, heights) along a run. `closed` ends get a face."""
        outline = [(depth, np.broadcast_to(np.asarray(height, float), len(run.points))) for depth, height in outline]
        rails = [np.column_stack([run.at(depth), height]) for depth, height in outline]
        for near_rail, far_rail in zip(rails[:-1], rails[1:]):
            for i in range(len(run.points) - 1):
                corners = np.array([[near_rail[i], far_rail[i]], [near_rail[i + 1], far_rail[i + 1]]])
                way = unit((run.points[i + 1] - run.points[i])[None])[0]
                back = np.array([-way[1], way[0], 0])
                across = corners[0, 1] - corners[0, 0]
                self.lay(corners, np.array([0, 0, across @ back]) - back * across[2])
        for end, shut in zip((0, -1), closed):
            if shut:
                self.close(run, [rail[end] for rail in rails], end)

    def close(self, run, ring, end):
        """The flat face that ends a sweep: level strips between its front and its back."""
        way = unit((run.points[1] - run.points[0])[None] if end == 0 else (run.points[-1] - run.points[-2])[None])[0]
        front, behind = np.array(ring[:-2]), ring[-2]
        for a, b in zip(front[:-1], front[1:]):
            if b[2] - a[2] > 1:
                self.lay(np.array([[a, b], [[*behind[:2], a[2]], [*behind[:2], b[2]]]]), np.array([*way, 0]) * (-1 if end == 0 else 1))

    def wall(self, run, back, foot, top, ends):
        """One wall from `foot` to `top`, `back` units deep; one that closes on itself has no `ends`."""
        if ((np.diff(run.at(back), axis=0) * np.diff(run.points, axis=0)).sum(1) < 0).any():
            raise ValueError(f"the wall from {run.points[0]} to {run.points[-1]} is too deep for one of its short sides")
        self.sweep(run, [(0, foot), (0, top), (back, top), (back, top - SKIRT)], (ends, ends))

    def tower(self, line, top):
        """A tower on the closed `line`."""
        run = line.run(0, line.along[-1])
        self.sweep(run, [(0, self.bed_at(line.corners).min() - FOOT), (0, top), (TOWER, top), (TOWER, top - 1)], (False, False))

    def buttress(self, run, foot, top):
        """One buttress against a wall, with a sloping head."""
        high, low = (top - under for under in reversed(ENDS))
        self.sweep(run.squared(), [(-OUT, foot), (-OUT, low), (4, high), (5, high), (5, high - 1)])

    def stairs(self, flight):
        """The ramp that a flight of steps is walked on as: it reaches the floor a tread beyond the lowest step."""
        run, foot, top = flight.run, flight.foot, flight.top
        front, back, up = run.at(-STAIR), run.at(6), np.array([0, 0, 1.0])
        aside, ahead = np.append(unit((front - back)[:1])[0], 0), np.append(flight.ahead, 0)

        def upright(a, b, low, high, look):
            """One face between the places `a` and `b`, from the heights `low` to `high` of each."""
            self.lay(np.array([[[*a, low[0]], [*b, low[1]]], [[*a, high[0]], [*b, high[1]]]]), look)

        slope = [(1, top), (-1, max(top - STEP[0] * (flight.count + 1), foot))]
        for ends in (slope, [(0, top), (1, top)]):
            self.lay(np.array([[[*side[i], level] for i, level in ends] for side in (front, back)]), up)
        upright(front[0], front[1], (foot, foot), (top, top), aside)
        upright(front[1], front[-1], (foot, foot - 1), (top, slope[1][1]), aside)
        upright(front[0], back[0], (foot, foot), (top, top), -ahead)


@dataclass
class Flight:
    """A flight of stairs before a wall: the marks between its steps, from the landing down, and its heights."""

    run: Run
    ahead: np.ndarray
    way: int
    count: int
    foot: float
    top: float
    taken: tuple


def flights(name, tier, mason):
    """The stairs before one wall: those of the walks (`tier` 0) or the ramparts (1), on the bed or the walk."""
    line, out, top = lines(WALK * tier)[name], [], TOPS[tier]
    for own, level, corner, off, way in LINES["stairs"]:
        if (own, level) != (name, tier):
            continue
        start = line.along[corner] + off
        foot = WALKS - 4 if tier else float(mason.bed_at(line.run(start, start + 2).points[:1])[0]) - FOOT
        count = int((top - foot - LOWER) // STEP[0])
        marks = start + way * np.concatenate([[0], LANDING + STEP[1] * np.arange(count + 2)])
        run = Run(*(np.array(part) for part in zip(*[(own.points[0], own.back[0], own.along[0])
                                                     for own in (line.run(mark, mark + 2) for mark in marks)]))).squared()
        ahead = unit((run.points[-1] - run.points[0])[None])[0]
        out.append(Flight(run, ahead, way, count, foot, top, tuple(sorted((start, marks[-1])))))
    return out


def buttressed(name, tier, mason):
    """[run] of the buttresses before one wall: evenly between its corners, clear of the stairs and of the drawbridge."""
    line, out = lines(WALK * tier)[name], []
    taken = [flight.taken for flight in flights(name, tier, mason)] + [tuple(sorted(line.beside(BRIDGE)))] * tier
    for a, b in zip(line.along[:-1], line.along[1:]):
        count = int((b - a - ENDING) // APART)
        middles = np.linspace(a, b, count + 2)[1:-1] if count > 0 else []
        out += [line.run(one - HALF, one + HALF) for one in middles if not any(low - HALF < one < high + HALF for low, high in taken)]
    return out


def masonry(heights, make):
    """{cell: model} of all that is solid, in the world's own places; `make` gives an empty model."""
    mason = Mason(heights, make)
    for tier, back in enumerate((WALK + 12, TOP - WALK)):
        for name, line in lines(WALK * tier).items():
            foot = (lambda run: WALKS - 4) if tier else (lambda run: mason.bed_at(run.points) - FOOT)
            run = line.run(0, line.along[-1])
            mason.wall(run, back, foot(run), TOPS[tier], name != "palace")
            for flight in flights(name, tier, mason):
                mason.stairs(flight)
            for own in buttressed(name, tier, mason):
                mason.buttress(own, foot(own), TOPS[tier])
    for tower in towers():
        mason.tower(tower, RAMPART + TALLER)
    return mason.parts
