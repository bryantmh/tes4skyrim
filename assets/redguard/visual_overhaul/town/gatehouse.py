"""The bridge gatehouse in real blocks: its walls' stones where the source's pages 90_0 to 90_2 draw them, under a frieze and coping.

See: docs/commentary/assets_redguard_visual_overhaul.md#gatehouse
"""
from dataclasses import dataclass

import numpy as np
import shapely

from laid import CORNERS, STONES
from pages import RED_LEFT, ROCK
from quarry import UP, Quarry, between
from remodel import Model
from scans import aged, cut
from scenery.ashlar import ARMS, LAP, Cut, Frame, Layer, Path, coping, plain
from skins import Skin

#: The tower's and the bridge's sides.
WEST, EAST, END, SOUTH, INNER, NORTH = -490.0, -298.0, 742.0, -180.0, 84.0, 204.0
#: The tower's plain course and its frieze, over the bridge, and its top.
BELT, FRIEZE, TOP = (98, 144), (144, 194), 204.0
#: The door's opening, (west, east), and its frame's place north; the stone over it, (west, east, foot, top); its bearing.
DOOR, FRAME, LINTEL, BEARING = (-432.0, -340.0), 180.0, (-473.5, -316.0, 0.0, 36.0), 18.0
#: The bridge's deck, (along, up), and how deep and thick its coping is.
DECK, BED, THICK = ((EAST, 108), (-26, 108), (198, 116), (262, 116), (486, 108), (END, 108)), 46.0, 10.0
#: The height at which the source draws each bed, by its texel down the page.
BEDS = {13: 98.0, 68: 36.0, 97: 0.0, 138: -43.0, 167: -76.0, 187: -99.0, 239: -157.0, 256: None}
#: The stone that is two where the paint ends in the middle of it.
HALVED = {(28, 61, 97, 187): ((28, 61, 97, 138), (28, 61, 138, 187))}
#: How far back the frieze's ground lies, the width of its posts, and the gap round each framed stone.
SUNK, POST, GAP = 4.0, 11.0, 7.0
SLAB, SQUARE, LONG = 92.0, 70.0, 148.0
#: {skin: color} of the stone, as bright as the pages these walls were drawn with.
COLORS = {"laid_red": (99, 49, 30), "laid_stone": (91, 67, 42), "laid_tan": (123, 94, 60), "laid_panel": (121, 83, 52)}


# ----------------------------------------------------------------------------
# Kinds of stone
# ----------------------------------------------------------------------------

def dressed(color):
    """The picture of one kind of stone, without a joint in it."""
    tone, relief = cut(ROCK, (1024, 1024), 0, tiling=True)
    whole = aged(tone * np.array(color) / 255, relief, 0)
    return Skin(np.clip(whole * np.array(color) / 255 / whole.mean((0, 1)), 0, 1), relief, np.full(relief.shape, ROCK.gloss, np.float32))


def skin_of(page, uv):
    """The kind of stone a source page shows at a place: red where 90_2 has its paint left."""
    if page == "90_2":
        x, y = np.mod(uv, 1) * (256, 128)
        return "laid_red" if any(one.left <= x <= one.right and one.top <= y <= one.bottom for one in RED_LEFT) else "laid_stone"
    return {"90_1": "laid_red", "90_5": "laid_tan"}.get(page, "laid_stone")


# ----------------------------------------------------------------------------
# Walls
# ----------------------------------------------------------------------------

@dataclass(frozen=True)
class Wall:
    """A wall's face: the corner its page starts from, the way it runs, the way into the wall, a repeat's length, and how many."""

    start: tuple
    way: tuple
    into: tuple
    size: float
    count: int
    halved: bool = False

    def at(self, texel):
        """How far along `way` in the world a place of the first repeat is."""
        return float(np.dot(self.start, self.way)) + texel * self.size / 128

    def limit(self, near, far):
        """The limit of a block between two places along the wall; None for no end."""
        return (*self.way, 0), None if near is None else self.at(near), None if far is None else self.at(far)

    def within(self, depth):
        """The limit of a block that lies up to `depth` behind the face."""
        face = float(np.dot(self.start, self.into))
        return (*self.into, 0), face - 3, face + depth


