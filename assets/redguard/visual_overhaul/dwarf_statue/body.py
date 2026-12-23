"""The dwarven armor's body: cuirass, belt, cuisses, knee shields, greaves and sabatons, where the source paints them.

Units are the source's own: the figure faces -y, its middle is x=1.5 and it stands from z=-186 to z=201.
"""
import numpy as np

from cage_sculpt import smoothstep

GILT, MIDDLE = 1.0, 1.5
CHEST_LINES = [
    [(-12, 137), (-8, 126), (2, 121), (11, 126), (16, 137)],
    [(41, 131), (30, 122), (20, 112), (10, 100)],
    [(-33, 94), (-25, 89), (-14, 87), (-5, 89)],
    [(-18, 73), (-8, 77), (0, 83), (3, 88)],
    [(-30, 57), (-24, 64), (-17, 70), (-6, 73), (7, 73), (15, 69), (23, 63), (29, 57)],
    [(-37, 119), (-28, 118), (-19, 121), (-12, 128)],
    [(10, 100), (22, 90), (35, 88)],
    [(-33, 112), (-24, 114), (-13, 110), (-8, 101), (-12, 92), (-20, 88)], [(-31, 101), (-24, 104), (-17, 101), (-17, 95), (-23, 93)],
    [(35, 119), (36, 108), (34, 97), (27, 92)], [(-10, 119), (-4, 111), (3, 108), (10, 110)],
]
CHEST_RINGS = [(25, 106, 5.5), (20, 76, 9.5)]
RIBS = [[(-34, 84 - 6 * i), (-26, 81.5 - 6 * i), (-19, 78 - 6 * i)] for i in range(4)]
SIDE_LINES = [[(-14, z), (4, z - 1), (24, z)] for z in (90, 82, 76, 70, 64, 58)]
THIGHS = [
    [(-33, 8), (-24, 2), (-17, -8), (-14, -20)], [(-33, -12), (-24, -18), (-17, -28)],
    [(-33, -47), (-24, -52), (-15, -56)],
    [(36, -36), (28, -40), (20, -38), (17, -30)], [(36, -52), (27, -54), (18, -58)],
    [(-33, 21), (-26, 13), (-17, 10), (-9, 15)], [(36, 8), (30, 14), (22, 22)], [(36, -22), (27, -27), (18, -20)],
]


def facing(brush, middle_y=0.0, front=True):
    """0..1 per point: how surely it lies on the front (or back) of the figure rather than its flank."""
    depth = brush.points[:, 1] - middle_y
    return smoothstep(2, 8, -depth if front else depth)


def within(values, low, high, soft=2.0):
    """1 between `low` and `high`, falling off over `soft` units inside each end."""
    return smoothstep(low, low + soft, values) * smoothstep(high, high - soft, values)


def plate_chest(brush):
    """The cuirass: round pectoral plates, the strap across them, ribs, the belly arch, and the same on its back."""
    x, y, z = brush.points.T
    trunk = within(z, 54, 138) * (np.abs(x - MIDDLE) < 42)
    for front in (True, False):
        face = trunk * facing(brush, 2 if front else 8, front)
        brush.engrave(face, [0, 2], CHEST_LINES + RIBS, CHEST_RINGS, high=1.8, soft=1.5)
    flank = trunk * smoothstep(26, 30, np.abs(x - MIDDLE)) * within(y, -15, 27)
    brush.engrave(flank, [1, 2], SIDE_LINES, [(8, 106, 17), (8, 106, 10)], high=1.6, soft=1.3)
    for side in (-1, 1):
        brush.boss((MIDDLE + side * 36, 8, 106), (side, 0, 0), 9.0, 1.2)
    brush.boss((25, -28, 106), (0, -1, 0), 4.8, 1.2)
    brush.boss((20, -30, 76), (0, -1, 0), 8.5, 1.5)
    brush.ball((3, -30.5, 93), (4.6, 2.6, 5.4), k=.6, material=GILT)
    brush.ball((3, -31.5, 93), (2.6, 2.6, 3.2), k=.4)


