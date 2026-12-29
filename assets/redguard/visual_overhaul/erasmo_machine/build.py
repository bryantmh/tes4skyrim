"""Build the one-wheeled Dwemer machine Erasmo rides: its brass and steel body with the cockpit, and its wheel.

Run: python assets/redguard/visual_overhaul/erasmo_machine/build.py. See: README.md
"""
from dataclasses import replace
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import settled
from joinery import cushion, material, moved
from orrery import pages as orrery
from overhaul_build import source_image
from parts import lathe, sweep
from plated import Drawing, carve
from refine import Shell
from relief import Layer, box, carved, every, less, oval, polygon, rim, stroke
from remodel import Family, Look, Model, run
from scans import Stuff

BRONZE = Stuff("Metal007", .6, relief=1.8, contrast=1.1, gloss=.55, hue=.4)
STEEL = Stuff("Metal023", .7, relief=1.8, contrast=1.0, gloss=.5, hue=.3)
GLASS = Stuff("Metal023", relief=.15, contrast=.4, gloss=.95, hue=.1)
LEATHER = Stuff("Leather026", .5, relief=2.2, contrast=1.2, gloss=.3)
GILT, AMBER, UMBER, SOOT = (204, 138, 42), (176, 112, 36), (104, 68, 28), (26, 24, 22)
SLATE, NIGHT, PANE = (70, 77, 96), (34, 38, 48), (104, 118, 146)
#: The middle of the wheel from the middle of the body, and how far to either side its hubs' foot is.
AXLE, HUB = np.array((0.0, 5.3, -35.9)), 16.3
#: The wheel's outer radius and that of its faces, and half the width of its tread and of the whole of it.
ROUND, FACE, TREAD, WIDE = 33.0, 28.9, 7.5, 13.0
#: The longest edge along a cut outline, in units, and how far a cut plate is thinned.
FINE, THIN, ROUNDED = 2.8, (1.2, 1.6, 1.6, 1.6), (.2, .8, 1.2, 1.6)
#: The middle of the wheel's page in its pixels, and how many of them a unit is.
WHEEL_MIDDLE, WHEEL_SCALE = (53.0, 59.0), 1.62


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------

def plate(height, *shapes, color=GILT, dome=3.0, stuff=BRONZE):
    """Plates standing off the page."""
    return Layer(every(*shapes), height, stuff, color, lift=6.0, dome=dome, wear=.4)


def sunk(height, *shapes, color=NIGHT, stuff=STEEL, flat=False):
    """Panels set into the page."""
    return Layer(every(*shapes), -height, stuff, color, lift=6.0, flat=flat, wear=.08)


def pane(*shapes):
    """Window glass."""
    return Layer(every(*shapes), -.35, GLASS, PANE, lift=5.0, dome=9.0, wear=.0)


def grooves(*lines):
    """Lines cut into the metal, drawn only."""
    return sunk(.3, *lines, color=UMBER, stuff=BRONZE, flat=True)


#: 441_0, the side of the body: the steel panels let into the high back shell.
FIN_PANELS = (polygon((36, 8), (42, 31), (16, 38), (22, 22)), polygon((13, 43), (44, 37), (46, 43), (13, 52)), polygon((14, 60), (28, 49), (47, 47), (55, 58), (54, 65), (38, 56), (22, 57)),
              polygon((12, 65), (32, 58), (55, 71), (53, 74), (6, 95), (8, 88)), polygon((18, 93), (56, 76), (59, 92), (48, 98), (54, 113), (45, 109), (33, 99), (25, 101)),
              polygon((58, 99), (63, 98), (77, 138), (69, 144), (57, 119)), polygon((12, 102), (34, 103), (35, 112), (15, 130), (4, 123), (5, 109)),
              polygon((41, 118), (53, 117), (68, 143), (54, 141), (36, 127)), polygon((11, 141), (35, 128), (54, 143), (68, 146), (63, 149), (48, 156), (36, 174), (34, 193), (26, 187)))
