"""The strokes that carve the four-armed idol: its masked face, scrollwork, hands and feet, winged shell and spears."""
import numpy as np
from scipy.ndimage import map_coordinates

from cage_sculpt import along, smoothstep, spline
from statue import grooves, inside

GILT, TEXELS = .65, 8
CUT = {"high": 4.5, "soft": 5.0, "bead": 2.4, "edge": 4.0, "gilt": .7}
#: The shell's wide and narrow straps as (|x|, z), each group with half its width
STRAPS = (((((0, 304), (0, -319)), ((3, 298), (60, 226), (108, 156), (150, 60), (159, -8), (156, -90), (143, -172), (118, -260), (94, -316)),
            ((0, -14), (160, -14)), ((0, -160), (70, -181), (143, -202)), ((0, -316), (96, -316))), 6.0),
          ((((0, 158), (22, 166), (40, 186), (58, 188), (74, 176), (92, 172)), ((92, 172), (80, 142), (62, 122), (66, 96), (90, 78), (104, 52)),
            ((62, 122), (44, 138), (24, 122), (20, 96)), ((14, 210), (30, 206), (34, 190), (22, 178)), ((20, 60), (46, 20), (84, 4), (120, 24)),
            ((0, -46), (32, -46), (52, -64), (52, -100), (34, -113), (18, -103), (0, -104)), ((52, -100), (84, -114), (112, -104), (128, -70)),
            ((52, -64), (84, -46), (122, -36)), ((20, -150), (58, -134), (96, -148), (134, -140)),
            ((0, -196), (38, -200), (48, -218), (30, -238), (0, -248)), ((48, -218), (84, -226), (112, -216)),
            ((30, -238), (52, -270), (78, -288), (102, -270))), 3.0))
SHELL = (((-102, -320), (-152, -172), (-168, -8), (-118, 160), (0, 316), (118, 160), (168, -8), (152, -172), (102, -320)),)
UP_HEAD = (((99, 326), (93, 397), (142, 486), (158, 386), (130, 322)),)
LOW_HEAD = (((216, 112), (270, 154), (372, 166), (298, 95), (232, 82)),)
#: The middle of each arm from shoulder to hand
UPPER = {1: ((128, 70, 128), (175, 62, 142), (228, 44, 172), (250, 24, 204), (214, 44, 246), (160, 76, 272), (100, 116, 280)),
         -1: ((-128, 70, 128), (-175, 50, 142), (-228, 46, 168), (-250, 64, 204), (-214, 112, 246), (-160, 142, 270), (-100, 166, 285))}
LOWER = {1: ((150, 62, 52), (200, 66, 48), (250, 50, 8), (290, 6, -44), (250, -56, -58), (205, -120, -66)),
         -1: ((-150, 62, 52), (-205, 66, 44), (-250, 56, 5), (-268, 20, -50), (-235, -36, -62), (-195, -110, -66))}


def eye(a, b, size):
    """(lines, rings) of the idol's eye motif around (a, b): an almond, an iris and a pupil."""
    top = [(a + size * u, b + size * v) for u, v in ((-1.4, 0), (-.75, .62), (0, .9), (.75, .62), (1.4, 0))]
    low = [(u, 2 * b - v) for u, v in top]
    return [top, low], [(a, b, .5 * size), (a, b, .16 * size)]


