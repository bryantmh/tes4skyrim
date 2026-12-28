"""Where people walk on the moat's masonry, as the points and edges of a pathgrid, which the navmesh is grown from.

Redguard's own walk maps have none there: the walls, the stairs and the way over the drawbridge are the overhaul's.
See: docs/commentary/assets_redguard_visual_overhaul.md#masonry-routes
"""
import numpy as np

from scenery.moat import LOWER, RAMPART, STAIR, TOWER, TOPS, WALK, WALKS, flights, lines

#: How far behind the edge of walk and rampart people go, clear of buttresses and stairs, and how far apart points lie.
BEHIND, SPACING = (90.0, 142.0), 384.0
#: The corners of the palace's line between which its buildings leave a ledge, and how far behind its edge people go.
NARROW, RIM = (11, 14), 46.0
#: The drawbridge's middle, and [(y, height)] of the way over it: the city's ramp, the deck, the palace's sill and ramp.
MIDDLE = 10896.0
BRIDGE = ((10040.0, 1320.0), (10117.0, 1325.0), (10309.0, 1405.0), (10581.0, 1449.0), (10700.0, 1478.0), (10950.0, 1484.0), (11250.0, 1484.0),
          (11519.0, 1481.0), (11644.0, 1448.0), (11692.0, 1416.0), (11820.0, 1324.0), (11900.0, 1320.0), (12120.0, 1320.0))
#: Its point on the palace's ground where the ways round the bridge's head meet, and how near the head nobody walks.
FOOT, CLEAR = 11, 300.0
#: How far a point keeps from a tower, a flight's last one from its foot, and one on a tread from the wall.
AWAY, AHEAD, TREAD = 70.0, 50.0, STAIR / 2


class Routes:
    """The points and edges gathered so far, and the points that are to be joined to the paths of the town."""

    def __init__(self):
        """Nothing yet."""
        self.points, self.edges, self.joins = [], [], []

    def way(self, points, start=None):
        """Add a way through (n, 3) `points`, on from the point `start` if there is one; the numbers of its points."""
        first = len(self.points)
        numbers = list(range(first, first + len(points)))
        self.points += [[round(float(value), 1) for value in point] for point in points]
        chain = numbers if start is None else [start, *numbers]
        self.edges += [list(pair) for pair in zip(chain[:-1], chain[1:])]
        return numbers

    def nearest(self, place, among):
        """The one of the points `among` nearest to `place`."""
        return min(among, key=lambda i: np.linalg.norm(np.array(self.points[i]) - place))


def spots(line, marks, depth, height):
    """The (n, 3) places `marks` units along a line and `depth` (one, or one each) behind it."""
    at = [np.column_stack([np.interp(marks, line.along, axis) for axis in part.T]) for part in (line.corners, line.miter)]
    return np.column_stack([at[0] + at[1] * np.reshape(depth, (-1, 1)), np.full(len(marks), height)])


def stations(line, start, end, more):
    """Marks from `start` to `end` along a line: its corners, `more`, and enough between them."""
    fixed = np.unique(np.concatenate([[start, end], [mark for mark in (*line.along, *more) if start < mark < end]]))
    return np.unique(np.concatenate([np.linspace(a, b, int(np.ceil((b - a) / SPACING)) + 1) for a, b in zip(fixed[:-1], fixed[1:])]))


def along_walls(routes, name, tier, mason):
    """Add the way along one wall's top, in a piece on either side of the bridge's head where that stands on it; the pieces' point numbers."""
    line, closed = lines(WALK * tier)[name], name == "palace"
    ends = (0, line.along[-1]) if closed else (TOWER + AWAY, line.along[-1] - TOWER - AWAY)
    marks = stations(line, *ends, [np.mean(flight.taken) for flight in flights(name, tier, mason)])
    first, last = line.along[list(NARROW)] if closed else (0, -9)
    ledge = (marks > first - 1) & (marks < last + 1)
    places = spots(line, marks, np.where(ledge, RIM, BEHIND[tier]), TOPS[tier])
    if not tier:
        return [routes.way(places)]
    beside = (np.abs(places[:, 0] - MIDDLE) < CLEAR) & (np.abs(places[:, 1] - BRIDGE[5][0]) < 1200)
    if closed:
        first = int(np.flatnonzero(beside)[-1]) + 1
        places, beside = (np.roll(own[:-1], -first, 0) for own in (places, beside))
    cuts = np.flatnonzero(np.diff(beside.astype(int))) + 1
    return [routes.way(part) for part, gone in zip(np.split(places, cuts), np.split(beside, cuts)) if not gone[0]]


def down(routes, flight, above, below):
    """Add the way down a flight of stairs, from the wall's top, whose points are `above`, to the floor, whose points are `below`."""
    marks = flight.run.at(-TREAD)
    landing, foot = marks[:2].mean(0), marks[-1] + flight.ahead * AHEAD
    treads = [np.append(marks[1 + (flight.count * part) // 3], flight.top - 16 * (flight.count * part) // 3 - LOWER) for part in (1, 2)]
    floor = WALKS if below else flight.foot + 40
    numbers = routes.way([np.append(landing, flight.top - LOWER), *treads, np.append(foot, floor)], routes.nearest(np.append(landing, flight.top), above))
    if below:
        routes.edges.append([numbers[-1], routes.nearest(np.array(routes.points[numbers[-1]]), below)])


def laid_out(mason):
    """The Routes on the city's walk and rampart, down its stairs, over the drawbridge and round the palace on its rampart."""
    routes = Routes()
    walk = along_walls(routes, "city", 0, mason)[0]
    city = along_walls(routes, "city", 1, mason)
    for tier, above, below in ((1, sum(city, []), walk), (0, walk, [])):
        for flight in flights("city", tier, mason):
            down(routes, flight, above, below)
    bridge = routes.way([(MIDDLE, y, height) for y, height in BRIDGE])
    for piece in along_walls(routes, "palace", 1, mason):
        for end in (piece[0], piece[-1]):
            x = routes.points[end][0]
            routes.way([(x, BRIDGE[FOOT][0], RAMPART - LOWER)], end)
            routes.edges.append([len(routes.points) - 1, bridge[FOOT]])
    routes.joins = [*sum(city, []), bridge[0]]
    return {"points": routes.points, "edges": routes.edges, "joins": routes.joins}