#: The plates riveted into those panels, and the steel shield in the lowest.
FIN_PLATES = (polygon((35.5, 12), (39.5, 29), (19, 35), (24, 22)), polygon((15.5, 45), (39, 41), (40, 43.5), (15.5, 49.5)), polygon((34, 51), (45, 50), (51, 58), (50, 60.5)),
              polygon((15, 68), (31, 61.5), (48, 70), (12, 86)), polygon((30, 92), (52, 80), (53, 88), (45, 95)), polygon((61, 103), (63, 104), (74, 136), (70, 139)),
              polygon((12, 108), (23, 107), (28, 118), (14, 127), (7, 121), (7, 113)), polygon((25, 106), (32, 106), (33, 110), (29, 115)), polygon((42, 121), (51, 119.5), (54, 125), (45, 128)),
              polygon((47, 131), (56, 128), (65, 140), (57, 138)))
SHIELD = polygon((16, 143), (32, 134), (46, 138), (54, 146), (49, 153), (40, 165), (31, 173), (20, 158))
#: The neck between shell and nose, the steel let into the nose, and the scuttle in it.
NECK, SCUTTLE = polygon((79, 118), (100, 118), (100, 136), (81, 137)), polygon((161, 111), (168, 111), (184, 130), (180, 137), (174, 134))
NOSE = (polygon((142, 102), (160, 104), (183, 120), (193, 131), (173, 140)), polygon((111, 109), (129, 108), (146, 122), (131, 124), (128, 118), (110, 118)))
WINDOWS = (polygon((106, 102), (112, 95), (122, 96), (129, 106), (110, 108)), polygon((142, 144), (149, 143), (148, 156), (141, 160)), polygon((153, 150), (163, 155), (162, 168), (152, 163)),
           polygon((175, 158), (197, 147), (199, 150), (192, 158), (175, 165)), polygon((113, 139), (119, 130), (126, 144), (125, 152), (116, 152)))
#: The steel round the hub, the brass bars across it, and the boxes over it.
HUBSIDE = polygon((72, 171), (121, 168), (131, 190), (131, 212), (120, 219), (106, 228), (93, 225), (72, 207))
BARS = (stroke(2.4, (70, 164), (121, 164)), stroke(2.0, (118, 170), (125, 182), (133, 186)), stroke(2.0, (72, 178), (79, 184)), stroke(1.8, (122, 214), (130, 206)))
BOXES = (polygon((66, 151), (80, 146), (97, 142), (112, 146), (118, 153), (117, 161), (70, 157)),)
SIDE = (
    plate(.55, *FIN_PLATES, color=AMBER), plate(.5, SHIELD, color=SLATE, stuff=STEEL, dome=7.0), sunk(.7, *FIN_PANELS, color=SLATE),
    plate(.5, box(79, 113, 101, 116)), plate(.4, stroke(3, (90, 119), (90, 124))), sunk(.7, NECK, color=SLATE),
    pane(*WINDOWS), plate(.45, *(rim(window, -2.2) for window in WINDOWS), color=AMBER), plate(.45, rim(SCUTTLE, 2.2), color=SLATE, stuff=STEEL), sunk(.6, *NOSE, color=SLATE),
    plate(.45, stroke(2.2, (126, 98), (170, 150), (198, 140)), stroke(2.2, (130, 124), (166, 155), (199, 145)), stroke(2.0, (104, 112), (108, 122), (107, 142)), stroke(2.0, (112, 122), (110, 150))),
    sunk(.7, *(box(x, y, x + 4, y + 6) for x, y in ((77, 151), (85, 149), (96, 148), (107, 152))), color=SOOT), sunk(.5, *BOXES, color=SLATE), plate(.45, *BARS, color=AMBER),
    plate(.4, *(box(x, y, x + 5, y + 3) for x, y in ((124, 194), (124, 199.5), (124, 205))), color=AMBER), sunk(.45, HUBSIDE, color=SLATE),
    grooves(stroke(1.0, (122, 100), (168, 153), (198, 142)), stroke(1.0, (131, 128), (131, 156)), stroke(1.0, (166, 158), (166, 172)), stroke(1.0, (48, 38), (66, 98), (79, 138)), stroke(1.0, (52, 160), (40, 176), (37, 204))))
