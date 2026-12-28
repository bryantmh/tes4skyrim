"""Build King Thassad's broken bronze statue on its lettered base, and its fallen head."""
from functools import lru_cache, partial
from pathlib import Path
import sys

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import map_coordinates

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from cage_sculpt import smoothstep
from joinery import loft, material
from parts import lathe, sweep
from refine import unit
from remodel import Family, Look, Model
from scans import Stuff
from statue import Statue, run

#: The middle of the king's body, of each leg, and of the helm in his hand, from the front.
BODY, LEGS, HELM = -38.0, (-70.0, -6.0), (-110.0, -25.0)
#: The cloak by height: how far back its middle hangs, how far forward its edges come, and half its width.
HEIGHTS = (-165, -90, 0, 60, 100, 160, 205, 240, 262)
BACK = (92, 88, 75, 84, 90, 93, 88, 74, 48)
EDGE = (44, 47, 54, 64, 74, 76, 68, 50, 34)
HALF_WIDE = (122, 121, 116, 109, 104, 97, 86, 68, 50)
HILT, POINT = np.array((60.0, 45, 87)), np.array((170.0, -145, 56))
#: The name on the base: how wide and tall it is drawn, its middle, and its samples per unit.
NAME, NAME_WIDE, NAME_TALL, NAME_MIDDLE, TEXELS = "THASSAD", 132.0, 17.0, (-38.0, -188.4), 8


def ridges(phase, sharp=.6):
    """Rounded folds with narrow valleys, one for every half turn of `phase`, about zero."""
    return np.abs(np.sin(phase)) ** sharp - .65


def hanging(points):
    """(share across the cloak from -1 to 1, depth of its middle layer) at each point's place and height, folds included."""
    x, _, z = points.T
    across = (x - BODY) / np.interp(z, HEIGHTS, HALF_WIDE)
    back, edge = np.interp(z, HEIGHTS, BACK), np.interp(z, HEIGHTS, EDGE)
    wander = 1.3 * np.sin(across * 4.3 + 1) + .5 * np.sin(z / 75 + across * 3) + .25 * np.sin(z / 31)
    pleats = 7.5 * ridges(across * 11.5 + wander) + 2.4 * ridges(across * 27 + 2 * wander, .8)
    sag = z + 34 * (1 - np.clip((x - BODY) / 58, -1, 1) ** 2)
    swags = smoothstep(196, 214, sag) * smoothstep(66, 52, np.abs(x - BODY)) * 5.0 * ridges(sag / 6.2 + .4 * np.sin(x / 17))
    return across, back - (back - edge) * np.clip(np.abs(across), 0, 1) ** 2.6 + pleats * smoothstep(246, 170, z) * smoothstep(1.05, .9, np.abs(across)) + swags


def cloak(points):
    """How surely each point belongs to the cloak (0 to 1)."""
    across, depth = hanging(points)
    return smoothstep(-8, -5, points[:, 1] - depth) * smoothstep(1.1, 1.05, np.abs(across)) * smoothstep(-172, -168, points[:, 2])


def bump(value, middle, wide):
    """A soft ridge about `middle`."""
    return np.exp(-((value - middle) / wide) ** 2)


def drape(brush):
    """The cloak: long uneven pleats that open toward its hem, under a gathered collar hung in swags."""
    across, depth = hanging(brush.points)
    x, y, z = brush.points.T
    hem = -160 + 2.5 * np.sin(across * 9) + 1.5 * np.sin(across * 23)
    thick = 3.0 + 1.0 * bump(z, hem + 3, 3)
    sheet = np.maximum.reduce([np.abs(y - depth) * .72 - thick, (np.abs(across) - 1) * 60, hem - z, z - 262])
    near = np.flatnonzero(sheet < 30)
    brush.clay.blend(near, sheet[near] * .8 * brush.size, 2.5 * brush.size)