def carve_face(brush):
    """The mask: a bare crest with two brow horns, sunken eyes, a hooked nose and a frowning, tusked mouth."""
    c = brush.fold(0)
    c.ball((31, -18, 238), (22, 21, 11), k=5, carve=True)
    c.ball((30, 5, 237), (12, 9, 8), k=1.5)
    c.ball((28, -4.5, 236), (4, 3, 4), k=1, carve=True)
    c.tube([(5, -14, 243), (18, -17, 250), (36, -15, 254), (56, -3, 251)], (4, 5.5, 5, 2.5), k=4)
    c.tube([(9, -13, 233), (28, -12, 225), (50, -3, 236)], (2.5, 3.5, 2), k=3)
    c.tube([(0, -9, 252), (0, -20, 230), (0, -29, 213)], (5, 7, 9), k=6)
    c.ball((8, -24, 211), (6, 7, 5), k=4)
    c.ball((5, -31, 207), (2.6, 4, 2.4), k=1.5, carve=True)
    c.tube([(9, -20, 206), (22, -18, 192), (33, -13, 172), (38, -9, 156)], (3, 4, 4, 2), k=4)
    c.tube([(17, -13, 222), (30, -9, 208), (38, -2, 190)], (2, 2.6, 1.6), k=4, carve=True)
    c.ball((0, -22, 163), (26, 12, 8.5), k=3, carve=True)
    c.tube([(0, -25, 175), (16, -23, 171), (31, -14, 157)], (4.2, 4.2, 2.5), k=3, material=.5)
    c.tube([(0, -28, 152), (16, -25, 152), (31, -15, 154)], (4.6, 4.2, 2.4), k=3, material=.5)
    for x, length in ((4, 6), (12, 6), (20, 9)):
        c.tube([(x, -21, 171), (x, -23, 170 - length)], (3.4, 1.5), k=.8, smooth=False, material=1.0)
    c.tube([(21, -23, 153), (22, -28, 163), (21, -29, 173)], (3.6, 2.8, .7), k=1, material=1.0)
    c.ball((0, -25, 143), (13, 9, 7), k=6)
    c.tube([(33, 6, 268), (33, -16, 280), (33, -34, 289), (33, -49, 297)], (11, 8, 5, .8), k=5)
    for step in range(5):
        c.tube([(33, -8 - 7 * step, 275 + 3.7 * step), (33, -9 - 7 * step, 275.5 + 3.7 * step)], 9.8 - 1.5 * step, k=1.2, smooth=False)
    c.tube([(0, 2, 276), (0, 30, 312), (0, 60, 346)], (4, 5, 4), k=5)
    c.tube([(17, 0, 268), (24, 26, 300), (14, 58, 340)], (3, 4, 2), k=5)
    x, y, z = c.points.T
    c.swell(np.zeros(len(x)), .5 * smoothstep(254, 270, z) * smoothstep(52, 42, x) * smoothstep(74, 62, y))


def carve_chest(brush):
    """The chest: a braided collar, the great eye, two ringed bosses with rays, and the banded belly below them."""
    c = brush.fold(0)
    x, y, z = c.points.T
    where = smoothstep(30, 5, y) * smoothstep(158, 142, x) * smoothstep(-212, -204, z) * smoothstep(152, 140, z)
    where = where * (1 - smoothstep(120, 150, x) * (z < -20) * (z > -108))
    lines, rings = eye(0, 38, 27)
    lines += [[(0, 78), (30, 90), (70, 112), (126, 136)], [(0, 96), (28, 108), (66, 131), (104, 150)]]
    lines += [[(t, 78 + .47 * t), (t + 8, 100 + .44 * t)] for t in range(8, 112, 15)]
    lines += [[(0, 9), (14, 8), (30, 1), (16, -12), (0, -17)], [(6, -18), (20, -45), (37, -76), (30, -95), (0, -100)],
              [(0, -30), (10, -48), (15, -70), (0, -82)], [(58, 10), (54, -12), (62, -44), (56, -78), (40, -104)],
              [(108, 4), (92, -14), (90, -48), (100, -78), (82, -102)], [(140, 18), (128, -16), (134, -60), (118, -106)],
              [(0, -116), (44, -116), (86, -122), (124, -132)], [(0, -138), (50, -142), (112, -158)], [(0, -164), (46, -168), (98, -182)]]
    lines += [[(t, -118 - .04 * t), (t + 9, -138 - .1 * t)] for t in range(12, 108, 19)]
    turns = np.radians(np.arange(-100, 220, 32))
    lines += [[(94 + 25 * np.cos(a), 34 + 27 * np.sin(a)), (94 + 40 * np.cos(a), 34 + 42 * np.sin(a))] for a in turns]
    c.engrave(where, [0, 2], lines, [*rings, (94, 34, 20), (73, -46, 9), (112, -40, 11)], **CUT)
    ring = np.hypot(x - 94, z - 34)
    c.swell(where * (4 * np.exp(-((ring - 14.5) / 3.6) ** 2) - 9 * smoothstep(12, 6, ring)), .8 * where * np.exp(-((ring - 14.5) / 3.6) ** 2))
    c.swell(where * 6 * np.sqrt(np.clip(1 - (np.hypot(x, z - 38) / 12) ** 2, 0, 1)), 1.0 * where * (np.hypot(x, z - 38) < 11))
    c.tube([(0, -92, -205), (60, -84, -206), (120, -56, -204), (152, 0, -206)], (5, 5, 4, 2), k=5, carve=True)