#: 441_2, the cockpit's rim: the dark leather he sits down into, and the gable of gauges before him.
WELL, GABLE = box(18, 30, 90, 73, 2), polygon((56, 4), (15, 19), (95, 19))
LAMPS, DIALS = ((58, 13), (61.6, 13), (65.2, 13)), ((7, 32, 3.0), (7, 46, 3.0), (6.2, 54, 2.0), (6.2, 71, 3.0), (105, 35, 3.8), (105, 72, 3.2))
RIM = (Layer(WELL, -.8, LEATHER, (44, 34, 26), lift=8.0, dome=14.0, wear=.1), plate(.5, rim(box(13.5, 25.5, 94.5, 77.5, 2), 3.4)), plate(.35, rim(GABLE, 1.6)),
       sunk(.4, polygon((44, 13.5), (53.5, 7.5), (53.5, 13.5)), polygon((57, 7.5), (57, 16), (77, 16)), color=SOOT), sunk(.3, *(oval(x, 16, 1.0) for x in (34, 39, 43.5, 47.5, 51.5)), color=SOOT),
       plate(.45, *(rim(oval(x, y, r + 1.4), 1.4) for x, y, r in DIALS)), sunk(.4, *(oval(*dial) for dial in DIALS), box(101, 50, 109.5, 57), color=SOOT),
       plate(.3, box(1.5, 26, 12, 80, 1.5), box(100, 26, 111, 80, 1.5), color=AMBER))
#: 441_3, the back he leans on: a brass arch round a leather pad, and rolls of leather below it.
ARCH = polygon((32, 0), (62.5, 46), (62.5, 126), (1.5, 126), (1.5, 46))
REST = (Layer(every(*(box(6.5, top, 57.5, top + 11.6, 4) for top in (65, 77.6, 90.2, 102.8, 115.4))), .9, LEATHER, (92, 56, 28), lift=10.0, dome=26.0, wear=.12),
        Layer(polygon((32, 10), (57.5, 48), (57.5, 63.6), (6.5, 63.6), (6.5, 48)), .7, LEATHER, (104, 66, 34), lift=10.0, dome=24.0, wear=.12), plate(.9, rim(ARCH, 4.4)))
STRUTS = (plate(.4, stroke(3, (3, 30), (16, 6), (29, 30)), stroke(3, (16, 6), (16, 31))), sunk(.4, box(1, 1, 31, 31), color=SLATE))


def spoke(turn, *spots):
    """Pixels of the wheel's page at (out, across) `spots` along the way `turn` (degrees) from its middle."""
    cos, sin = np.cos(np.radians(turn)), np.sin(np.radians(turn))
    return [(WHEEL_MIDDLE[0] + out * cos - side * sin, WHEEL_MIDDLE[1] + out * sin + side * cos) for out, side in spots]


def wedge(turn, near=13.0, far=40.0):
    """One of the wheel's plates, widening from the hub to the rim."""
    return polygon(*spoke(turn, (near, -4), (far, -9.5), (far, 9.5), (near, 4)))


SPOKES, GAPS = (90, 270, 24, 156, 204, 336), (0, 57, 123, 180, 237, 303)
#: 441_1, the wheel's face: six plates like spokes between the bright rim and the hub's ring.
DISC = (plate(.7, rim(oval(*WHEEL_MIDDLE, 11), 4.0)), sunk(.8, oval(*WHEEL_MIDDLE, 7), color=SOOT), plate(.8, less(oval(*WHEEL_MIDDLE, 60), oval(*WHEEL_MIDDLE, FACE * WHEEL_SCALE - 2.4))),
        grooves(*(rim(wedge(turn, 16, 37), 1.2) for turn in SPOKES)), plate(.6, *(wedge(turn) for turn in SPOKES), color=AMBER),
        sunk(.4, *(stroke(2.4, *spoke(turn, (14, 0), (43, 0))) for turn in GAPS), color=SOOT))


#: 243_5, a plate of the tread and of the struts: a frame, the seven-sided hollow, the wedge beside it and its engraving.
TREADS = (plate(.45, rim(box(3, 3, 61, 61), 4.5), color=GILT), plate(.35, stroke(2.4, (12, 40), (18, 24), (31, 9)), stroke(2.4, (12, 40), (30, 57)), color=GILT),
          sunk(.45, polygon((22, 21), (30, 14), (50, 13), (51, 19), (44, 28), (30, 28)), polygon((35, 45), (50, 42), (49, 48), (38, 51)), color=UMBER, stuff=BRONZE), grooves(stroke(1.0, (24, 36), (44, 56)), stroke(1.0, (20, 40), (36, 56))))