def chest(brush):
    """A muscled breastplate under a heavy chain, layered sashes, a belt of ringed bosses and hanging folds."""
    half = brush.fold(BODY)
    half.ball((BODY + 23, -7, 212), (25, 14.5, 22), k=6)
    half.tube([(BODY, -19, 199), (BODY + 18, -18, 192), (BODY + 40, -8, 200)], (1.8, 2.4, 1.8), k=2, carve=True)
    half.tube([(BODY, -17.5, 232), (BODY, -19, 196)], (1.6, 1.4), k=2.5, carve=True)
    x, y, z = brush.points.T
    front = (1 - cloak(brush.points)) * smoothstep(60, 54, np.abs(x - BODY))
    for step in range(15):
        turn = np.radians(-68 + 136 * step / 14)
        half_wide, low = 44 * np.sin(turn), 257 - 26 * np.cos(turn)
        brush.ball((BODY + half_wide, -15.5 + 13 * (1 - np.cos(turn)), low), (3.6, 3.2, 3.2), k=.8, material=.8)
    brush.boss((BODY, -18.5, 224), (0, -1, .1), 7.5, height=1.6, reach=9)
    sash = z + 5 * np.cos((x - BODY) / 26) + 1.5 * np.sin(x / 13)
    brush.swell(front * smoothstep(158, 162, z) * smoothstep(196, 191, z) * 3.6 * ridges(sash / 8.6 * np.pi + 1))
    brush.swell(front * (2.6 * smoothstep(137, 139, z) * smoothstep(161, 159, z) + 1.6 * bump(z, 160, 1.6)))
    rope = np.sin((x - y) / 2.1 + z / 1.6)
    brush.swell(front * bump(z, 138, 3.2) * (3.0 + .9 * rope), .5 * front * bump(z, 138, 3.0))
    for side, depth, wide in ((0, -21.5, 10.5), (-31, -15, 8), (31, -15, 8)):
        brush.boss((BODY + side, depth, 150), (side / 90, -1, 0), wide, height=2.2, reach=12)
    hung = z + 17 * np.abs(np.sin((x - BODY) / 27)) + 3 * np.sin(x / 7)
    brush.swell(front * smoothstep(90, 97, z) * smoothstep(136, 130, z) * 4.2 * ridges(hung / 8.4))


def kilt(brush):
    """Leather flaps with a studded hem, the wrapped knees and the shins."""
    x, y, z = brush.points.T
    front = 1 - cloak(brush.points)
    around = np.arctan2(x - BODY, -(y - 24))
    flap = np.abs(np.mod(around / .30 + .5, 1) - .5)
    band = front * smoothstep(68, 62, np.abs(x - BODY)) * smoothstep(60, 54, y) * smoothstep(41, 45, z) * smoothstep(93, 88, z)
    brush.swell(band * (3.0 * smoothstep(.02, .10, flap) - 2.0 + 1.3 * bump(z, 48, 2.4) + 1.3 * bump(z, 85, 2.4)))
    brush.swell(band * 2.0 * np.sqrt(np.clip(1 - ((np.abs(flap - .28) * 30) ** 2 + (z - 56) ** 2) / 14, 0, 1)), 0 * z)
    low = front * smoothstep(3, -1, z)
    brush.swell(low * smoothstep(-33, -29, z) * 3.4 * ridges(z / 3.1 + .5 * np.sin(x / 5 + y / 9)))
    for middle in LEGS:
        brush.ball((middle, -10, 24), (15, 9, 13), k=8)
        brush.tube([(middle - 2, 0, -48), (middle - 2, 9, -84), (middle - 1, 15, -124)], (4.5, 4, 2.5), k=8)


def boots(brush):
    """The boots: a turned-down cuff in points, creases at the ankle, a strap with a round buckle, a toe cap and a thick sole."""
    half = brush.fold(BODY)
    half.tube([(37, 42, -159), (43, 20, -156), (50, 0, -160), (56, -10, -162)], (12, 12, 12.5, 11), k=6)
    half.ball((58, -11, -164), (17, 14, 10), k=6)
    x, y, z = np.abs(brush.points[:, 0] - BODY), brush.points[:, 1], brush.points[:, 2]
    front = (1 - cloak(brush.points)) * smoothstep(-173, -171, z) * smoothstep(82, 78, x) * smoothstep(66, 62, y)
    around = np.arctan2(x - 33, -(y - 14))
    edge = -47 + 8 * np.abs(np.mod(around / .55, 2) - 1)
    cuff = front * smoothstep(edge - .8, edge + .8, z) * smoothstep(-24, -31, z)
    brush.swell(cuff * (3.8 - .9 * bump(z, edge + 3.4, .8)))
    brush.swell(front * smoothstep(-108, -116, z) * smoothstep(-136, -130, z) * 1.3 * ridges(z / 3.0 + .8 * np.sin(around * 1.5)))
    strap = z + .45 * (y - 16)
    brush.swell(front * (2.2 * smoothstep(-145, -143.8, strap) * smoothstep(-135, -136.2, strap) - .8 * bump(strap, -137.4, .6) - .8 * bump(strap, -142.6, .6)))
    half.boss((42, 13, -139), (0, -1, .45), 6.5, height=1.5, reach=9)
    along = .336 * (x - 37) + .94 * (44 - y)
    beside = .94 * (x - 37) - .336 * (44 - y)
    wide = np.interp(along, (0, 25, 45, 56), (13, 14, 17, 16))
    foot = front * smoothstep(-148, -152, z) * smoothstep(3.5, 1.5, np.hypot(beside, np.maximum(np.maximum(along - 56, -along), 0)) - wide)
    brush.swell(foot * smoothstep(-166, -164.5, z) * (1.3 * smoothstep(41, 42.5, along) - .7 * bump(along, 44.6, .6) - 1.0 * bump(along, 34, 1.3) - .8 * bump(along, 29, 1.2)))
    brush.swell(foot * (2.6 * smoothstep(-165.6, -166.6, z) - 1.0 * bump(z, -164.8, .8)))


