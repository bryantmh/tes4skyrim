"""The stones of the moat's walls, towers, buttresses and stairs, and of the drawbridge's two heads, laid as a mason would.

All of it shares one set of courses, so rows run on from wall to tower and buttress.
See: docs/commentary/assets_redguard_visual_overhaul.md#ashlar
"""
import numpy as np
import shapely

from refine import unit
from scenery import moat
from scenery.ashlar import DEEP, LAP, WIDE, Cut, Frame, Layer, Path, band, coping, paving, plain

#: The rows of every wall, (foot, top, kind), up to the coping: below the walk, the walk's own edge, and over it.
UNDER = ((370, 433, "plain"), (433, 486, "plain"), (486, 539, "plain"), (539, 592, "plain"), (592, 618, "band"),
         (618, 668, "plain"), (668, 718, "plain"), (718, 768, "plain"))
EDGE = (768, 800, "band")
OVER = ((790, 853, "plinth"), (853, 906, "plain"), (906, 959, "plain"), (959, 1012, "plain"), (1012, 1065, "plain"), (1065, 1118, "plain"),
        (1118, 1144, "band"), (1144, 1195, "plain"), (1195, 1246, "plain"), (1246, 1296, "plain"))
#: How far bands, the plinth and copings stand out, how deep a coping lies on its wall, and the length of long stones.
PROUD, PLINTH, NOSE, BED, LONG = 10.0, 12.0, 14.0, 46.0, 148.0
#: The depth of a row of paving, and the usual length of its slabs.
ROW, SLAB = 58.0, 92.0
#: Half the width of a bridge head, how thick its rails are, and how thick a rail's coping is.
HALF, RAIL, LID = 224.0, 48.0, 14.0
#: How far a post stands out from its rail, and the height of its drums.
STOUT, DRUM = 6.0, 62.0
#: How deep the palace's sill lies in the paving.
BEDDED = 8.0
#: The rows of a head's corbel over the band of its wall.
CORBEL = (1144, 1195, 1246, 1296, 1337, 1378, 1419)


# ----------------------------------------------------------------------------
# Walls
# ----------------------------------------------------------------------------

def raised(layer, path, rows):
    """Lay the `rows` of a wall round a path."""
    last = None
    for number, (low, high, kind) in enumerate(rows):
        if kind == "band":
            layer.course(path, band(low, high, PROUD), length=LONG, turned=False)
        else:
            last = layer.course(path, plinth(low, high) if kind == "plinth" else plain(low, high), last, number)


def plinth(low, high):
    """The profile of the lowest course, which stands out and is weathered back to the wall's face."""
    sunk = DEEP - PLINTH
    return (((sunk, low), (sunk, low)), ((-PLINTH, low + WIDE), (sunk, low + WIDE)), ((-PLINTH, high - 12), (sunk, high - 12)),
            ((0, high - WIDE), (DEEP, high - WIDE)), ((DEEP, high + LAP), (DEEP, high + LAP)))


def paved(layer, path, near, far, top):
    """Pave between two depths behind a path in rows along it."""
    edges, last = np.linspace(near, far, round((far - near) / ROW) + 1), None
    for a, b in zip(edges[:-1], edges[1:]):
        last = layer.course(path.behind(a), paving(0, b - a, top), last, length=SLAB, turned=False)


def buttress(layer, run, rows, head):
    """A buttress up to `head`, of whole stones and pairs by turns; one sloping stone on it sheds the rain."""
    run = run.squared()
    ends, back = run.points[[0, -1]], run.back[0]
    path, last = Path([ends[0] + back * 8, ends[0] - back * moat.OUT, ends[1] - back * moat.OUT, ends[1] + back * 8]), None
    for number, (low, high, _) in enumerate(rows):
        last = layer.monolith(path, plain(low, high)) if number % 2 else layer.course(path, plain(low, high), last, number)
    _, frame, long, _ = list(path.stretches())[1]
    outline = (((moat.OUT + 8, head), (moat.OUT + 4, head)), ((-5, head), (4, head + 2)), ((-5, head + 14), (4, head + 12)), ((moat.OUT + 8, head + 47), (moat.OUT + 4, head + 30)))
    layer.block(frame, outline, Cut(-5, kind="face"), Cut(long + 5, kind="face"))