#: The tower's west and south sides, the bridge's south, end and north sides, the tower's east and north sides.
WALLS = (Wall((WEST, NORTH), (0, -1), (1, 0), 128, 3), Wall((WEST, SOUTH), (1, 0), (0, 1), 192, 1, True), Wall((EAST, SOUTH), (1, 0), (0, 1), 104, 10),
         Wall((END, SOUTH), (0, 1), (-1, 0), 132, 2), Wall((END, INNER), (-1, 0), (0, -1), 104, 10),
         Wall((EAST, NORTH), (0, -1), (-1, 0), 120, 1, True), Wall((EAST, NORTH), (-1, 0), (0, -1), 192, 1))


def level(top, bottom, near=None, far=None):
    """The limits of a stone between two beds; between `near` and `far` on the bridge, an upper one follows the deck's slope."""
    if BEDS[top] < 98 or near is None:
        return [(UP, BEDS[bottom], BEDS[top])]
    low, high = np.interp((near, far), *np.array(DECK, float).T) - THICK
    square = np.array([low - high, 0, far - near]) / np.hypot(far - near, high - low)
    return [(UP, BEDS[bottom], None), (square, None, float(square @ (near, 0, low)))]


def on_wall(wall, number):
    """The stones that lie wholly in one wall's face, of uneven depth."""
    out = []
    for i in range(wall.count):
        stones = [half for one in STONES for half in (HALVED.get(one, (one,)) if wall.halved else (one,))]
        stones += CORNERS if i < wall.count - 1 else ()
        for k, (left, right, top, bottom) in enumerate(stones):
            near, far = left + 128 * i, right + 128 * i
            ends = sorted((wall.at(near) * wall.way[0], wall.at(far) * wall.way[0])) if wall.count == 10 else ()
            out.append(between(wall.limit(near, far), wall.within(58 + (37 * (k + 3 * i + number)) % 48), *level(top, bottom, *ends)))
    return out


def on_corners():
    """The stones that turn the outer corners, and those that go on from the tower's south side into the bridge's."""
    west, south, bridge, end, back, east, north = WALLS
    out = []
    for first, second in ((north, west), (west, south), (bridge, end), (end, back)):
        last = 128 * first.count
        out += [between(first.limit(left - 128 + last, None), second.limit(None, right - 128), *level(top, bottom)) for left, right, top, bottom in CORNERS]
    for left, right, top, bottom in CORNERS:
        over = [(UP, LINTEL[3], 98.0)] if bottom == 97 else level(top, bottom)
        out.append(between(east.limit(None, right - 128), north.limit(None, right - (128 if bottom == 97 else 124)), *over))
        out.append(between(((1, 0, 0), south.at(left), bridge.at(right - 128)), south.within(70), *level(top, bottom)))
        out.append(between(east.limit(left, 134), east.within(60), *level(top, bottom)))
        out.append(between(back.limit(left + 128 * 9, 1286), back.within(60), *level(top, bottom)))
    out.append(between(east.limit(None, 61), ((-1, 0, 0), None, -EAST + BEARING), (UP, *LINTEL[2:])))
    return out


def stones():
    """Every block of the walls, first those that go before others: the door's lintel, then the corners."""
    left, right, foot, top = LINTEL
    inside = ((0, 1, 0), FRAME - 5, None)
    out = [between(((1, 0, 0), *DOOR), inside, (UP, foot - 12, foot)), between(((1, 0, 0), left, right), inside, (UP, foot, top)), *on_corners()]
    for number, wall in enumerate(WALLS):
        out += on_wall(wall, number)
    for i, x in enumerate(np.arange(0, 460, 56.0)):
        out += [between(((1, 0, 0), x, x + 56), (UP, z, z + 56)) for z in np.arange(-216 + 28 * (i % 2), 120, 56.0)]
    return out


# ----------------------------------------------------------------------------
# What lies on the walls
# ----------------------------------------------------------------------------