def arms(brush):
    """Gathered sleeves over banded forearms, and a fist closed round the sword."""
    x, y, z = brush.points.T
    front = 1 - cloak(brush.points)
    helm = smoothstep(-8, -16, y) * smoothstep(-142, -136, x)
    right = front * smoothstep(-96, -101, x) * smoothstep(118, 126, z) * (1 - helm)
    left = front * smoothstep(20, 26, x) * smoothstep(108, 116, z)
    sleeve = right + left
    brush.swell(sleeve * smoothstep(172, 182, z) * 3.2 * ridges(z / 6.4 + .7 * np.sin(x / 9 + y / 12)))
    for height in (170, 158, 128, 118):
        brush.swell(left * 2.6 * bump(z, height, 2.6), .5 * left * bump(z, height, 2.6))
    for step in range(4):
        spot = HILT + (POINT - HILT) / np.linalg.norm(POINT - HILT) * (2 + 6.2 * step - 12)
        brush.tube([spot + (4, 3, 9), spot + (7, 4, 2), spot + (4, 2, -7), spot + (-4, -2, -8)], (3.6, 4.0, 3.8, 3.0), k=1.4)


def bare_hilt(brush):
    """The place of the sword: the source's flat blade taken off, for the forged one to be set into the fist."""
    way = (POINT - HILT) / np.linalg.norm(POINT - HILT)
    gap = brush.points - HILT
    long = gap @ way
    blade = (long > 14) & (np.linalg.norm(gap - long[:, None] * way, axis=1) < 24) & (brush.points[:, 0] > 66)
    brush.clay.dist[blade] = np.maximum(brush.clay.dist[blade], 6 * brush.size)


def sword(shell):
    """The king's sword, forged on its own: a grooved blade with a ridge either side, a knobbed guard, a bound grip and a pommel."""
    model, length = Model(), np.linalg.norm(POINT - HILT)
    way = (POINT - HILT) / length
    side = unit(np.cross(way, (0, 0, 1)))
    up = np.cross(side, way)
    section = np.array(((0, -1), (.62, -.55), (1, -.28), (.55, 0), (1, .28), (.62, .55), (0, 1), (-.62, .55), (-1, .28), (-.55, 0), (-1, -.28), (-.62, -.55)))
    loops = []
    for share in (0, .03, .2, .4, .6, .8, .92, .97, 1):
        half = 7.8 * (1 - .24 * share) * np.interp(share, (0, .92, 1), (1, 1, .03))
        spot = HILT + way * (18 + share * (length - 18))
        loops.append([spot + 2.3 * (.35 + .65 * half / 7.8) * a * side + half * b * up for a, b in section])
    model.add("bronze", loft(loops, 3, crease=26.0, tile=60.0))
    guard = HILT + 19 * way
    model.add("bronze", sweep(np.array([guard + at * up - .012 * at ** 2 * way for at in np.linspace(-19, 19, 11)]), np.interp(np.arange(11), (0, 5, 10), (2.0, 3.6, 2.0)), 10, (.4, 60.0)), .85)
    for end in (-1, 1):
        model.add("bronze", lathe(guard + 19 * end * up - 4.3 * way, end * up, ((-3, 1.8), (-2, 3.4), (0, 4.0), (2, 3.2), (3.4, 1.2), (3.8, .02)), 12, (.4, 60.0)))
    turns = np.linspace(-18, 17, 60)
    grip = np.array([HILT + at * way for at in turns])
    model.add("bronze", sweep(grip, 3.1 + .35 * np.sin(turns * 1.9), 10, (.4, 60.0)), .6)
    model.add("bronze", lathe(HILT - 17 * way, -way, ((-1, 3), (0, 4.4), (2.6, 6.2), (6, 6.0), (8.6, 4.0), (9.4, 2.0), (10.4, 1.8), (10.8, .02)), 14, (.6, 60.0)))
    return model


