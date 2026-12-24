"""Build the tavern's mounted dragon head on its iron-faced oak shield, and the palace kitchen's roast on its spit."""
from functools import partial
from pathlib import Path
import sys

import numpy as np
from shapely.geometry import Polygon, box as rectangle

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from cage_sculpt import along, smoothstep, spline
from joinery import Joiner, material, rivet, shaped
from openings import parts_of
from parts import beam, lathe, sweep
from remodel import Family, Look
from scans import Stuff
from statue import Statue, inside, run

#: The dragon's middle, and the line of its lower jaw's edge as (distance out, y, z), snout to cheek.
MIDDLE = 1.5
LIP = ((7, -62, -79), (12, -50, -70), (17, -38, -59.5), (21.5, -24, -47), (25, -10, -35), (26.5, 4, -23))
HORN = ((25, 20, 34), (31, 24, 48), (39, 27.5, 63), (49, 31, 77))
CHEEK_HORN = ((26, 28, -5), (35, 38, -1), (44, 50, 3), (52.5, 62, 7))
#: The crest's spines as (y, z) from root to tip, and the finned ridge of its neck.
SPINES = (((-28, 10), (-20, 32), (-3, 52), (17, 72)), ((-16, 26), (-7, 40), (6, 48), (21, 58)), ((26, 36), (30, 52), (36, 70)), ((28, 34), (36, 46), (50, 57)),
          ((46, 30), (60, 45), (77, 62)), ((58, 36), (72, 49), (89, 57)))
#: The head's top edge under the crest, as depths and heights.
CROWN = ((-32, -14, 10, 30, 46, 90), (8, 32, 39, 38, 30, 52))
#: The webs between the spines, as (y, z) outlines.
WEBS = (((-30, 7), (-25, 22), (-19, 33), (-12, 43), (3, 53), (17, 72), (11.5, 52), (21, 58), (12, 36), (0, 30)),
        ((24, 34), (30, 52), (36, 70), (34.5, 53), (50, 57), (39, 45), (43, 32), (34, 28)), ((44, 28), (60, 45), (77, 62), (90, 57), (93, 46), (60, 30)))
SHIELD = ((-59.5, 90.5), (59.5, 90.5), (59.5, -65.5), (50.5, -74.5), (12.5, -82.5), (0, -90.5), (-12.5, -82.5), (-50.5, -74.5), (-59.5, -65.5))
#: The way the dragon's snout points, as (y, z).
SNOUT = np.array((-.82, -.57))


def scales(brush, share):
    """Overlapping scales over the head and neck, larger toward the neck, as high as `share` says at each point."""
    x, y, z = brush.points.T
    down = y * SNOUT[0] + z * SNOUT[1]
    across = np.arctan2(x - MIDDLE, y * -SNOUT[1] + z * SNOUT[0] + 8)
    size = np.interp(down, (-60, 0, 90), (6.4, 4.8, 3.2))
    row, column = -np.log(size / 3) * 14 + down / size, across * 24 / size
    best = np.zeros(len(x))
    for shift in (0.0, .5):
        a, b = np.mod(row + shift, 1) - .5, np.mod(column + shift, 1) - .5
        best = np.maximum(best, np.clip(1 - 4.4 * b ** 2 - 3.2 * (a + .1) ** 2, 0, 1) ** .7 * (1 - .35 * a))
    brush.swell(share * .19 * size * (best - .45))


def spots(line):
    """Places given as distances out from the dragon's middle."""
    return [(MIDDLE + a, b, c) for a, b, c in line]