def tower(layer, line):
    """A tower: its courses go on from both walls beside it, and its top is paved within the coping."""
    path, top = Path(line.corners[:-1], True), moat.RAMPART + moat.TALLER
    raised(layer, path, (*UNDER, EDGE, *((low, high, "plain" if kind == "plinth" else kind) for low, high, kind in OVER), (1296, top - 32, "plain")))
    layer.course(path, coping(top - 32, top, NOSE, BED), length=LONG, turned=False)
    level(layer, shapely.Polygon(path.behind(BED).corners), top)


def level(layer, ground, top):
    """Pave level `ground` with slabs in rows from south to north."""
    low, high = ground.bounds[1], ground.bounds[3]
    edges = np.linspace(low, high, max(round((high - low) / ROW), 1) + 1)
    layer.panel(Frame(np.array([0, 0, top]), np.array([1.0, 0, 0]), np.array([0, 0, -1.0]), (0, 1.0, 0)), ground, edges, SLAB)


# ----------------------------------------------------------------------------
# Stairs
# ----------------------------------------------------------------------------

def stairs(layer, flight):
    """A flight: a whole stone a step, on a flank whose courses are three steps high and bonded into the pier of its landing."""
    ahead, out = np.append(flight.ahead, 0), np.append(unit((flight.run.at(-1) - flight.run.at(0))[:1])[0], 0)
    marks, wide, rise = np.linalg.norm(flight.run.points - flight.run.points[0], axis=1), moat.STAIR, moat.STEP[0]
    origin = np.append(flight.run.points[0], 0)
    under = [flight.top - rise * (i + 1) for i in range(flight.count + 1)]
    for i, low in enumerate(under):
        tread, high = marks[i + 1] - marks[i], flight.top - (rise * i or moat.LOWER)
        outline = (((tread + 2, low), (tread, low + 2)), ((0, low), (4, low + 2)), ((0, high - 1.5), (4, high - 4)), ((1.5, high), (5, high - 4)),
                   ((tread + 2, high), (tread, high - 4)), ((tread + 2, low), (tread, low + 2)))
        layer.block(Frame(origin + ahead * marks[i + 1], out, -ahead), outline, Cut(-4, kind="face"), Cut(wide, kind="face"))
    flank = shapely.union_all([shapely.box(marks[i], flight.foot, marks[i + 1], low) for i, low in enumerate(under)])
    floor = flight.top - rise - 3 * rise * np.ceil((flight.top - rise - flight.foot) / (3 * rise))
    edges, last = np.arange(floor, flight.top - rise + 1, 3 * rise), None
    for number, (low, high) in enumerate(zip(edges[:-1], edges[1:])):
        bonded = number % 2 and flank.covers(shapely.box(marks[1], max(low, flight.foot), marks[1] + 44, high))
        reach = marks[1] + 44 * bonded
        spots = [origin, origin + out * wide, origin + out * wide + ahead * reach]
        last = layer.course(Path([spot[:2] for spot in spots[::flight.way]]), plain(low, high), last, number)
        layer.panel(Frame(origin + out * wide, ahead, -out), shapely.intersection(flank, shapely.box(reach, low, 1e5, high)), (low, high))


# ----------------------------------------------------------------------------
# The drawbridge's heads
# ----------------------------------------------------------------------------