def small(layers, share):
    """The orrery's plates, cut as much shallower as the machine is smaller."""
    return tuple(replace(layer, height=layer.height * share) for layer in layers)


LAYERS = {"441_0": SIDE, "441_1": DISC, "441_2": RIM, "441_3": REST, "441_4": STRUTS, "243_5": TREADS, "243_8": small(orrery.LAYERS["243_8"], .2)}
GROUND = {"441_0": (BRONZE, GILT), "441_1": (STEEL, (62, 50, 34)), "441_2": (BRONZE, GILT), "441_3": (BRONZE, UMBER), "441_4": (BRONZE, GILT), "243_5": (BRONZE, AMBER), "243_8": (BRONZE, AMBER)}
DRAWING = Drawing(LAYERS, domes={"441_2": ("lamp", tuple((x, y, 1.3, 1.3, .5) for x, y in LAMPS) + tuple((x, y, r * .45, r * .45, .5) for x, y, r in DIALS[:4]))})


def drawn(page):
    """A page of plates over its own ground."""
    stuff, color = GROUND[page]
    return carved(page, stuff, LAYERS[page], color, scale=8 if source_image(page).size[0] > 128 else 12, tiling=page.startswith("243"))


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------

#: The leather pad that closes the cockpit round his waist: its middle on the body, and half its size.
PAD, PAD_SIZE = (-.3, 1.4, 15.6), (17.2, 16.2)
#: How far off the shell the cables lie, clear of its plates.
CABLE_LIFT = .8
#: The red cables, in pixels of 441_0.
CABLES = (((22, 72), (24, 84), (31, 99), (41, 109), (47, 104), (51, 85)), ((32, 65), (32, 84), (35, 100), (42, 108)), ((86, 122), (88, 140), (92, 158), (97, 170)), ((102, 122), (102, 144), (101, 162), (97, 170)),
          ((78, 152), (80, 164), (86, 170), (93, 162), (99, 126)), ((102, 148), (102, 168), (105, 175), (109, 166), (109, 154)), ((123, 110), (125, 122), (128, 127), (130, 119)), ((174, 130), (176, 140), (179, 143), (183, 137), (185, 125)))
#: The hub, as (out from its foot, radius): a bright ring, the dark dome in it and the black hole in that.
HUBS = (("bronze", ((-1.5, 13.8), (2.6, 13.8), (3.4, 13.1), (3.4, 11.9), (2.4, 11.2), (.6, 11.1))), ("dark", ((.8, 11.3), (2.8, 10.2), (4.9, 7.8), (6.1, 6.0), (6.3, 5.4))),
        ("hole", ((6.3, 5.4), (5.9, 4.9), (5.3, 4.6), (5.3, .01))))


def bent(corners, count=30):
    """A cable's texture line through `corners`, without kinks."""
    spots = np.array(corners, float)
    ends = np.concatenate([[2 * spots[0] - spots[1]], spots, [2 * spots[-1] - spots[-2]]])
    at = np.linspace(0, len(spots) - 1.001, count)
    first, share = at.astype(int), (at % 1)[:, None]
    a, b, c, d = (ends[first + k] for k in range(4))
    line = .5 * (2 * b + (c - a) * share + (2 * a - 5 * b + 4 * c - d) * share ** 2 + (3 * b - a - 3 * c + d) * share ** 3)
    return line / source_image("441_0").size


def body(shell):
    """The body: its shell rounded, its pages cut to their drawings, cables along both sides, a hub at each end of the axle."""
    model, shell = Model(), settled(shell).rounded(42, .8, 12.0, .35, ("441_2", "441_3"))
    carve(model, shell, DRAWING, FINE, THIN)
    skin, out = shell.on("441_0"), shell.on("441_0").points[shell.on("441_0").faces][..., 0].mean(1)
    for flank in (skin.pick(out < 0), skin.pick(out > 0)):
        for line in (line for cable in CABLES for line in flank.locate("441_0", bent(cable), CABLE_LIFT)):
            model.add("cable", sweep(line, .45, 7, (.3, 60.0)))
    model.add("pad", moved(cushion(PAD_SIZE, 1.6, .5, 3), PAD))
    for way in (-1, 1):
        for skin, outline in HUBS:
            model.add(skin, lathe(AXLE + (way * HUB, 0, 0), (way, 0, 0), outline, 40, (2.0, 40.0)))
    return model


