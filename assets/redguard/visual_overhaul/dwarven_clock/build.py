"""Build the dwarven clock: its arm on a post, its weighted cases, the glyph disc and the hands, and the two great eyes."""
from functools import partial
from pathlib import Path
import sys

import numpy as np
from shapely.geometry import LineString

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from dwarven_plates import BRONZE, around, framed, outward, plate, red_glass, shrunk, slotted, wall
from joinery import Joiner, loft, material, rivet
from parts import sheet, sweep
from refine import unit
from relief import evened
from remodel import Family, Look, run
from skins import Skin, blend, noise, step

#: The disc's nine glyphs, their strokes in texels of the source's page.
GLYPHS = (((27, 31), (28, 17), (37, 16.4), (34.4, 31)), ((45, 31), (45, 16.4), (55, 17), (54.4, 25), (49, 31.6)), ((66, 15.6), (76, 23.4), (67, 30.6), (75, 30)),
          ((24.4, 37), (24.4, 53)), ((24.4, 38), (36, 48), (27, 53)), ((45, 53), (46, 47), (59, 38), (52.4, 52.4)), ((78.6, 37), (78.6, 44.4), (66, 45), (67, 53.4), (77.6, 53.4)),
          ((37, 62.4), (26, 62.4), (36, 69.6), (27, 77), (38, 76)), ((47, 76), (47, 61.6), (57, 62.4), (56, 76)), ((66, 62.4), (77, 63.4), (66, 70.6), (77, 77), (65, 76)))
GRID = (((41.6, 15), (41.6, 78)), ((62.4, 15), (62.4, 78)), ((21.6, 34.4), (81.4, 34.4)), ((21.6, 57.8), (81.4, 57.8)))


# ---------------------------------------------------------------------------
# Plates
# ---------------------------------------------------------------------------

def case(model, low, high, panel, wide):
    """The box of a weighted case: a panel built by `panel` on each of its four sides, a plinth and a cap course."""
    (x0, y0, z0), (x1, y1, z1) = low, high
    center = (np.array(low) + high) / 2
    model.box("dark", np.array(low) + (1, 1, 0), np.array(high) - (1, 1, 0), 0, bevel=.4)
    ring = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    for a, b in zip(ring, ring[1:] + ring[:1]):
        side = [(*a, z0 + 4), (*b, z0 + 4), (*b, z1 - 3), (*a, z1 - 3)]
        way = outward(side, center)
        panel(model, np.array(side) - way * 1.2, way, wide, 2.6)
    for start, end, out in ((z0, z0 + 4, 2.0), (z1 - 3, z1, 1.6)):
        model.box("bronze", (x0 - out, y0 - out, start), (x1 + out, y1 + out, end), 0, bevel=1.0)


def hood(model, low, high, bottom, top):
    """Four sloping plates from the case up to the post, a rib down each corner."""
    def ring(rectangle, z):
        (x0, y0), (x1, y1) = rectangle
        return np.array([(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)], float)

    foot, neck = ring(low, bottom), ring(high, top)
    center = (foot.mean(0) + neck.mean(0)) / 2
    model.lay("dark", loft, [foot, neck], crease=20.0)
    for i in range(4):
        j = (i + 1) % 4
        side = shrunk([foot[i], foot[j], neck[j], neck[i]], 1.6)
        plate(model, "bronze", side, outward(side, center), 1.2, .5)
        model.add("bronze", sweep(np.linspace(foot[i], neck[i], 4), 1.5, 6, (.2, 40.0)))


def post(model, low, high, along=2):
    """A square bronze tube, a dark strip let in down each of its corners and a sleeve at each end."""
    low, high = np.array(low, float), np.array(high, float)
    model.box("bronze", low + .1, high - .1, along, bevel=.5, tile=60.0)
    others = [i for i in range(3) if i != along]
    size = (high - low)[others].min()
    for sides in ((0, 0), (0, 1), (1, 0), (1, 1)):
        start, end = low.copy(), high.copy()
        for axis, side in zip(others, sides):
            start[axis], end[axis] = (low[axis] - .5, low[axis] + .13 * size) if not side else (high[axis] - .13 * size, high[axis] + .5)
        model.box("dark", start, end, along, bevel=.5, tile=60.0)
    for at in (0, 1):
        start, end = low - .8, high + .8
        start[along], end[along] = (low[along], low[along] + .35 * size) if not at else (high[along] - .35 * size, high[along])
        model.box("bronze", start, end, others[0], bevel=.7)


# ---------------------------------------------------------------------------
# The clock
# ---------------------------------------------------------------------------

