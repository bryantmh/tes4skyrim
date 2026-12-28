"""Build the dwarven dials: great half and whole discs of plate with their bosses, the paneled posts and pistons that carry them."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import settled
from dwarven_plates import red_glass
from joinery import Joiner, loft, material
from parts import lathe
from plated import Drawing, carve
from relief import Layer, box, carved, every, less, mirrored, oval, polygon, rim, stroke, within
from remodel import Family, Look, Model, run
from scans import Stuff

BRONZE = Stuff("Metal007", .6, relief=1.8, contrast=1.1, gloss=.55, hue=.5)
DARK = Stuff("Metal017", .7, relief=1.6, contrast=.8, gloss=.35, hue=.3)
ENAMEL = Stuff("Metal007", .45, relief=1.4, contrast=1.2, gloss=.7, hue=.3)
OLIVE, GOLD, RED, NIGHT = (112, 88, 34), (152, 98, 24), (126, 42, 12), (30, 24, 12)

#: The disc's own outline on its page, whose foot is the disc's middle line, and the two round openings at that line.
DISC, LOBES = oval(86, 84, 86, 83), every(oval(48, 84, 23, 23), oval(125, 84, 23, 23))
#: The plates' seams, and the small windows of the panel.
SEAMS = (((62, 4), (62, 29), (97, 29), (97, 5)), ((104, 8), (104, 28), (140, 28)), ((104, 18), (137, 18)), ((37, 16), (60, 16)), ((33, 20), (60, 20)), ((8, 63), (30, 63)), ((110, 58), (165, 58)), ((42, 42), (54, 42)), ((114, 34), (128, 34)))
WINDOWS = (box(88, 32.5, 96.5, 37), box(88, 38.5, 96.5, 42.5), box(88, 44, 95, 51.5), box(98.5, 32.5, 103.5, 52), box(105, 38.5, 108.5, 52))
BOSSES = ((28.5, 42.5), (142.5, 42.5))

DIAL = (Layer(every(*WINDOWS), -3.0, DARK, NIGHT, 9.0, wear=0),
        Layer(rim(box(66, 36, 81, 48), 2.2), 1.2, BRONZE, GOLD, 5.0, 3.0, wear=.5),
        Layer(box(63, 33, 84, 52), -3.0, DARK, NIGHT, 9.0, wear=0),
        Layer(box(56, 30, 110, 55.5), 2.4, BRONZE, (126, 98, 34), 7.0, wear=.5),
        Layer(every(*(rim(oval(x, y, 12.2, 12.2), 3.6) for x, y in BOSSES)), 2.6, BRONZE, GOLD, 7.0, 5.0, wear=.5),
        Layer(within(less(DISC, box(-9, 80.5, 181, 99)), less(DISC, oval(86, 84, 81.5, 78.5))), 2.6, ENAMEL, RED, 8.0, 4.0, wear=.4),
        Layer(less(every(oval(48, 84, 28, 28), oval(125, 84, 28, 28)), LOBES), 1.8, ENAMEL, RED, 6.0, 4.0, wear=.4),
        Layer(within(LOBES, DISC), -2.2, BRONZE, (118, 82, 36), 7.0, wear=.3),
        Layer(every(*(stroke(1.1, *line) for line in SEAMS)), -.1, DARK, NIGHT, 5.0, flat=True, wear=0))
EDGE = (Layer(every(box(6.5, -2, 12.5, 66), box(19.5, -2, 25.5, 66)), 1.8, ENAMEL, RED, 7.0, 4.0, wear=.5), Layer(every(box(-2, -2, 2.5, 66), box(29.5, -2, 34, 66)), 1.2, BRONZE, OLIVE, 6.0, wear=.5))
SUNK = less(box(11, 11, 53, 54), box(17, 17, 47, 48))
PANEL = (Layer(box(17, 17, 47, 48), .7, BRONZE, (124, 90, 40), 7.0, wear=.5), Layer(SUNK, -1.7, DARK, NIGHT, 9.0, wear=0))
GRILLE = (Layer(every(box(21, 22, 25, 45), box(28, 22, 32, 45), box(36, 20, 44, 45)), -1.9, DARK, NIGHT, 9.0, wear=0), Layer(less(box(11, 11, 53, 54), box(15.5, 15.5, 48.5, 50)), -1.7, DARK, NIGHT, 9.0, wear=0))
RIM, STRIP = Layer(box(-9, -9, 137, 73), -.8, DARK, NIGHT, 7.0, wear=0), lambda wide: Layer(box(-9, 5, wide + 9, 59), 1.2, BRONZE, (150, 100, 30), 7.0, 3.0, wear=.5)


def both(shape):
    """A shape of the scarab's right or left with its fellow."""
    return every(shape, mirrored(shape, 128))