def turned(rings, page, uv, sides=60):
    """The shell of revolution about x through `rings` ((x, radius), ...); `uv(x, radius, turn)` gives its texture places."""
    grid = [[(x, r, t) for t in np.linspace(0, 2 * np.pi, sides + 1)] for x, r in rings]
    points = np.array([[(x, r * np.cos(t), r * np.sin(t)) for x, r, t in ring] for ring in grid])
    places = np.array([[uv(x, r, t) for x, r, t in ring] for ring in grid])
    corner = lambda values: np.concatenate([np.stack([values[:-1, :-1], *pair], 2).reshape(-1, 3, *values.shape[2:])
                                            for pair in ((values[1:, :-1], values[1:, 1:]), (values[1:, 1:], values[:-1, 1:]))])
    index = np.arange(points[..., 0].size).reshape(points.shape[:2])
    index[:, -1] = index[:, 0]
    faces, uvs, spots = corner(index), corner(places), points.reshape(-1, 3)
    way = np.cross(spots[faces[:, 1]] - spots[faces[:, 0]], spots[faces[:, 2]] - spots[faces[:, 0]])
    inward = (way * spots[faces].mean(1)).sum(1) < 0
    faces[inward], uvs[inward] = faces[inward][:, ::-1], uvs[inward][:, ::-1]
    solid = np.linalg.norm(way, axis=1) > 1e-6
    return Shell(spots, faces[solid], uvs[solid], np.full(solid.sum(), page))


def flat(_x, r, t):
    """A place of the page of the wheel's faces, laid flat on them."""
    size = source_image("441_1").size
    return (WHEEL_MIDDLE[0] + r * WHEEL_SCALE * np.cos(t)) / size[0], (WHEEL_MIDDLE[1] - r * WHEEL_SCALE * np.sin(t)) / size[1]


def wheel(_shell):
    """The wheel, round where the source has ten flats: a tread of the source's ten plates between two faces of spokes."""
    model = Model()
    for way in (-1, 1):
        rings = [(way * WIDE, r) for r in (.01, 8, 18, FACE)] + [(way * (WIDE + TREAD) / 2, (FACE + ROUND) / 2 + .5), (way * TREAD, ROUND)]
        carve(model, turned(rings, "441_1", flat), DRAWING, FINE, ROUNDED)
    tread = turned([(x, ROUND) for x in (-TREAD, 0, TREAD)], "243_5", lambda x, _r, t: (10 * t / (2 * np.pi), .5 + x / (2 * TREAD)))
    carve(model, tread, DRAWING, FINE, ROUNDED)
    return model


SKINS = {**{page: partial(drawn, page) for page in LAYERS}, "bronze": partial(material, BRONZE, GILT, 5, 512), "dark": partial(material, BRONZE, (84, 50, 24), 8, 512), "hole": partial(material, STEEL, (12, 11, 10), 9, 128), "pad": partial(material, LEATHER, (58, 42, 30), 4, 512), "cable": partial(material, LEATHER, (134, 18, 14), 6, 256), "lamp": partial(material, GLASS, (176, 20, 12), 7, 128)}
METAL = Look(True, glossiness=50, specular=.85, mirror=.3)
LOOKS = {**dict.fromkeys(SKINS, METAL), "441_3": Look(True, glossiness=26, specular=.4, mirror=.08), **dict.fromkeys(("pad", "cable"), Look(True, glossiness=24, specular=.35)), "lamp": Look(True, glossiness=110, specular=1.1, glow=.6)}
FAMILY = Family("erasmo_machine", {"rganimerasmoseat": body, "rganimerasmowheel": wheel}, SKINS, LOOKS, reach=9.0, shade=.65, thin=(.3, 1.4, 1.6, 1.8))

if __name__ == "__main__":
    run(FAMILY, __doc__)