class Head:
    """A bridge head by its own measures: how far to the side, how far out from its wall, and up."""

    def __init__(self, layer, origin, half):
        """Stand it before the wall at (2,) `origin`, turned by `half` half circles."""
        self.layer, self.origin, self.sign = layer, np.array([*origin, 0.0]), 1 - 2 * half

    def at(self, side, out, up=0.0):
        """The place in the world."""
        return self.origin + self.way(side, out, up)

    def way(self, side=0.0, out=0.0, up=0.0):
        """A direction in the world."""
        return np.array([self.sign * side, self.sign * out, up])

    def plan(self, spots, closed=False):
        """The path through (side, out) places."""
        return Path([self.at(*spot)[:2] for spot in spots], closed)

    def corbel(self, outs, floor, back):
        """The courses that carry the head, each further out than the one under it, and the coping of its platform."""
        last, before = None, 0.0
        for number, (low, high, out) in enumerate(zip(CORBEL[:-1], CORBEL[1:], outs)):
            ledge = out - before + DEEP + LAP
            outline = (((ledge, low), (ledge, low)), ((0, low), (DEEP, low + DEEP)), *plain(low, high)[2:])
            last = self.layer.course(self.plan(((HALF, back), (HALF, out), (-HALF, out), (-HALF, back))), outline, last, number)
            before = out
        edge = self.plan(((HALF, back), (HALF, before), (-HALF, before), (-HALF, back)))
        self.layer.course(edge, coping(CORBEL[-1], floor, 10.0, BED), length=LONG, turned=False)
        inside = HALF - BED
        level(self.layer, shapely.Polygon([self.at(side, out)[:2] for side, out in ((-inside, back), (-inside, before - BED), (inside, before - BED), (inside, back))]), floor)

    def post(self, side, out, low, high):
        """A square post of whole stones under a pointed cap."""
        half = RAIL / 2 + STOUT
        path = self.plan([(side + a * half, out + b * half) for a, b in ((1, -1), (1, 1), (-1, 1), (-1, -1))], True)
        edges = np.linspace(low, high - 22, round((high - 22 - low) / DRUM) + 1)
        for a, b in zip(edges[:-1], edges[1:]):
            self.layer.monolith(path, plain(a, b))
        self.layer.monolith(path, (((DEEP, high - 22), (DEEP, high - 22)), ((-6, high - 22), (0, high - 18)), ((-6, high - 12), (0, high - 14)), ((half, high), (half, high - 8))))

    def ramp(self, line, sill=False):
        """The sloping floor along `line`, [(out, height)], paved in rows from rail to rail; one stone, the `sill`, may stand free where it starts."""
        reach = HALF - RAIL
        for number, ((a, low), (b, high)) in enumerate(zip(line[:-1], line[1:])):
            long = float(np.hypot(b - a, high - low))
            across, up = self.way(side=1.0), self.way(out=(b - a) / long, up=(high - low) / long)
            down = np.cross(across, up)
            frame = Frame(self.at(0, a, low), across, down * -np.sign(down[2]), tuple(up))
            edges, first = np.linspace(0, long, max(round(long / ROW), 1) + 1), sill and not number
            free = shapely.LineString([(-reach, long), (-reach, 0), (reach, 0), (reach, long)]) if first else None
            floor = shapely.box(-reach, 0, reach, long)
            if first:
                self.layer.panel(frame, floor, edges[:2], 2 * reach, free)
            self.layer.panel(frame, floor, edges[int(first):], SLAB, free)

    def rail(self, side, line, foot):
        """A rail with its top along `line`, [(out, height)]: upright stones in level courses, and a coping that follows the slope."""
        shape = shapely.Polygon([(line[0][0], foot), *((out, high - LID) for out, high in line), (line[-1][0], foot)])
        for face in (1, -1):
            frame = Frame(self.at(side + face * RAIL / 2, 0), self.way(out=1.0), self.way(side=-face))
            self.layer.panel(frame, shape, np.arange(foot, max(high for _, high in line) + 48, 48), arris=shape.exterior)
        lid = ((3, -LID), (-4, -LID), (-4, -4), (0, 0), (RAIL, 0), (RAIL + 4, -4), (RAIL + 4, -LID), (RAIL - 3, -LID))
        core = ((3, 2 - LID), (0, 3 - LID), (0, -6), (2, -5), (RAIL - 2, -5), (RAIL, -6), (RAIL, 3 - LID), (RAIL - 3, 2 - LID))
        for (a, low), (b, high) in zip(line[:-1], line[1:]):
            long = float(np.hypot(b - a, high - low))
            frame = Frame(self.at(side + RAIL / 2, a, low), self.way(out=(b - a) / long, up=(high - low) / long), self.way(side=-1.0))
            cuts = np.linspace(0, long, max(round(long / SLAB), 1) + 1).tolist()
            for start, end in zip(cuts[:-1], cuts[1:]):
                self.layer.block(frame, tuple(zip(lid, core)), Cut(start), Cut(end))