def swinging_arm(shell):
    """The post and its long banded arm, turning on a capped hub; a short pipe stands out below."""
    model, six, twelve = Joiner(seed=1, vary=.06), np.radians(np.arange(6) * 60), np.radians(np.arange(12) * 30 + 15)
    middle = (0.0, 9.5)
    model.lay("bronze", loft, around(((30, -108), (30.6, -106), (30.6, -95), (28, -92), (19, -92), (17.4, -88)), 2, middle, six), crease=20.0)
    model.lay("bronze", loft, around(((14.4, -92), (14.4, 104)), 2, middle, six), crease=20.0)
    for turn in six:
        spot = np.array((middle[0] + 13.6 * np.cos(turn), middle[1] + 13.6 * np.sin(turn)))
        model.add("dark", sweep(np.array([(*spot, z) for z in (-90, -30, 40, 106)]), 1.8, 6, (.3, 60.0)))
    for low, high in ((-34, -28), (40, 46), (66, 72), (92, 97)):
        model.lay("bronze", loft, around(((15, low), (16.6, low + 1), (16.6, high - 1), (15, high)), 2, middle, six), crease=20.0)
    model.lay("bronze", loft, around(((17, 101), (24, 107), (25, 109), (25, 128), (23.4, 130), (17, 131), (14.6, 139), (11, 142.4), (4, 143.4)), 2, middle, twelve), crease=25.0)
    for turn in np.radians(np.arange(12) * 30):
        way = np.array((np.cos(turn), np.sin(turn), 0))
        model.add("bronze", rivet(np.array((*middle, 118.5)) + way * 24.4, way, 2.0, 8), 1.2)
    model.box("bronze", (-8, -36, 48), (8, -2, 64), 1, bevel=1.0)
    plate(model, "black", [(-6, -36, 50), (6, -36, 50), (6, -36, 62), (-6, -36, 62)], np.array((0, -1, 0)), .3, .1)
    start, end = np.array((10.0, 15.0, 118.5)), np.array((364.0, 201.0, 118.5))
    way = unit(end - start)
    side, long = np.array((-way[1], way[0], 0)), np.linalg.norm(end - start)
    shape = np.array(((-6, -10), (6, -10), (12, 0), (6, 10), (-6, 10), (-12, 0)), float)

    def arm(places, size):
        """Loops of the arm's six-sided section."""
        return [start + way * at + (shape[:, :1] * side + shape[:, 1:] * (0, 0, 1)) * grown for at, grown in zip(places, size)]

    model.lay("dark", loft, arm((0, long - 3, long), (.92, .92, .8)), crease=25.0)
    for number in range(11):
        at = 20 + number * (long - 24) / 10.4
        model.lay("bronze", loft, arm((at, at + 1, at + 28.5, at + 29.5), (.94, 1.0, 1.0, .94)), crease=25.0)
    return model


def vented_case(shell):
    """The clock's case with its vents, a bent pipe rising from it and a shorter one below."""
    model = Joiner(seed=2, vary=.06)
    case(model, (-32, -58, -153), (32, -10, -105), slotted, 5.0)
    hood(model, ((-32, -58), (32, -10)), ((-8, -42), (7, -26)), -105, -41)
    post(model, (-8, -42, -43), (7, -26, 152))
    for low, high, end in ((136, 152, 58), (-8, 8, 6)):
        post(model, (-8, -26, low), (7, end, high), 1)
        slotted(model, [(7, end, low), (-8, end, low), (-8, end, high), (7, end, high)], np.array((0, 1, 0)), 2.0, 1.0)
    return model


def disc_case(shell):
    """The clock's weight under its great disc of glyphs, both faces alike, panels round the rim."""
    model = Joiner(seed=3, vary=.06)
    case(model, (-40, -29, -248), (40, 23, -184), framed, 6.0)
    hood(model, ((-40, -29), (40, 23)), ((-8, -9), (8, 7)), -184, -120)
    post(model, (-8, -9, -122), (8, 7, 128))
    post(model, (-8, -93, -8), (8, -9, 8), 1)
    plate(model, "black", [(-6, -93, -6), (6, -93, -6), (6, -93, 6), (-6, -93, 6)], np.array((0, -1, 0)), .3, .1)
    ten, center = np.radians(np.arange(10) * 36), np.array((0.4, -1.0, 200.0))
    corners = center + np.column_stack([72 * np.cos(ten), 0 * ten, 70 * np.sin(ten)])
    model.lay("dark", loft, [corners * (1, 0, 1) + (0, y, 0) for y in (-15.4, 13.4)], crease=20.0)
    for a, b in zip(corners, np.roll(corners, -1, 0)):
        side = np.array([a * (1, 0, 1) + (0, -17, 0), b * (1, 0, 1) + (0, -17, 0), b * (1, 0, 1) + (0, 15, 0), a * (1, 0, 1) + (0, 15, 0)])
        framed(model, side - outward(side, center) * 1.4, outward(side, center), 4.4, 2.2)
    for look, y in ((-1, -15.4), (1, 13.4)):
        face(model, center, corners, look, y)
    return model