def skull(brush):
    """The dragon's skin and skull: scales, a finned crest, heavy brows over sunken eyes, nostrils, and cheekbones."""
    x, y, z = brush.points.T
    board = np.where(y > 88, np.maximum.reduce([y - 97, np.abs(x - MIDDLE) - 31, z - 63, -9 - z]), -99)
    brush.clay.dist[:] = np.maximum(brush.clay.dist, board * brush.size)
    half, lip = brush.fold(MIDDLE), np.array(LIP, float)
    half.tube(spots(lip * (.45, 1, 1) + (0, 5, 12)), (6, 8, 10, 12, 13, 13), k=5)
    half.tube(spots(lip * (.45, 1, 1) + (0, 9, -8)), (4, 6, 7.5, 9, 10, 9), k=5)
    web = np.maximum(np.abs(x - MIDDLE) - 1.1, -inside(brush.points[:, 1:], WEBS))
    near = np.flatnonzero(web < 25)
    brush.clay.blend(near, web[near] * brush.size, .8 * brush.size)
    half.tube(spots(((9, -56, -40), (14, -40, -20), (20, -24, 0), (26, -8, 13), (28, 8, 20), (26, 20, 32))), (3.0, 3.8, 4.4, 5.2, 5.0, 4.0), k=4)
    half.ball((MIDDLE + 27, -4, 3), (6.5, 9.5, 6.5), k=2.5, carve=True)
    half.ball((MIDDLE + 23.6, -3.5, 3), (5.2, 5.6, 5.0), k=.5, material=1.0)
    half.tube(spots(((25.5, -12, 0), (29.2, -4, 7.6), (28, 5, 5))), (1.3, 1.8, 1.2), k=1)
    half.tube(spots(((25.5, -12, 0), (28.4, -4, -2.2), (28, 5, 4))), (1.1, 1.4, 1.0), k=1)
    half.tube(spots(((22, -18, -14), (26, -4, -12), (28, 10, -4), (27, 22, 4))), (2.4, 3.2, 3.4, 2.4), k=4)
    half.ball((MIDDLE + 10.5, -61, -50), (4.0, 5.0, 3.4), k=1.5, carve=True)
    half.tube(spots(((9, -67, -52), (12.5, -61, -46), (13, -53, -48))), (1.4, 1.9, 1.2), k=1.6)
    for spine in SPINES:
        brush.tube([(MIDDLE, *spot) for spot in spine], np.linspace(1.9, .5, len(spine)), k=1.2)


def teeth_and_horns(brush):
    """The dragon's lips and fangs, the beak at its snout, and its ringed horns."""
    half, lip = brush.fold(MIDDLE), spline(np.array(LIP, float), steps=6)
    half.tube(spots(lip + (.4, 0, 3.4)), 1.9, k=1.6)
    half.tube(spots(lip + (.2, 3, -4.6)), 1.8, k=1.6)
    for step, long in enumerate((8.5, 6.2, 7.6, 5.6, 6.8, 5.2, 5.6, 4.4, 4.0)):
        root = lip[3 + 3 * step]
        half.tube(spots((root + (.6, 0, 2.4), root + (1.3, -.8, 2.4 - .6 * long), root + (.7, .6, 2.4 - long))), (1.7, 1.2, .25), k=.4, material=1.0)
        half.tube(spots((root + (-.4, 5, -4), root + (.2, 4.6, -4 + .5 * long), root + (-.2, 5, -4 + .8 * long))), (1.4, 1.0, .25), k=.4, material=1.0)
    brush.tube([(MIDDLE, -58, -58), (MIDDLE, -67, -54), (MIDDLE, -73.5, -46)], (5.0, 3.2, .5), k=2.0, material=.75)
    brush.tube([(MIDDLE, -68, -62), (MIDDLE, -72, -74), (MIDDLE, -69.5, -87)], (5.0, 3.6, .5), k=2.5, material=.7)
    for line, radii in ((HORN, (6.4, 5.2, 3.4, .5)), (CHEEK_HORN, (5.6, 4.4, 2.8, .5))):
        path = np.array(spots(line), float)
        half.tube(path, radii, k=2.0, material=.75)
        place, gap = along(half.points.astype(float), spline(path, steps=6))
        whole = np.linalg.norm(np.diff(path, axis=0), axis=1).sum()
        near = smoothstep(8.5, 7, gap) * smoothstep(3, 8, place) * smoothstep(whole, .7 * whole, place)
        brush.swell(near * .55 * (np.abs(np.sin(place / 2.0)) ** .6 - .6))