def carve_flanks(brush):
    """The idol's sides and legs: rows of eyes with curling bands between them."""
    c = brush.fold(0)
    x, y, z = c.points.T
    low, high = np.minimum(145 - .08 * z, 176), 30
    side = smoothstep(118, 142, x) * smoothstep(-30, 0, y) * smoothstep(low + 8, low - 8, y) * (x < 184) * smoothstep(-212, -200, z)
    side = side * smoothstep(118, 100, z) * (1 - (z > 18) * (z < 78) * (y > high) * (x > 148))
    lines, rings = [], []
    for a, b, size in ((106, -26, 24), (45, -44, 22), (110, -128, 27), (42, -140, 24), (75, 90, 15)):
        more, round_ones = eye(a, b, size)
        lines, rings = lines + more, rings + round_ones
    lines += [[(10, -84), (45, -90), (80, -82), (118, -86), (155, -78)], [(10, -176), (50, -182), (90, -172), (135, -180), (165, -174)]]
    c.engrave(side, [1, 2], lines, rings, **CUT)
    leg = smoothstep(86, 104, x) * smoothstep(-216, -226, z) * smoothstep(-316, -308, z)
    lines, rings = eye(-20, -268, 26)
    more, others = eye(62, -262, 22)
    c.engrave(leg * smoothstep(140, 168, x) * smoothstep(-104, -90, y) * (y < 96), [1, 2], lines + more, rings + others, **CUT)
    lines, rings = eye(148, -254, 20)
    lines += [[(96, -262), (116, -240), (150, -226), (190, -238), (212, -262)]]
    c.engrave(leg * smoothstep(-52, -72, y) * smoothstep(-284, -276, z), [0, 2], lines, rings, **CUT)


def carve_arms(brush):
    """Banded arms: gilt rings at both ends, an eye at each elbow, and chevrons between two cords down their fronts."""
    points = brush.points.astype(float)
    for arms, wide in ((UPPER, 24), (LOWER, 20)):
        for path in arms.values():
            line = spline(np.array(path, float), steps=6)
            place, gap = along(points, line)
            whole = np.linalg.norm(np.diff(line, axis=0), axis=1).sum()
            near = smoothstep(62, 50, gap) * (place > 12) * (place < whole - 6)
            for spot in (.20, .27, .80, .87):
                band = near * np.exp(-((place - spot * whole) / 5.5) ** 4)
                brush.swell(5 * band, GILT * band)
            draw_chevrons(brush, near * smoothstep(.29, .32, place / whole) * smoothstep(.78, .75, place / whole), line, wide)


def draw_chevrons(brush, near, line, wide):
    """Chevrons between two cords along the front of the arm that runs down `line`, with an eye at its elbow."""
    flat = line[:, [0, 2]]
    way = np.gradient(flat, axis=0)
    way /= np.linalg.norm(way, axis=1)[:, None]
    out = np.stack([-way[:, 1], way[:, 0]], 1)
    middle = len(line) // 2
    lines = [flat + side * .62 * wide * out for side in (1, -1)]
    lines += [[a + .55 * wide * n, a + .4 * wide * w, a - .55 * wide * n] for a, w, n in zip(flat[::2], way[::2], out[::2])
              if np.linalg.norm(a - flat[middle]) > 1.6 * wide]
    brush.engrave(near, [0, 2], lines, [(*flat[middle], .75 * wide), (*flat[middle], .3 * wide)], **CUT)


def shape_hands(brush):
    """Clenched fists on the two arms held before the belly, and clawed toes."""
    for middle, front in ((202, -180), (-157, -194)):
        for step in range(4):
            x = middle + 21 * (step - 1.5)
            end = front + 3 * abs(step - 1.2)
            brush.tube([(x, end + 42, -46), (x, end + 6, -40), (x, end - 5, -58), (x, end + 4, -82), (x, end + 34, -90)],
                       (11, 12.5, 12, 11, 9), k=2.5)
        inner = -np.sign(middle)
        brush.tube([(middle + 42 * inner, front + 62, -66), (middle + 40 * inner, front + 18, -76), (middle + 10 * inner, front - 8, -88)],
                   (13, 11.5, 9), k=3)
    c = brush.fold(0)
    for step, x in enumerate((112, 139, 166, 192)):
        reach = -124 + 3 * abs(step - 1.4)
        c.tube([(x, -92, -286), (x, reach, -296), (x, reach - 8, -307)], (13, 13.5, 10.5), k=6)
        c.tube([(x, reach - 14, -304), (x, reach - 25, -309), (x, reach - 32, -316)], (6.5, 4.2, .8), k=1.5, material=1.0)