def face(model, center, corners, look, y):
    """One face of the disc: two rims, a gilded field, its grid and glyphs raised on it."""
    way, flat = np.array((0, look, 0)), corners * (1, 0, 1) + (0, y, 0)
    inner = shrunk(flat, 7.0)
    plate(model, "gold", shrunk(flat, 5.0), way, .8, .3)
    for i in range(10):
        j = (i + 1) % 10
        plate(model, "bronze", [flat[i], flat[j], inner[j], inner[i]], way, 3.0, .9)
    ring = shrunk(flat, 10.0)
    model.add("bronze", sweep(np.concatenate([ring, ring[:1]]) + way * .8, .9, 6, (.2, 40.0)))
    for lines, wide, high, skin in ((GRID, 1.0, 1.5, "bronze"), (GLYPHS, 1.7, 2.2, "dark")):
        for line in lines:
            outline = np.array(LineString(line).buffer(wide / 2, cap_style=2, join_style=2).exterior.coords)[:-1]
            spots = (outline - (51.5, 46.4)) * 1.42
            solid = center * (1, 0, 1) + (0, y, 0) + np.column_stack([-look * spots[:, 0], 0 * spots[:, 0], -spots[:, 1]])
            model.lay(skin, loft, [solid + way * .4, solid + way * high], crease=25.0)


def bar(shell):
    """The clock's plain rod with a dark socket at each end."""
    model = Joiner(seed=4, vary=.04)
    model.box("bronze", (-1.8, .2, -24.4), (1.8, 3.8, 26.4), 2, bevel=.45, tile=30.0)
    for low, high in ((-27, -24), (26, 29)):
        model.box("dark", (-2.1, -.1, low), (2.1, 4.1, high), 2, bevel=.3)
    return model


def hand(shell, tip, shoulder, foot):
    """A clock hand: a bar with a raised rib down each side, drawn to an edge at `tip`."""
    model, inside = Joiner(seed=5, vary=.04), np.sign(foot - tip)
    square = np.array(((-1, -1), (1, -1), (1, 1), (-1, 1)), float)
    chamfered = np.concatenate([[a + (b - a) * .14, a + (b - a) * .86] for a, b in zip(square, np.roll(square, -1, 0))])
    loops = []
    for z, wide, deep in ((foot, 1.7, 1.7), (foot - .4 * inside, 2.0, 2.0), (shoulder, 2.0, 2.0), (tip + .5 * inside, .28, 1.95), (tip, .05, 1.75)):
        loops.append(np.column_stack([chamfered * (wide, deep), np.full(8, z)]))
    model.lay("bronze", loft, loops, crease=25.0, tile=30.0)
    for side in (-1, 1):
        model.lay("gold", loft, [np.array([(-.7, side * 1.9, z), (.7, side * 1.9, z), (.4, side * 2.35, z), (-.4, side * 2.35, z)]) * (size, 1, 1) for z, size in ((foot - 1.2 * inside, 1), (shoulder, 1), (tip + 1.6 * inside, .3))], crease=25.0, tile=30.0)
    model.box("dark", (-2.25, -2.25, min(foot, foot - 1.6 * inside)), (2.25, 2.25, max(foot, foot - 1.6 * inside)), 0, bevel=.3)
    return model


# ---------------------------------------------------------------------------
# The eyes
# ---------------------------------------------------------------------------

def whole_eye(shell):
    """The eye that still looks up: a wet ball bulging out of its bronze socket."""
    model = Joiner(seed=6, vary=.05)
    turns = np.radians(np.arange(6) * 60)
    foot, top = (np.column_stack([r * np.cos(turns), 1.0 * r * np.sin(turns), np.full(6, z)]) for r, z in ((118, -62), (96, 0)))
    for i in range(6):
        j = (i + 1) % 6
        wall(model, (foot[i], foot[j]), (top[i], top[j]), (0, 0, -40))
    around_, out = np.meshgrid(np.linspace(0, 2 * np.pi, 49), np.r_[0, np.linspace(.08, 1, 15)])
    edge = 96 * np.cos(np.pi / 6) / np.cos((around_ % (np.pi / 3)) - np.pi / 6)
    radius = out * (edge * out ** 3 + 88 * (1 - out ** 3))
    spots = np.dstack([radius * np.cos(around_), radius * np.sin(around_), 60 * np.sqrt(np.maximum(1 - .985 * out ** 2.4, 0)) - 2])
    cornea = 7 * np.clip(1 - (radius / 52) ** 2, 0, 1) ** .8
    spots[..., 2] += cornea
    model.add("eye", sheet(spots, .5 + np.dstack([spots[..., 0], -spots[..., 1]]) / 200, flip=False))
    return model