def helm(brush):
    """The king's helm held at his side: a crown of points over a brow band, a nose guard between two dark eye holes."""
    x0, y0 = HELM
    half = brush.fold(x0)
    x, y, z = brush.points.T
    near = smoothstep(-2, -6, y) * smoothstep(34, 30, np.abs(x - x0)) * smoothstep(122, 128, z)
    wide = np.interp(z, (126, 150, 185, 200), (24, 26, 25.5, 24.5))
    out = (np.hypot((x - x0) / wide, (y - y0) / 18.5) - 1) * 21
    wall = np.maximum.reduce([np.abs(out + 1.6) - 1.7, 127 - z, z - 200])
    close = np.flatnonzero(wall < 25)
    brush.clay.blend(close, wall[close] * .85 * brush.size, .6 * brush.size, material=.5)
    for turn in np.radians(np.arange(8) * 45 - 90):
        foot = np.array((x0 + 23 * np.cos(turn), y0 + 17 * np.sin(turn), 198))
        brush.tube([foot, foot + (.6 * np.cos(turn), .6 * np.sin(turn), 9), foot + (1.8 * np.cos(turn), 1.8 * np.sin(turn), 19)], (5.0, 3.4, .6), k=1.4, material=.7)
    half.slab((x0 + 11, -45, 168), (7.5, 13, 5.5), rounding=3, k=1.2, carve=True)
    half.slab((x0 + 4, -46, 146), (4.5, 12, 19), rounding=2, k=1.2, carve=True)
    half.tube([(x0, -44, 186), (x0, -48, 168), (x0, -47, 152)], (4.6, 4.2, 2.6), k=1.2, material=.6)
    half.tube([(x0 + 1, -45, 178), (x0 + 12, -42, 180), (x0 + 27, -26, 184)], (3.0, 3.0, 2.4), k=1.4, material=.7)
    half.tube([(x0 + 9, -44, 130), (x0 + 10, -45, 158)], (2.0, 2.0), k=1, material=.5)
    for height in (188, 197):
        brush.swell(near * 2.2 * bump(z, height, 1.9), .8 * near * bump(z, height, 1.9))
    for step in range(5):
        turn = np.radians(-90 + (step - 2) * 42)
        spot = (x0 + 21 * np.cos(turn), y0 + 14 * np.sin(turn), 192.5)
        brush.ball(spot, (3.4, 3.4, 3.4), k=.8, material=1.0)


def pedestal(brush):
    """The base: two moldings about the band that bears the king's name, over rough stone."""
    x, y, z = brush.points.T
    stone = smoothstep(-172, -174, z)
    lift = 3.2 * bump(z, -176.5, 2.6) - 2.2 * bump(z, -181, 1.5) + 3.0 * bump(z, -198.5, 2.4) - 2.4 * bump(z, -203, 1.6)
    brush.swell(stone * lift)
    near = np.flatnonzero((y < -70) & (z < -178) & (z > -199) & (np.abs(x - NAME_MIDDLE[0]) < NAME_WIDE / 2))
    rise = np.zeros(len(x))
    rise[near] = 3.4 * smoothstep(-.2, 1.2, lettering(x[near], z[near]))
    brush.swell(rise, .25 * (rise > 1))
    deep = stone * smoothstep(-203, -212, z) * smoothstep(-268, -250, z)
    brush.rough(1.5 * deep, 38, 4)
    brush.rough(1.0 * deep, 12, 5)
    corners = [(BODY + 131 * np.cos(a), 12 + 131 * np.sin(a), -174.0) for a in np.linspace(0, 2 * np.pi, 9)]
    brush.nicks(corners, 26, 5, 6)