def hide(brush):
    """The dragon's scales, over all but its horns, eyes, lips and crest, whose webs are ribbed instead."""
    x, y, z = brush.points.T
    out = np.abs(x - MIDDLE)
    over = (out < 3.2) * smoothstep(0, 4, z - np.interp(y, *CROWN))
    bare = np.min([along(np.column_stack([out, y, z]).astype(float), spline(np.array(path, float), steps=5))[1] for path in (HORN, CHEEK_HORN)], 0)
    lips = along(np.column_stack([out, y, z]).astype(float), spline(np.array(LIP, float), steps=5))[1]
    eye = np.sqrt(((out - 26) / 7) ** 2 + ((y + 4) / 8) ** 2 + ((z - 3) / 6) ** 2)
    scales(brush, (1 - over) * smoothstep(5.5, 8, bare) * smoothstep(5, 8, lips) * smoothstep(1.0, 1.3, eye))
    brush.swell(over * .35 * np.sin((y * .77 - z * .64) / 1.25 + .7 * np.sin(z / 7)))
    brush.rough(.12, 5, 3)


def dragon_tones(points):
    """(red, horn, shade): red skin about the eyes and down the snout's sides, a red crest, pale eyes with slit pupils."""
    x, y, z = points.T
    out = np.abs(x - MIDDLE)
    line = np.array((.72, .69))
    along_line, off = (y + 15) * line[0] + (z - 8) * line[1], (z - 8) * line[0] - (y + 15) * line[1]
    blotch = 2.5 * np.sin(y / 4 + z / 6) + 2 * np.sin(z / 3.1 - y / 7) + 2.6 * np.sin(1.15 * y + .6 * z) * np.sin(1.05 * z - .5 * y + x / 3)
    mask = smoothstep(17, 11, np.abs(off + 1) + blotch) * smoothstep(48, 40, np.abs(along_line) + blotch) * smoothstep(7, 13, out + blotch)
    crest = smoothstep(3.6, 3, out) * smoothstep(1, 5, z - np.interp(y, *CROWN))
    horn = np.min([along(np.column_stack([out, y, z]).astype(float), spline(np.array(path, float), steps=5))[1] for path in (HORN, CHEEK_HORN)], 0)
    mask = mask * smoothstep(5, 8, horn)
    eye = np.sqrt(((out - 23.6) / 5.2) ** 2 + ((y + 3.5) / 5.6) ** 2 + ((z - 3) / 5) ** 2)
    pupil = smoothstep(1.12, 1.06, eye) * smoothstep(1.5, .9, np.abs(y + 4)) * smoothstep(27, 27.6, out)
    return np.stack([np.maximum(mask, crest) * smoothstep(1.02, 1.12, eye), 0 * x, np.maximum(.95 * pupil, .55 * smoothstep(5, 2, np.hypot(y + 60, z + 50)) * (out > 8))], 1)


def shield(shell):
    """The trophy's shield: oak planks in a molded rim, a riveted black iron plate on its face."""
    model, whole = Joiner(seed=4, vary=.08), Polygon(SHIELD)
    for left, right in zip(np.linspace(-57, 57, 6), np.linspace(-57, 57, 6)[1:]):
        for ring in parts_of(whole.buffer(-2).intersection(rectangle(left + .25, -200, right - .25, 200))):
            model.lay("oak", shaped, ring, 99.4, 105.6, 1, upright=True)
    ring = np.array(SHIELD)
    for start, end in zip(ring, np.roll(ring, -1, 0)):
        way = (end - start) / np.linalg.norm(end - start)
        inward = 2.6 * np.array((way[1], -way[0]))
        a, b = start + inward + .4 * way, end + inward - .4 * way
        model.board("oak", (a[0], 102, a[1]), (b[0], 102, b[1]), 6.0, 8.0, up=(0, 1, 0), bevel=1.4, stations=2)
    model.box("plate", (-50, 97.2, -66), (50, 99.8, 77), 2, bevel=.8, tile=48.0)
    for low, high, grain in (((-52, 96, 72), (52, 99.6, 78), 0), ((-52, 96, -68), (52, 99.6, -62), 0), ((-52, 96, -62), (-46, 99.6, 72), 2), ((46, 96, -62), (52, 99.6, 72), 2)):
        model.box("plate", low, high, grain, bevel=1.2, tile=48.0, tint=1.15)
    for x in (-41, 41):
        for z in (-56, 66):
            model.add("steel", rivet((x, 97.2, z), (0, -1, 0), 3.4, 12), 1.1)
    return model