def broken_eye(shell):
    """The eye that has lost its ball: three panes of red glass left between its ribs, its frame fallen open."""
    model = Joiner(seed=7, vary=.05)
    top = np.array(((-107, -2, 0), (-55, 92, 0), (52, 94, 0), (116, 2, -31), (60, -99, -31), (-52, -94, 0)), float)
    foot = np.array(((-124, -2, -62), (-64, 106, -62), (60, 109, -62), (124, 2, -62), (64, -106, -62), (-60, -109, -62)), float)
    apex, center = np.array((0, 0, 61.0)), (0, 0, -40)
    for i in (0, 1, 2, 4, 5):
        j = (i + 1) % 6
        wall(model, (foot[i], foot[j]), (top[i], top[j]), center)
    for i, j in ((5, 0), (0, 1), (1, 2)):
        pane = shrunk([top[i], top[j], apex], 2.0)
        model.lay("glass", loft, [pane - outward(pane, center) * 1.6, pane + outward(pane, center) * 1.6], crease=20.0)
    for i in (5, 0, 1, 2):
        model.add("bronze", sweep(np.linspace(top[i], apex, 5), 4.2, 8, (.4, 60.0)))
    model.add("bronze", rivet(apex - (0, 0, 2), (0, 0, 1), 7.0, 10), 1.1)
    return model


def eyeball(size=1024):
    """The eye: a dull white ball with fine veins, a fibered brown iris and a black pupil; the source's own measures."""
    y, x = np.mgrid[:size, :size] / size - .5
    far, turn = np.hypot(x, y), np.arctan2(y, x) / (2 * np.pi) % 1
    fibers = noise((size, size), (3, 60), 4, 4)
    ways = fibers[np.clip(far * size * 1.6, 0, size - 1).astype(int), np.clip(turn * size, 0, size - 1).astype(int)]
    broad = noise((size, size), (5, 5), 4, 7)
    veins = step(.05, .0, np.abs(noise((size, size), (7, 7), 5, 9))) * step(.27, .46, far)
    color = np.array((.60, .59, .58)) * (1 + .16 * broad)[..., None]
    color = blend(color, (.40, .13, .10), .35 * veins)
    iris = blend(np.broadcast_to((.26, .115, .055), color.shape), (.44, .24, .11), np.clip(.5 + .7 * ways, 0, 1))
    iris = iris * (1 - .75 * step(.265, .302, far))[..., None] * (1 - .5 * step(.17, .13, far))[..., None]
    color = blend(color, iris, step(.306, .298, far))
    color = blend(color, (.008, .007, .007), step(.142, .128, far))
    return Skin(np.clip(color, 0, 1), 1.2 * broad + 1.4 * ways * step(.3, .28, far) * step(.13, .16, far), np.full((size, size), .9, np.float32))


def shaded_evenly(shell, build, longest):
    """`build`'s model with its long faces split for the shading."""
    return evened(build(shell), longest)


SKINS = {"bronze": partial(material, BRONZE, (126, 80, 24), 1, 1024, .35), "dark": partial(material, BRONZE, (62, 42, 20), 2, 512, .4), "gold": partial(material, BRONZE, (168, 112, 24), 3, 512, .2),
         "black": partial(material, BRONZE, (20, 15, 9), 4, 512), "eye": eyeball, "glass": red_glass}
METAL = Look(True, glossiness=50, specular=1.0, mirror=.55)
LOOKS = {**dict.fromkeys(("bronze", "dark", "gold"), METAL), "black": Look(True), "eye": Look(True, glossiness=110, specular=.7), "glass": Look(True, glossiness=120, specular=1.4, glow=.7)}
MODELS = {"dr_clok1": swinging_arm, "dr_clok2": vented_case, "dr_clok3": disc_case, "dr_clok4": bar, "dr_clok5": partial(hand, tip=-30.0, shoulder=-22.0, foot=2.0),
          "dr_clok6": partial(hand, tip=22.0, shoulder=14.0, foot=-2.0), "dr_eye1": broken_eye, "dr_eye2": whole_eye}
LONGEST = {"dr_clok4": 2.0, "dr_clok5": 1.5, "dr_clok6": 1.5, "dr_eye2": 14.0, "dr_eye1": 14.0}
FAMILY = Family("dwarven_clock", {name: partial(shaded_evenly, build=build, longest=LONGEST.get(name, 7.0)) for name, build in MODELS.items()}, SKINS, LOOKS, reach=25.0, shade=.6, thin=(1.2, 2.5, 6.0, 3.5))

if __name__ == "__main__":
    run(FAMILY, __doc__)