@lru_cache(1)
def drawn():
    """The distance in units inside the letters of the name, on a grid of TEXELS per unit."""
    page = Image.new("L", (int(NAME_WIDE * TEXELS), int(NAME_TALL * TEXELS)))
    size = 8
    while ImageFont.truetype("timesbd.ttf", size + 1).getbbox(NAME, anchor="mm")[2] < .47 * page.width and size < .92 * page.height * 1.45:
        size += 1
    ImageDraw.Draw(page).text((page.width / 2, page.height / 2), NAME, font=ImageFont.truetype("timesbd.ttf", size), fill=255, anchor="mm")
    ink = (np.array(page) > 127).astype(np.uint8)
    return (cv2.distanceTransform(ink, cv2.DIST_L2, 5) - cv2.distanceTransform(1 - ink, cv2.DIST_L2, 5)) / TEXELS


def lettering(x, z):
    """How far places on the base's front lie inside a letter."""
    column = (x - NAME_MIDDLE[0] + NAME_WIDE / 2) * TEXELS
    row = (NAME_MIDDLE[1] + NAME_TALL / 2 - z) * TEXELS
    return map_coordinates(drawn(), (row, column), order=1, mode="nearest")


def ruin(brush):
    """The jagged break at the neck, and a thousand years of wear."""
    z = brush.points[:, 2]
    for spot, size in (((-52, 20, 270), 9), ((-38, 12, 272), 8), ((-24, 24, 271), 9), ((-40, 34, 273), 8)):
        brush.ball(spot, (size, size, .8 * size), k=1.5, carve=True)
    brush.nicks([(-62, 22, 264), (-38, 8, 263), (-14, 22, 264), (-38, 40, 266)], 16, 5, 2)
    brush.nicks([(-150, 80, -158), (-90, 95, -160), (-38, 96, -160), (20, 95, -160), (80, 82, -158)], 9, 5, 3)
    body = smoothstep(-172, -168, z)
    brush.rough(.55 * body, 26, 7)
    brush.rough(.28 * body, 8, 8)


def king_tones(points):
    """(cloth, gold, shade): a dark cloak, sashes and base, gilded helm, belt and sword."""
    x, y, z = points.T
    front = 1 - cloak(points)
    sash = front * smoothstep(156, 160, z) * smoothstep(198, 194, z) * (np.abs(x - BODY) < 58)
    knees = front * smoothstep(-46, -40, z) * smoothstep(1, -2, z)
    dark = np.maximum.reduce([cloak(points), .9 * smoothstep(-172, -174, z), .55 * sash, .6 * knees])
    held = smoothstep(-2, -6, y) * smoothstep(34, 30, np.abs(x - HELM[0])) * smoothstep(122, 128, z)
    hole = held * smoothstep(20, 17, np.abs(x - HELM[0])) * smoothstep(-44, -41, y) * smoothstep(174, 171, z) * (y < -30)
    return np.stack([dark, .75 * held, .9 * hole], 1)


def locks(points):
    """How surely a point of the head belongs to its hair, not its face or neck."""
    x, y, z = points.T
    face = np.interp(z, (-36, -10, 16, 20, 31), (10, 13, 16.5, 11, 9.5))
    return np.maximum(smoothstep(face - .5, face + 1.5, np.abs(x)), smoothstep(-25, -21, y)) * smoothstep(-30, -27, z + .16 * (y + 20))