def city_head(layer):
    """The head on the city's side: the deck comes down on its platform, and a ramp goes on to the ground."""
    head, floor = Head(layer, (10896.0, 10664.0), 0), 1449.0
    head.corbel((32, 64, 96, 128, 157, 157), floor, -60)
    head.ramp(((-60, floor), (-83, floor), (-355, 1405), (-547, 1325)))
    for side in (-HALF + RAIL / 2, HALF - RAIL / 2):
        head.rail(side, ((-83, 1545), (-355, 1501), (-530, 1428)), 1290)
        head.post(side, -59, 1296, 1665)
        head.post(side, -535, 1290, 1465)


def palace_head(layer):
    """The head on the palace's side: a sill the deck lies against, a ramp down, and the tall posts of the gate."""
    head, floor = Head(layer, (10896.0, 11608.0), 1), 1448.0
    head.corbel((38, 76, 114, 152, 188, 188), floor, -36)
    head.ramp(((89, 1481), (-36, floor), (-84, 1416), (-212, 1324)), sill=True)
    reach = HALF - RAIL
    low = floor - BEDDED
    front, flank = shapely.box(-reach, low, reach, 1481), shapely.Polygon([(89, low), (89, 1481), (-36, floor), (-36, low)])
    layer.panel(Frame(head.at(0, 89), head.way(side=1.0), head.way(out=-1.0)), front, (low, 1481), 2 * reach, front.exterior)
    for face in (1, -1):
        layer.panel(Frame(head.at(face * reach, 0), head.way(out=1.0), head.way(side=-face)), flank, (low, 1481), arris=flank.exterior)
    for side in (-HALF + RAIL / 2, HALF - RAIL / 2):
        head.rail(side, ((-84, 1544), (-196, 1436)), 1290)
        head.post(side, -60, 1296, 2100)
        head.post(side, -200, 1290, 1462)


HEADS = {"pebkbrbs": palace_head, "peftbrbs": city_head}


# ----------------------------------------------------------------------------
# All of it
# ----------------------------------------------------------------------------

def walls(layer, mason):
    """Lay the walks' walls and the ramparts, with their buttresses and stairs."""
    for tier, (rows, far) in enumerate(((UNDER, moat.WALK + 2 * DEEP), (OVER, moat.TOP - moat.WALK))):
        for name, line in moat.lines(moat.WALK * tier).items():
            top, closed = moat.TOPS[tier], name == "palace"
            path = Path(line.corners[:-1] if closed else line.corners, closed)
            raised(layer, path, rows)
            layer.course(path, coping(top - 32, top, NOSE, BED), length=LONG, turned=False)
            paved(layer, path, BED, far, top)
            for run in moat.buttressed(name, tier, mason):
                buttress(layer, run, rows[:-1], rows[-1][0])
            for flight in moat.flights(name, tier, mason):
                stairs(layer, flight)
            if tier:
                corners = path.behind(far).corners[::-1]
                raised(layer, Path(corners[:-1] if closed else corners, closed), [(top - 158 + 52 * i, top - 106 + 52 * i, "plain") for i in range(3)])


def laid(heights, make):
    """({cell: model} of the walls, {name: model} of the bridge's heads) as they are drawn, in the world's own places."""
    mason, cells, heads = moat.Mason(heights, make), {}, {name: make() for name in HEADS}

    def tint(rows):
        """The light and damp at corner rows."""
        return moat.damp(rows, mason.bed_at(rows[:, :2]) + moat.WATER)

    layer = Layer(lambda place: cells.setdefault(moat.cell_of(place), make()), tint)
    walls(layer, mason)
    for one in moat.towers():
        tower(layer, one)
    for seed, (name, build) in enumerate(HEADS.items(), 1):
        build(Layer(lambda _, model=heads[name]: model, tint, seed))
    return cells, heads