def fit_gorget(brush):
    """The collar's stacked rings and the wide blades that stand out over the shoulders."""
    for z, wide, deep in ((133, 15, 13), (136.5, 13.5, 12), (140, 12.5, 11)):
        ring = [(MIDDLE + wide * np.cos(a), 1 + deep * np.sin(a), z - 3 * (np.sin(a) < -.4))
                for a in np.linspace(0, 2 * np.pi, 12, endpoint=False)]
        brush.tube(ring, 1.5, k=.8, closed=True, material=GILT if wide == 15 else None)
    half = brush.fold(MIDDLE)
    half.tube([(24, 3, 138.5), (40, 2, 143), (56, 1.5, 143.2), (71.5, 1, 141.6)], (2.2, 2.8, 2, .7), k=1.6, material=GILT)
    x, y, z = half.points.T
    blade = within(x, 34, 72) * within(z, 126, 150)
    half.swell(blade * .55 * (np.abs(np.sin((y + .12 * x) * .85)) ** .7 - .5))
    half.tube([(37, -13, 134.5), (38, -4, 146), (38, 9, 146), (37, 18, 141)], 1.3, k=.8, material=GILT)


def hang_belt(brush):
    """The narrow waist: a laced underlayer, the coiled pipe across it, the belt and its round clasp."""
    x, _, z = brush.points.T
    brush.swell(within(z, 31, 55) * .9 * (np.abs(np.sin(z * .62 + .02 * x ** 2)) ** .8 - .5))
    brush.tube([(-12, -20, 67), (-5, -28, 68.5), (0, -27.5, 61), (3, -25, 52), (7, -23, 43), (10, -22, 35)],
               (2.4, 3.6, 4.2, 4.2, 3.8, 3), k=1.0)
    for x, y, z in ((-1.5, -28, 64), (2, -26, 55), (5.5, -24, 46.5), (8.5, -23, 38.5)):
        brush.tube([(x - 4.4, y + 1.5, z - 1), (x, y - 3.4, z), (x + 4.4, y + 1.5, z + 1)], 1.0, k=.4, material=GILT)
    belt = within(z_of(brush), 23.5, 31.5, 1.2)
    edge = np.exp(-((np.abs(z_of(brush) - 27.5) - 3) / .8) ** 2)
    brush.swell(1.5 * belt + .9 * edge, .9 * edge)
    brush.boss((11, -21, 21), (0, -1, 0), 9.5, 2.0)
    brush.ball((11, -23.5, 21), (3.6, 2.4, 3.6), k=.6, material=GILT)


def z_of(brush):
    """The height of every point."""
    return brush.points[:, 2]


def wrap_thighs(brush):
    """Cuisses in overlapping plates, the strap slung over the left hip and the mail hanging between the legs."""
    x, y, z = brush.points.T
    legs = within(z, -62, 22) * smoothstep(12, 15, np.abs(x - MIDDLE))
    for front in (True, False):
        brush.engrave(legs * facing(brush, -2, front), [0, 2], THIGHS, [(-26, -36, 5)], high=1.5, soft=1.3)
    side = legs * smoothstep(27, 30, np.abs(x - MIDDLE)) * within(y, -16, 18)
    brush.engrave(side, [1, 2], [[(-20, 6 - 13 * i), (0, 1 - 13 * i), (18, 5 - 13 * i)] for i in range(5)],
                  high=1.5, soft=1.3)
    brush.boss((-26, -21, -36), (0, -1, 0), 5.0, 1.2)
    for shift in (0, 5.4):
        brush.tube([(14, -22, 16 - shift), (24, -23, 6 - shift), (33, -18, -8 - shift), (35, -6, -15 - shift), (34, 6, -19 - shift)], 1.9, k=.7,
                   material=GILT if shift else None)
    brush.slab((MIDDLE + 1, -20.5, -24), (11.5, 2.4, 33), rounding=1.2, k=1.0)
    x, y, z = brush.points.T
    row = np.floor((z + 60) / 4.2)
    scale = np.hypot((np.mod(x / 4.2 + .5 * np.mod(row, 2), 1) - .5) * 2, np.mod((z + 60) / 4.2, 1) * 1.15)
    mail = within(x, -9.5, 13.5, 1) * within(z, -56.5, 7, 1) * smoothstep(-15, -18, y)
    brush.swell(mail * .8 * (np.sqrt(np.clip(1.25 - scale, 0, 1)) - .5))
    brush.tube([(-9.5, -22.5, 8), (-9.6, -22.8, -30), (-9, -22.5, -56.5), (2.5, -23, -58), (14, -22.5, -56.5),
                (14.6, -22.8, -30), (14.5, -22.5, 8)], 1.2, k=.5, smooth=False, material=GILT)