class Roofs:
    """The bridge's deck and the tower's frieze and roof, laid by the moat's mason."""

    def __init__(self, model):
        """Draw into `model`."""
        self.model, self.skin = model, "laid_tan"
        self.layer = Layer(lambda _: self, lambda rows: np.ones((len(rows), 1)), 1)

    def add(self, _, rows, tint):
        """Take a stone's rows from the layer into the model, with the skin at hand."""
        self.model.add(self.skin, rows, tint)

    def deck(self):
        """The bridge's coping, which follows its rise and turns its far corners in whole stones, and the paving between."""
        for (x, z), (far, top) in zip(DECK[:-1], DECK[1:]):
            long, last = float(np.hypot(far - x, top - z)), far == END
            along = np.array([far - x, 0, top - z]) / long
            up, stop = np.array([-along[2], 0, along[0]]), long - ARMS[0] * last
            cuts = np.linspace(0, stop, max(round(stop / LONG), 1) + 1)
            for way in (1, -1):
                frame = Frame(np.array([x, SOUTH if way > 0 else INNER, z]), along, np.array([0, float(way), 0]), tuple(up))
                for start, end in zip(cuts[:-1], cuts[1:]):
                    self.layer.block(frame, coping(-THICK, 0, 0.0, BED, 2.0), Cut(start), Cut(end))
            floor = shapely.box(0, SOUTH + BED, long - BED * last, INNER - BED)
            self.layer.panel(Frame(np.array([x, 0, z]), along, -up, (0, 1.0, 0)), floor, np.linspace(SOUTH + BED, INNER - BED, 4), SLAB)
        corners = [(END - ARMS[0], SOUTH), (END, SOUTH), (END, INNER), (END - ARMS[0], INNER)]
        self.layer.course(Path(corners), coping(DECK[-1][1] - THICK, DECK[-1][1], 0.0, BED, 2.0), length=LONG)

    def tower(self):
        """The tower over the bridge: a plain course, the frieze, the coping and the paved roof."""
        path = Path([(EAST, SOUTH), (EAST, NORTH), (WEST, NORTH), (WEST, SOUTH)], True)
        self.layer.course(path, plain(*BELT), length=SQUARE)
        self.layer.course(path, coping(FRIEZE[1], TOP, 0.0, BED, 2.0), length=LONG, number=1)
        inside = shapely.Polygon(path.behind(BED).corners)
        roof = Frame(np.array([0, 0, TOP]), np.array([1.0, 0, 0]), np.array([0, 0, -1.0]), (0, 1.0, 0))
        self.layer.panel(roof, inside, np.linspace(inside.bounds[1], inside.bounds[3], 6), SLAB)
        self.skin = "laid_panel"
        self.frieze(path)

    def frieze(self, path):
        """Framed stones on a dark ground, a post between two of them and one whole post round every corner."""
        low, high = FRIEZE
        for _, frame, long, _ in path.behind(SUNK).stretches():
            spots = np.array([frame.points(np.array([(0.0, up)]), Cut(at))[0]
                              for at, up in ((0, low - LAP), (long, low - LAP), (long, high + LAP), (0, high + LAP))])[[0, 1, 2, 0, 2, 3]]
            self.model.add("080808", np.column_stack([spots, np.tile(-frame.into, (6, 1)), spots[:, :2] / 176]))
        looks = [self.layer.look() for _ in path.corners]
        post, stone = plain(low, high - GAP), plain(low + GAP, high - GAP)
        for i, frame, long, slopes in path.stretches():
            middles = np.linspace(0, long, round(long / 70) + 1)
            for at in middles[1:-1]:
                self.layer.block(frame, post, Cut(at - POST / 2), Cut(at + POST / 2))
            for a, b in zip(middles[:-1], middles[1:]):
                self.layer.block(frame, stone, Cut(a + POST / 2 + GAP), Cut(b - POST / 2 - GAP))
            self.layer.block(frame, post, Cut(0.0, slopes[0], "seam"), Cut(POST), looks[path.corner(i)])
            self.layer.block(frame, post, Cut(long - POST), Cut(long, slopes[1], "seam"), looks[path.corner(i + 1)])


def masonry(shell):
    """All the stone of the gatehouse, its walls cut from the source's own faces in `shell`."""
    model, low = Model(), shell.points[shell.faces][..., 2].max(1) < 1
    walls = shell.pick(np.isin(shell.page, ("90_0", "90_1", "90_2")) | ((shell.page == "90_5") & low))
    Quarry(model, skin_of).cut(walls.rounded(36, .8, 45.0, .13, hold=("90_1", "90_2", "90_5")), stones())
    roofs = Roofs(model)
    roofs.deck()
    roofs.tower()
    return model