#: The scarab of the turning pad: plated head and wing cases, a jeweled back, six jointed legs.
LEGS = both(every(*(stroke(7.0, *line) for line in (((33, 78), (48, 71), (68, 72), (82, 96)), ((38, 146), (57, 123), (84, 128)), ((57, 194), (67, 163), (100, 157))))))
SCARAB = (Layer(polygon((103, 122), (153, 122), (143, 197), (112, 197)), 4.6, ENAMEL, (142, 38, 18), 8.0, 7.0, wear=.5),
          Layer(oval(128, 38, 15, 15), 3.4, ENAMEL, (70, 22, 10), 8.0, 8.0, wear=.5), Layer(both(stroke(5.0, (104, 34), (106, 46), (116, 56))), 3.0, BRONZE, GOLD, 7.0, 3.0, wear=.6),
          Layer(both(polygon((129, 56), (110, 58), (84, 77), (77, 98), (129, 102))), 4.0, BRONZE, (168, 112, 34), 9.0, 7.0, wear=.6),
          Layer(both(polygon((129, 104), (78, 103), (82, 136), (87, 150), (107, 188), (128, 223), (129, 223))), 3.0, BRONZE, (150, 62, 24), 9.0, 6.0, wear=.5),
          Layer(LEGS, 2.6, BRONZE, (172, 84, 30), 8.0, 5.0, wear=.6), Layer(rim(oval(128, 128, 121, 121), 5.0), 1.4, BRONZE, (150, 92, 28), 6.0, 3.0, wear=.5))
FLAT = {"233_2": (), "234_2": (), "234_1": (), "244_0": ()}
DRAWING = Drawing({"233_0": DIAL, "233_3": EDGE, "234_0": PANEL, "234_4": GRILLE, "247_3": PANEL, "247_4": GRILLE, "247_1": (STRIP(256), RIM), "247_6": (STRIP(128), RIM), "30_0": SCARAB, **{page: (Layer(box(0, 0, 1, 1), .1, BRONZE, flat=True),) for page in FLAT}},
                  domes={"233_0": ("gold", tuple((x, y - 1, 7.2, 7.2, 13.0) for x, y in BOSSES))}, plates=("233_0",))
#: Half of a round boss, middle to edge, as (height, radius); the other side is the same.
BOSS = ((27.0, .02), (26.2, 7), (23.6, 13.5), (19.0, 19.5), (13.0, 23.4), (9.4, 25.0), (8.6, 27.0), (8.6, 31.0), (10.4, 33.0), (12.6, 36.5), (12.8, 42.0), (10.8, 46.0), (9.6, 48.0), (9.6, 52.0), (11.4, 54.0), (12.0, 57.0), (11.4, 61.5), (9.0, 63.8))


def plate(shell, fineness=5.0):
    """A dial, a post or a piston: every page cut to its drawing, real domes on the dials."""
    model = Model()
    carve(model, settled(shell), DRAWING, fineness, (6, 4, 3, 3))
    return model


def bosses(shell):
    """The two loose bosses, a dome in a rolled ring on each side."""
    model = Joiner(seed=3, vary=.04)
    outline = [(-high, radius) for high, radius in BOSS] + [(high, radius) for high, radius in BOSS[::-1]]
    for x in (0, 192):
        model.add("gold", lathe((x, 0, 0), (0, 0, 1), outline, 36, (6.0, 60.0)))
    return model


def light(shell):
    """The light weapon: its three beams and hub paneled, the great red crystal hung under them cut with clean edges."""
    model = plate(shell.pick(shell.page != "31_0"), 6.0)
    ends = [np.array(ring, float) for ring in (((-61, 25), (-18, -42), (61, -25), (18, 42)), ((-120, 50), (-28, -68), (120, -50), (28, 68)))]
    loops = []
    for ring, size, z in ((ends[0], 1.0, -158), (ends[1], .97, -262), (ends[1], 1.0, -267), (ends[1], .97, -272), (ends[1], .02, -480)):
        after, before = np.roll(ring, -1, 0), np.roll(ring, 1, 0)
        cut = np.stack([ring + (before - ring) * .05, ring + (after - ring) * .05], 1).reshape(-1, 2) * size
        loops.append(np.column_stack([cut, np.full(8, z)]))
    model.add("crystal", loft(loops, 3, crease=12.0, tile=180.0))
    return model


def drawn(page, stuff, color, scale=10, tiling=True):
    """A page cut to its drawing."""
    return carved(page, stuff, DRAWING.layers[page], color, scale, tiling=tiling)


SKINS = {**{page: partial(drawn, page, BRONZE, color, 12) for page, color in (("247_3", (118, 92, 34)), ("247_4", (118, 92, 34)), ("247_1", NIGHT), ("247_6", NIGHT))},
         "30_0": partial(drawn, "30_0", BRONZE, (84, 36, 12), 6), "crystal": red_glass, "233_0": partial(drawn, "233_0", BRONZE, OLIVE, tiling=False), "233_3": partial(drawn, "233_3", DARK, (58, 34, 14), 12), "234_0": partial(drawn, "234_0", BRONZE, (120, 82, 40)),
         "234_4": partial(drawn, "234_4", BRONZE, (120, 82, 40)), "gold": partial(material, BRONZE, GOLD, 5, 512), **{page: partial(material, BRONZE, (128, 88, 40), 6, 512) for page in FLAT}}
LOOKS = {**{page: Look(page.startswith("247"), glossiness=50, specular=.9, mirror=.4) for page in SKINS}, "crystal": Look(True, glossiness=120, specular=1.4, mirror=.3, glow=.35)}
FAMILY = Family("dwarven_dials", {**dict.fromkeys(("dr_flwr1", "dr_flwr2", "dr_flwr8", "dr_flwr9"), plate), "dr_flwr3": bosses, "dr_pad01": plate, **dict.fromkeys([f"dr_dora{number}" for number in range(1, 7)], plate), "dr_laser": light, "dr_flwr5": plate, "dr_flwr6": plate}, SKINS, LOOKS, reach=25.0, shade=.65, thin=(1.2, 1.8, 2.0, 3.0))

if __name__ == "__main__":
    run(FAMILY, __doc__)