def raise_knees(brush):
    """The knee shields sweeping up to a point, each with its rod, two eyes and heavy rim."""
    for side in (-1, 1):
        x = MIDDLE + side * 25.5
        rim = [(x + dx, y, z) for dx, y, z in ((-12.5, -12, -69), (-13.5, -11, -84), (-10.5, -10, -96), (0, -12.5, -101),
                                               (10.5, -10, -96), (13.5, -11, -84), (12.5, -12, -69))]
        brush.tube(rim, 1.7, k=.8, material=GILT)
        brush.tube([(x + .5, -41.5, -59), (x, -33, -72), (x, -24, -84), (x, -15, -98)], (1, 1.9, 2.2, 1.4), k=1.0, material=GILT)
        for eye in (-1, 1):
            brush.ball((x + eye * 6.3, -21, -84), (2.6, 3.4, 5.4), k=.8)
            brush.tube([(x + eye * 11.5, -15, -70), (x + eye * 8, -26, -66), (x + eye * 2, -40, -59.5)], 1.2, k=.8,
                       material=GILT)


def dress_shins(brush):
    """Greaves: a jewel and a piston down each shin, side plates, a round boss and ankle rings."""
    x, y, z = brush.points.T
    for side in (-1, 1):
        middle = MIDDLE + side * np.interp(-z, (100, 115, 140, 158, 170), (26, 28, 30.5, 30, 30))
        leg = within(z, -168, -100) * (np.abs(x - middle) < 17)
        folds = [[(dx * side + MIDDLE + side * 28, z) for dx, z in line] for line in (
            [(-12, -103), (-7, -118), (-6, -136), (-3, -150)], [(12, -103), (9, -120), (8, -138), (6, -152)],
            [(-13, -122), (-6, -128), (0, -125), (7, -128), (13, -122)])]
        brush.engrave(leg, [0, 2], folds, high=1.3, soft=1.2)
        at = MIDDLE + side * 28
        brush.boss((at, -8.5, -113), (0, -1, .15), 4.6, 1.2)
        brush.ball((at, -9.8, -113), (2.4, 2.2, 3.2), k=.4, material=GILT)
        brush.tube([(at + side, -7, -124), (at + 2 * side, -1.6, -148)], 2.0, k=.6, smooth=False)
        for t in (0, .5, 1):
            brush.ball((at + side * (1 + t), -7 + 5.2 * t, -124.6 - 23 * t), (3, 2.7, 1.5), k=.4, material=GILT)
        brush.boss((at + 1.5 * side, .5, -156), (0, -1, .1), 4.8, 1.2)
    ankle = np.exp(-((np.abs(z + 165) - 2.4) / 1.0) ** 2)
    brush.swell(1.1 * ankle, .8 * ankle)


def shoe_feet(brush):
    """Sabatons: overlapping plates down to the toe and a sole line."""
    x, y, z = brush.points.T
    step = np.mod((-y + 14) / 5.2, 1)
    foot = within(z, -183.5, -169, 1.5) * smoothstep(8, 4, y)
    brush.swell(foot * 1.0 * ((.3 + .7 * step) * smoothstep(1, .84, step) - .4))
    sole = np.exp(-((z + 183.5) / 1.5) ** 4)
    brush.swell(1.0 * sole, .8 * sole)
    brush.cut(-186 - z)


STROKES = (plate_chest, fit_gorget, hang_belt, wrap_thighs, raise_knees, dress_shins, shoe_feet)