def round_body(brush):
    """The trunk and thighs, their flat facets worked round."""
    x, y, z = np.abs(brush.points[:, 0]), brush.points[:, 1], brush.points[:, 2]
    where = smoothstep(196, 170, x) * smoothstep(192, 184, y) * smoothstep(134, 110, z) * smoothstep(-306, -280, z)
    near = np.flatnonzero(where > 0)
    if len(near):
        soft = -brush.depth(brush.points[near], 11.0) * brush.size - 1.5 * brush.size
        brush.clay.dist[near] += where[near] * (soft - brush.clay.dist[near])


def on_shell(points):
    """(whether each point belongs to the shell on the idol's back, how deep it lies in a strap, in units)."""
    x, y, z = points.T
    where = smoothstep(209, 213, y)
    back = np.flatnonzero(where > 0)
    where[back] *= smoothstep(-1, 1, inside(points[back][:, [0, 2]], SHELL))
    deep = np.full(len(points), -50.0)
    near = np.flatnonzero(where > 0)
    for lines, half in STRAPS if len(near) else ():
        low, gaps = grooves(lines, ())
        spots = ((np.stack([np.abs(x[near]), z[near]], 1) - low) * TEXELS).T[::-1]
        deep[near] = np.maximum(deep[near], half - map_coordinates(gaps, spots, order=1, mode="nearest"))
    return where, deep


def carve_shell(brush):
    """The beetle shell: raised red straps with hammered, domed gold between them."""
    x, y, z = brush.points.T
    back = np.flatnonzero((y > 185) & (y < 235))
    rim = inside(brush.points[back][:, [0, 2]], SHELL) - 3
    brush.clay.blend(back, np.maximum(np.abs(y[back] - 214) - 4, -rim) * brush.size, 2 * brush.size)
    where, deep = on_shell(brush.points)
    field = np.clip(-deep, 0, None)
    bumps = np.sin(x / 7 + 2 * np.sin(z / 19)) * np.sin(z / 8 + 1.5 * np.sin(x / 15))
    brush.swell(where * (6 * smoothstep(-2, 3, deep) + 7 * (1 - np.exp(-field / 12)) + 1.2 * bumps * smoothstep(3, 10, field)),
                .85 * where * smoothstep(1, -2, deep))


def spearheads(points):
    """(which points belong to a spearhead, which to one of the two lower ones)."""
    x, y, z = np.abs(points[:, 0]), points[:, 1], points[:, 2]
    low = (.932 * x + .363 * z > 246) & (x > 200)
    return (y > 176) & (y < 220) & (low | ((z > 330) & (x > 80) & (x < 170))), low


def forge_spears(brush):
    """Four leaf-shaped iron spearheads with a middle ridge, bound to their shafts."""
    x, z = np.abs(brush.points[:, 0]), brush.points[:, 2]
    head, low = spearheads(brush.points)
    flat = np.stack([x, z], 1)
    deep = np.where(low, inside(flat, LOW_HEAD), inside(flat, UP_HEAD))
    blade = np.maximum(np.abs(brush.points[:, 1] - 200) - 13 * np.clip(deep / 24, 0, 1) ** .7, -deep) * .8 * brush.size
    brush.clay.dist[:] = np.where(head, blade, brush.clay.dist)
    c = brush.fold(0)
    for end, way in (((114, 197, 326), np.array((.18, 0, .98))), ((224, 197, 97), np.array((.932, 0, .363)))):
        for step in range(-4, 2):
            at, rim = np.array(end) + 6 * step * way, step in (-4, 1)
            c.tube([at - 1.2 * way, at + 1.2 * way], 18.5 if rim else 16.5, k=2, smooth=False, material=GILT * rim)
    ridge = np.where(low, .363 * (x - 224) - .932 * (z - 97), .98 * (x - 114) - .18 * (z - 326))
    brush.swell(head * smoothstep(2, 14, deep) * 3 * np.exp(-(ridge / 4) ** 2))


def cut_pedestal(brush):
    """The stone pedestal: two worn moldings under its edge, and rough-hewn sides; the idol itself is worn lightly."""
    z = brush.points[:, 2]
    stone = smoothstep(-320, -324, z)
    lift = 4 * np.exp(-((z + 329) / 5) ** 4) - 4 * np.exp(-((z + 338) / 3.5) ** 2)
    lift += 5 * np.exp(-((z + 362) / 6) ** 4) - 4 * np.exp(-((z + 372) / 3.5) ** 2)
    brush.swell(stone * lift)
    brush.rough(.5 + 2.2 * stone * smoothstep(-372, -385, z), 70, 1)
    brush.rough(.35 + .7 * stone, 17, 3)


STROKES = (round_body, carve_face, carve_chest, carve_flanks, carve_arms, shape_hands, carve_shell, forge_spears, cut_pedestal)