def carcass(brush):
    """The pig's body: filled hams and shoulders, a flat snout, an open jaw, legs with cloven feet, a curled tail."""
    y = brush.points[:, 1]
    brush.clay.dist[:] = np.maximum(brush.clay.dist, np.maximum(-20.5 - y, y - 59.5) * brush.size)
    half = brush.fold(0)
    half.ball((9, 44, 0), (7.6, 12, 12), k=5)
    half.ball((9, 8, -1), (6.4, 9, 9), k=5)
    brush.ball((0, 26, 1), (13.6, 26, 13), k=8)
    brush.ball((0, -6, 5), (9, 10, 9), k=6)
    brush.tube([(0, -11, 4), (0, -19, 4.6)], (5.6, 4.7), k=2.5, smooth=False)
    brush.tube([(0, -19.2, 4.6), (0, -20.4, 4.6)], (5.2, 4.9), k=.5, smooth=False)
    half.ball((1.9, -20.6, 5.4), (1.0, 1.4, 1.5), k=.3, carve=True)
    brush.tube([(0, -9, -4), (0, -17, -4.4)], (3.9, 2.4), k=1.5)
    brush.ball((0, -17, -.6), (3.3, 6, 1.7), k=.8, carve=True)
    half.tube([(4.4, -4, 12.6), (8.8, -7, 15.6), (11.4, -9.6, 13.2), (11.6, -11.4, 8.6)], (2.0, 3.0, 2.4, .5), k=1.2)
    half.tube([(6.6, -6.4, 14), (9.8, -8.8, 13.6), (11.4, -10.6, 10)], (.8, 1.3, .4), k=.8, carve=True)
    half.tube([(4.6, -10.2, 9.0), (6.0, -8.4, 9.6), (7.0, -6.4, 8.8)], (.35, .55, .3), k=.4, carve=True)
    half.tube([(4.4, -10.4, 10.2), (6.1, -8.4, 11.0), (7.3, -6.2, 10)], (.7, .9, .5), k=1)
    for path, foot in (((10, 7, -8), (9.4, 3, -14)), (8.8, -1.6, -19.4)), (((11.6, 42, -9), (12.6, 48.5, -14)), (12.6, 48.5, -24.4)):
        half.tube([*path, foot], (4.8, 3.6, 2.3), k=2.5)
        half.tube([(foot[0], foot[1] - 1.2, foot[2] + 2.2), (foot[0], foot[1] - 2.0, foot[2])], (2.5, 2.3), k=.6)
        half.tube([(foot[0], foot[1] - 5, foot[2] + 1.6), (foot[0], foot[1] - 1, foot[2] - .4)], (.5, .5), k=.3, carve=True)
    brush.tube([(0, 57, 8), (2, 60.5, 9.5), (3.4, 59.5, 12), (1, 58, 13), (.2, 60, 11)], (1.5, 1.2, 1.0, .8, .4), k=.8)


def crackling(brush):
    """The roasted skin: crossed score marks on the flanks, creases, and blisters."""
    x, y, z = brush.points.T
    flank = smoothstep(3, 8, np.abs(x)) * smoothstep(1, 7, y) * smoothstep(52, 46, y) * smoothstep(-6, -2, z)
    for slope in (-1, 1):
        cut = np.abs(np.mod((y + slope * 1.1 * z) / 7.5, 1) - .5) * 7.5
        brush.swell(-.75 * flank * smoothstep(1.0, .2, cut) + .25 * flank * smoothstep(2.4, 1.2, cut))
    for spot in (2, 13, 38, 50):
        brush.swell(.35 * np.exp(-((y - spot - .12 * z) / 1.2) ** 2) * smoothstep(12, 4, z))
    brush.rough(.16, 5, 2)
    brush.rough(.07, 1.6, 3)