def king_head(brush):
    """The king's head: a stern face with a long nose, drawn cheeks, a mustache and a pointed beard, framed by heavy hair."""
    half = brush.fold(0)
    brush.ball((0, -17, 5), (17, 14.5, 24), k=5)
    brush.ball((0, -20, -14), (11.5, 11.5, 11), k=6)
    half.ball((11.2, -23.5, 4.6), (6.5, 6.4, 5.4), k=6)
    half.tube([(1.5, -31.6, 16.6), (8, -32, 18.4), (16.5, -27, 16.2)], (2.0, 2.4, 1.3), k=3)
    half.ball((8.9, -32.4, 12.4), (6.0, 5.4, 3.4), k=2.2, carve=True)
    half.ball((8.8, -27.2, 12.2), (4.0, 3.2, 3.0), k=.5)
    half.tube([(4.4, -29.4, 12.0), (8.8, -30.8, 14.3), (13.4, -27.8, 12.2)], (.6, .95, .5), k=.7)
    half.tube([(4.6, -29.2, 11.3), (8.8, -29.9, 9.9), (13.2, -27.6, 11.4)], (.5, .75, .4), k=.7)
    half.ball((8.8, -30.4, 12.2), (1.2, .8, 1.3), k=.2, carve=True)
    half.tube([(0, -31.4, 16), (0, -33.4, 8), (0, -35.8, 1.6)], (1.8, 2.1, 2.8), k=2.4)
    half.ball((2.7, -33.2, .8), (1.9, 2.3, 1.6), k=1.2)
    half.ball((1.4, -34.6, -.9), (.9, 1.5, .7), k=.3, carve=True)
    half.ball((11.4, -29.4, -5.5), (3.4, 2.6, 6.4), k=4, carve=True)
    half.tube([(3.8, -32.2, .2), (7.0, -30.6, -4.0), (9.2, -28, -9)], (.5, .6, .3), k=1.6, carve=True)
    half.tube([(0, -32.2, -9.0), (3.0, -31.8, -8.9), (5.4, -30, -9.8)], (.9, .85, .3), k=.7)
    half.tube([(0, -32.5, -10.1), (3.0, -32, -10.1), (5.6, -30.2, -10.3)], (.40, .40, .2), k=.3, carve=True)
    half.tube([(0, -32.0, -11.6), (2.8, -31.5, -11.4), (4.8, -29.9, -10.9)], (1.2, 1.0, .3), k=.7)
    for low, wide in ((0, 1.25), (1, 1.05), (2, .85)):
        half.tube([(.5, -33.4 + .3 * low, -4.6 - .7 * low), (4, -32.8 + .3 * low, -6.2 - .9 * low), (7.6, -30.2 + .3 * low, -10.6 - .8 * low),
                   (8.9 - .5 * low, -28.8, -16 + 1.2 * low)], (.6 * wide, wide, .9 * wide, .25), k=.5)
    for number, (start, high, end, tip) in enumerate(((0, -14.6, 0, -34), (2.1, -14.8, .5, -32.5), (4.0, -14.2, 1.2, -30), (5.8, -13.4, 2.2, -27), (7.4, -12.4, 3.6, -24))):
        out = -31.6 + .11 * start ** 2
        half.tube([(start, out, high), (.92 * start + .3, out - 1.4 + .2 * number, .6 * high + .4 * tip), (end, out - .7 + .15 * number, tip)], (1.35, 1.55, .3), k=.45)
    x, y, z = brush.points.T
    own, around = locks(brush.points), np.arctan2(x, -(y - 2))
    wave = .35 * np.sin(z / 9 + 3 * around) + .22 * np.sin(z / 4.1 + 7 * around)
    fall = own * smoothstep(33, 24, z + .1 * np.abs(y))
    brush.swell(fall * (1.15 * ridges(around * 8.5 + wave) + .5 * ridges(around * 21 + 2.4 * wave, .8)))
    crown = own * smoothstep(22, 30, z + .1 * np.abs(y))
    brush.swell(crown * (.8 * ridges(np.abs(x) / 2.4 + .3 * np.sin(y / 6)) + .35 * ridges(np.abs(x) / 1.0 + .5 * np.sin(y / 5), .8)))
    brush.nicks([(-12, 8, -33), (0, -14, -34), (14, 6, -33)], 12, 3.2, 3)
    brush.rough(.20, 7, 4)
    brush.rough(.09, 2.2, 5)


def head_tones(points):
    """(cloth, gold, shade): darker hair, paler face, black eyes and a dark neck."""
    x, y, z = points.T
    hair = locks(points)
    eye = np.exp(-((np.abs(x) - 9.4) / 1.4) ** 2 - ((z - 12.2) / 1.4) ** 2) * (y < -29) * (y > -32)
    return np.stack([.45 * hair, .35 * (1 - hair), .8 * eye], 1)


SWORD = Family("thassad", {"thassad": sword}, {"bronze": partial(material, Stuff("Metal022", .7, relief=1.8, contrast=.6, gloss=.45, hue=.3), (92, 56, 32), 3, 512)},
               {"bronze": Look(True, glossiness=40, specular=.8, mirror=.3)}, reach=14.0, shade=.4, thin=.5)
BRONZE = {"paint": "oldbronze", "glossiness": 34.0, "specular": .55}
STATUES = {"thassad": Statue((drape, chest, kilt, boots, arms, bare_hilt, helm, pedestal, ruin), king_tones, rounding=3.5, size=2.4, triangles=20000, texture=4096,
                             reach=90.0, fittings=SWORD, **BRONZE),
           "thashead": Statue((king_head,), head_tones, rounding=2.2, size=8.0, triangles=7000, texture=2048, **BRONZE)}

if __name__ == "__main__":
    run("thassad", STATUES, __doc__)