def roast_tones(points):
    """(iron, fat, shade): golden fat in broad patches, charred feet, ears, snout and belly."""
    x, y, z = points.T
    glaze = .55 * smoothstep(-.2, .7, np.sin(y / 9 + 1.5 * np.sin(z / 7)) * np.sin(x / 6 + z / 8 + 1))
    burnt = np.maximum.reduce([.75 * smoothstep(-14, -22, z), .5 * smoothstep(-14, -19, y), .5 * smoothstep(-5, -13, z), .5 * smoothstep(14, 16, z) * (y < -4)])
    return np.stack([0 * x, glaze, burnt], 1)


def spit(shell):
    """The spit: a square bar forged to a point, forks holding the roast at both ends, a crank with a wooden grip."""
    model, square = Joiner(seed=6), beam(2.3, 2.3, .3) @ (np.array(((1, 1), (-1, 1))) / 2 ** .5)
    path = np.column_stack([np.zeros(24), np.linspace(-119, 150, 24), np.zeros(24)])
    model.add("iron", sweep(path, 1 + .04 * np.sin(np.arange(24) * 2.1), square, (.4, 60.0), up=(0, 0, 1)))
    model.add("iron", sweep(np.array(((0, 149, 0), (0, 153, 0), (0, 156.5, 0))), (1.0, .7, .06), square, (.4, 60.0), up=(0, 0, 1)))
    for y in (-113, -28, 66):
        model.add("iron", lathe((0, y, 0), (0, 1, 0), ((-2.4, 2.4), (-2.2, 4.0), (2.2, 4.0), (2.4, 2.4)), 12, (.5, 40.0)), 1.1)
    for y, way in ((-28, 1), (66, -1)):
        for side in (-1, 1):
            tine = spline(np.array(((side * 1, y, 0), (side * 5.6, y + .5 * way, 1), (side * 6.8, y + 6 * way, 1.4), (side * 6.4, y + 15 * way, 1.2))), steps=4)
            model.add("iron", sweep(tine, np.linspace(1.3, .7, len(tine)), 6, (.4, 40.0)))
    model.board("iron", (-1.6, -119, -2.6), (21.4, -119, 34), 5.0, 5.0, up=(0, 1, 0), bevel=.9, stations=3, tile=48.0)
    pin = ((-5.6, .02), (-5.4, 3.4), (-4, 3.4), (-3.4, 1.4), (16.6, 1.4), (16.8, 2.6), (18, 2.4), (18.4, .02))
    model.add("iron", lathe((19.8, -122, 31.6), (0, -1, 0), pin, 12, (.5, 40.0)))
    model.add("oak", lathe((19.8, -122, 31.6), (0, -1, 0), ((-.4, 1.4), (0, 2.5), (3, 3.1), (8, 3.4), (13, 3.0), (16, 2.5), (16.3, 1.4)), 14, (.6, 40.0)))
    return model


IRON, OAK = Stuff("Metal023", .8, relief=1.8, contrast=.8, gloss=.5, hue=.5), Stuff("Wood067", .9, relief=2.4, contrast=1.0, gloss=.22)
SKINS = {"oak": partial(material, OAK, (82, 42, 27), 2, 512), "plate": partial(material, IRON, (34, 36, 40), 4, 512), "steel": partial(material, IRON, (150, 146, 138), 5, 256),
         "iron": partial(material, IRON, (62, 60, 60), 6, 512)}
METAL = Look(True, glossiness=45, specular=.9, mirror=.35, cube="textures" + chr(92) + "cubemaps" + chr(92) + "shinydull_e.dds")
FITTINGS = Family("trophy", {"tv_head": shield, "pipiggie": spit}, SKINS, {**dict.fromkeys(("plate", "steel", "iron"), METAL), "oak": Look(True, glossiness=26, specular=.4)},
                  reach=14.0, shade=.5, thin=(.4, .8, 1.4, 1.5))
STATUES = {"tv_head": Statue((skull, teeth_and_horns, hide), dragon_tones, rounding=2.4, size=4.5, triangles=12000, texture=2048, paint="dragon", cube=None, glossiness=40.0, specular=.6,
                             fittings=FITTINGS),
           "pipiggie": Statue((carcass, crackling), roast_tones, rounding=1.6, size=8.0, triangles=6000, texture=2048, paint="roast", cube=None, glossiness=60.0, specular=.8,
                              fittings=FITTINGS)}

if __name__ == "__main__":
    run("trophy", STATUES, __doc__)
