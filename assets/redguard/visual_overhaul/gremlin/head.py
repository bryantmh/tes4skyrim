"""The gremlin's head: Redguard's own (GREMA001) in the round, with its long ears, sharp nose, pale eyes and yellow underbite.

Everything is drawn where his skeleton holds it at a person's height, looking to +y with the ground at 0.
See: docs/commentary/assets_redguard_visual_overhaul.md#gremlin
"""
import numpy as np

from cage_sculpt import smoothstep
from grain import cells, crease, hide, mixed, soft, srgb
from remains.build import bare

EYE, SIGHT = np.array((8.1, 8.6, 171.2)), 4.9
#: An ear from its root to its tip, and its half width at even steps between them.
EAR_ROOT, EAR_TIP = np.array((14.2, -5.4, 170.5)), np.array((38.5, -9.5, 205.0))
EAR_WIDE = (5.0, 7.6, 8.4, 7.9, 6.6, 4.9, 3.1, 1.4, .25)
#: Folds of the face, one side: (line, depth, width).
FOLDS = (
    (((1.0, 14.6, 176.0), (1.5, 14.9, 178.6), (1.2, 13.6, 181.2)), .7, .4), (((3.2, 13.8, 178.6), (3.0, 13.2, 180.8), (3.6, 11.6, 183.0)), .45, .32),
    (((0, 12.6, 183.0), (5.5, 11.2, 183.6), (11, 6.8, 182.2), (14.5, 1.5, 179)), .5, .4), (((0, 10.0, 186.0), (5, 8.6, 186.4), (10, 4.4, 185.2)), .38, .35),
    (((3.2, 16.6, 163.6), (7.6, 14.6, 160.4), (12.0, 10.6, 156.0), (13.2, 8.8, 151.0)), .9, .55), (((5.0, 13.6, 164.6), (9.6, 11.6, 162.4), (13.8, 7.2, 159.2)), .45, .4),
    (((12.8, 6.8, 170.4), (15.6, 3.2, 171.6), (17.4, -.6, 173.4)), .42, .3), (((12.8, 6.6, 168.8), (16.0, 2.4, 168.6), (17.8, -1.6, 168.4)), .5, .32),
    (((12.4, 6.8, 167.0), (15.6, 2.8, 165.4), (17.8, -1.4, 163.2)), .42, .3), (((14.4, 6.4, 157.0), (17.0, 1.6, 153.2), (16.8, -1.4, 148.8)), .5, .45),
    (((0, 9.6, 142.4), (5.5, 8.0, 142.8), (10.5, 3.2, 144.4)), .55, .5), (((0, 4.4, 139.6), (5, 2.8, 139.8), (8.6, -1.8, 141.0)), .45, .45),
)
#: Skin: common, pale, flushed, in the folds, spots; then the lips and the inside of an ear.
TAN, PALE, FLUSH = srgb(140, 84, 50), srgb(178, 120, 78), srgb(156, 74, 52)
DEEP, SPOT, LIP, INNER = srgb(66, 30, 20), srgb(84, 46, 30), srgb(112, 56, 46), srgb(158, 82, 64)
#: Eyes: white, veins, iris out and in, pupil. Teeth: yellow, stained; gums and throat.
WHITE, VEIN, RIM, IRIS, PUPIL = srgb(206, 200, 180), srgb(150, 66, 50), srgb(70, 52, 18), srgb(190, 150, 46), srgb(6, 5, 5)
TOOTH, STAIN, GUM, THROAT = srgb(188, 172, 74), srgb(96, 78, 26), srgb(110, 44, 40), srgb(30, 10, 9)


def ear_place(points):
    """(how far along an ear, across it, ahead of its middle, half width there) of points folded to one side."""
    way = (EAR_TIP - EAR_ROOT) / np.linalg.norm(EAR_TIP - EAR_ROOT)
    across = np.cross((0, 1.0, 0), way)
    across /= np.linalg.norm(across)
    off = points - EAR_ROOT
    t = off @ way / np.linalg.norm(EAR_TIP - EAR_ROOT)
    return t, off @ across, off @ np.cross(way, across), np.interp(t, np.linspace(0, 1, len(EAR_WIDE)), EAR_WIDE)


def ears(brush):
    """Long ears cupped forward, thin at their uneven edges and thick where they leave the head."""
    half = brush.fold(0)
    x, y, z = half.points.T
    near = np.flatnonzero((x > 9) & (x < 44) & (z > 158) & (z < 212) & (np.abs(y + 6) < 16))
    if not len(near):
        return
    spots = half.points[near].astype(float)
    t, across, ahead, wide = ear_place(spots)
    wide = wide * (1 + .035 * np.sin(23 * t + 1) + .05 * soft(spots, 5, 31, 2))
    share = across / np.maximum(wide, .2)
    cup = 3.4 * np.clip(share, -1.3, 1.3) ** 2 * smoothstep(1.0, .15, t) - 1.4 * smoothstep(.5, 0, t)
    ridge = .55 * np.exp(-((share - .42) / .12) ** 2) + .4 * np.exp(-((share + .30) / .10) ** 2) - .5 * np.exp(-((share - .05) / .22) ** 2)
    off = ahead - cup - ridge * smoothstep(.75, .3, t) * smoothstep(0, .12, t)
    thick = .75 + 2.4 * smoothstep(.30, -.05, t) + .25 * smoothstep(.7, 1.0, np.abs(share))
    shape = np.hypot(np.maximum(np.abs(across) - wide + thick, 0), off) - thick
    shape = np.maximum(shape, np.maximum(-t - .10, t - 1.0) * 42)
    half.clay.blend(near, (shape * .8 * half.size).astype(np.float32), 2.2 * half.size)


def skull(brush):
    """The bulk of the head: a peaked crown, wide jowls, a short muzzle and a wattled neck."""
    bare(brush)
    half = brush.fold(0)
    brush.ball((0, -6.0, 167), (17.0, 16.8, 17.5), k=1)
    brush.ball((0, -4.4, 182), (8.6, 9.6, 8.8), k=9)
    brush.ball((0, -2.5, 153.5), (16.2, 14.0, 10.8), k=6)
    half.ball((11.0, 3.0, 153.8), (7.6, 8.8, 7.6), k=4)
    brush.ball((0, 7.6, 154.0), (10.6, 7.0, 8.6), k=5)
    brush.tube(((0, -3.6, 148), (0, -3.6, 138), (0, -3.6, 127)), (8.4, 5.6, 6.2), k=4)
    half.tube(((2.2, 1.6, 146), (1.6, 1.9, 139), (2.4, 1.6, 131)), (1.3, .8, 1.0), k=1.6)


def opening(half):
    """How far inside the opening between his lids each place of one side lies, seen from the front."""
    across, up = ((half[:, 0] - EYE[0]) / SIGHT, (half[:, 2] - EYE[2]) / SIGHT)
    lens = np.clip(1 - (across / .98) ** 2, 0, 1)
    return SIGHT * np.minimum(.56 * lens ** .55 + .10 * across - up, up + .60 * lens ** .7 - .06 * across)


def eyes(brush):
    """Great pale eyes that bulge between heavy wrinkled lids under a worried brow."""
    half = brush.fold(0)
    brush.ball((0, 1.2, 169), (15.2, 12.6, 13.0), k=3)
    half.tube(((1.6, 13.6, 177.2), (5.6, 13.2, 179.4), (10.4, 10.4, 179.6), (14.4, 6.2, 176.8)), (1.4, 1.9, 1.8, 1.0), k=3.2)
    half.ball((13.4, 5.6, 162.8), (4.4, 5.0, 3.6), k=3.5)
    half.ball(EYE, SIGHT, k=.10, material=1.0)
    spots = half.points.astype(float)
    near = np.flatnonzero(np.linalg.norm(spots - EYE, axis=1) < 2.2 * SIGHT)
    if not len(near):
        return
    off, inside = np.linalg.norm(spots[near] - EYE, axis=1), opening(spots[near])
    rim = .45 * np.exp(-((inside + .7) / .55) ** 2) - .30 * np.exp(-((inside + 2.3) / .40) ** 2)
    lids = np.maximum(off - SIGHT - .75 - rim, inside * .8)
    half.clay.blend(near, (lids * .9 * half.size).astype(np.float32), .25 * half.size, material=0.0)


def nose(brush):
    """A thin bridge that drops to a sharp, drooping tip over flared nostrils."""
    half = brush.fold(0)
    brush.tube(((0, 12.6, 177), (0, 14.6, 171.4), (0, 18.6, 167.2), (0, 22.8, 163.4), (0, 24.6, 160.4)), (1.8, 2.1, 2.6, 2.4, 1.0), k=2.6)
    half.ball((2.5, 17.6, 162.6), (2.4, 3.3, 2.1), k=1.4)
    half.ball((1.7, 19.0, 160.6), (1.0, 1.9, .95), k=.6, carve=True)


def mouth(brush):
    """A wide slack mouth: the upper lip drawn back, the lower jaw thrust out under its teeth."""
    half = brush.fold(0)
    x, y, z = half.points.T
    line = 154.6 - .016 * x ** 2 - .4 * np.cos(x / 2.6)
    gap = np.abs(z - line) - 1.9 * np.clip(1 - (x / 11.4) ** 2, 0, 1) ** .6
    half.cut(-np.maximum(np.maximum(gap, 5.0 - y), x - 11.4), k=.6)
    half.tube(((0, 14.9, 157.4), (4.6, 14.1, 157.5), (8.8, 11.4, 156.4), (12.2, 7.4, 153.6)), (1.25, 1.45, 1.4, .9), k=1.1)
    half.tube(((0, 16.2, 150.7), (4.8, 15.3, 150.9), (9.0, 12.1, 151.6), (12.4, 7.6, 153.0)), (1.6, 1.75, 1.65, .9), k=1.3)
    brush.ball((0, 12.6, 147.0), (7.0, 4.8, 3.8), k=2.6)
    half.tube(((0, 14.6, 148.4), (4, 13.7, 148.6), (7.4, 11.2, 149.6)), (.5, .5, .5), k=.8, carve=True)


def teeth(brush):
    """Gums with crooked yellow teeth: a full row standing up from the jaw, a few short ones hanging above."""
    bare(brush)
    half = brush.fold(0)
    along = np.linspace(0, 10, 7)
    low = np.column_stack([along, 14.6 - .052 * along ** 2, 151.4 + .010 * along ** 2])
    half.tube(low, np.full(7, 1.15), k=.4, material=0.0)
    half.tube(low + (0, -1.9, 6.0), np.full(7, 1.15), k=.4, material=0.0)
    for x, high, wide, lean in ((1.05, 3.1, .92, .1), (3.15, 3.5, .95, -.15), (5.3, 5.3, 1.05, .35), (7.3, 3.2, .85, .1), (8.9, 2.5, .72, .2)):
        root = np.array((x, 14.8 - .052 * x * x, 151.4 + .010 * x * x))
        half.tube((root, root + (.4 * lean, .25, .55 * high), root + (lean, -.15, high)), (wide, .88 * wide, .24 * wide), k=.12, material=1.0)
    for x, long, wide in ((1.3, 1.9, .8), (4.0, 2.5, .8), (6.6, 1.7, .7)):
        root = np.array((x, 12.7 - .052 * x * x, 157.4 + .010 * x * x))
        half.tube((root, root + (0, .2, -.5 * long), root + (.1, 0, -long)), (wide, .85 * wide, .25 * wide), k=.12, material=1.0)


def bending(spots):
    """Places with their sides folded together and a little unevenness, for lines drawn on one side."""
    half = np.column_stack([np.abs(spots[:, 0]), spots[:, 1:]]).astype(float)
    return half + .30 * np.column_stack([soft(spots, 5, 21 + k, 2) for k in range(3)])


def folded(brush):
    """The folds of his face, warts, veins on his ears and leathery skin."""
    near = np.flatnonzero((np.abs(brush.clay.dist) < 2.6 * brush.size) & (brush.points[:, 2] > 126))
    if not len(near):
        return
    spots = brush.points[near].astype(float)
    on_ear = smoothstep(17, 21, np.abs(spots[:, 0])) * (spots[:, 2] > 166)
    lift = sum(crease(bending(spots), line, deep, wide) for line, deep, wide in FOLDS) * (1 - on_ear)
    lift += .16 * hide(spots, 1.35, 41) * (1 - .6 * on_ear) + .045 * soft(spots, .45, 9, 2) + .22 * soft(spots, 3.2, 42, 3) * (1 - on_ear)
    warts, _ = cells(spots, 4.6, 43)
    lift += .75 * smoothstep(.24, .05, warts) * smoothstep(.15, .5, soft(spots, 13, 44, 2)) * (1 - on_ear)
    t, across, _, wide = ear_place(np.column_stack([np.abs(spots[:, 0]), spots[:, 1:]]))
    vein = np.abs(np.sin(9 * across / np.maximum(wide, .6) + 2.2 * soft(spots, 6, 45, 2) + 5 * t))
    lift += .20 * on_ear * smoothstep(.22, .04, vein)
    brush.clay.dist[near] -= (lift * (brush.clay.material[near] < .5) * brush.size).astype(np.float32)


def eye_paint(points):
    """(red, green, blue, gloss) of the eyes: a veined white, a thin amber iris and a wide pupil, looking ahead."""
    half = np.column_stack([np.abs(points[:, 0]), points[:, 1:]]).astype(float)
    way = half - EYE
    way /= np.maximum(np.linalg.norm(way, axis=1, keepdims=True), 1e-6)
    sight = np.array((.03, .995, -.06))
    off = np.degrees(np.arccos(np.clip(way @ (sight / np.linalg.norm(sight)), -1, 1)))
    turn = np.arctan2(way[:, 2] + .06, way[:, 0] - .03)
    rays = .5 + .5 * np.sin(31 * turn + 3 * np.sin(7 * turn))
    veins = smoothstep(.16, .02, np.abs(np.sin(6 * turn + 1.6 * soft(points, 1.6, 51, 3)))) * smoothstep(34, 62, off)
    color = mixed(mixed(WHITE, VEIN, .7 * veins), VEIN, .55 * smoothstep(50, 78, off))
    iris = mixed(IRIS, RIM, np.maximum(.55 * rays * smoothstep(12, 24, off), smoothstep(23, 29, off)))
    color = mixed(color, iris, smoothstep(31, 28.5, off))
    return np.column_stack([mixed(color, PUPIL, smoothstep(14.5, 12.5, off)), np.full(len(points), .97)])


def ear_paint(half, color):
    """`color` with the ears' flushed insides and darker edges and tips."""
    t, across, ahead, broad = ear_place(half)
    on_ear = smoothstep(16, 20, half[:, 0]) * (half[:, 2] > 164)
    share = np.abs(across) / np.maximum(broad, .3)
    color = mixed(color, INNER, on_ear * smoothstep(.95, .5, share) * smoothstep(-1.6, .6, ahead - 3.0 * share ** 2) * .85)
    return mixed(color, DEEP, on_ear * (.55 * smoothstep(.86, 1.02, share) + .5 * smoothstep(.80, 1.0, t)))


def paint(points, material):
    """(red, green, blue, gloss) of his skin and eyes."""
    small, wide = soft(points, 1.4, 52, 3, .6), soft(points, 7.5, 53, 4, .6)
    half = np.column_stack([np.abs(points[:, 0]), points[:, 1:]]).astype(float)
    x, y, z = half.T
    color = mixed(TAN, PALE, .30 + .75 * soft(points, 12, 54, 3) + .45 * smoothstep(8, 18, y) * smoothstep(166, 158, z))
    color = mixed(color, FLUSH, .75 * np.maximum(smoothstep(.05, .8, wide), .8 * smoothstep(17, 23, y) * (z > 157) * (z < 168)))
    folds = sum(np.clip(-crease(bending(points), line, deep, line_wide) / deep, 0, 1) for line, deep, line_wide in FOLDS)
    color = mixed(color, DEEP, np.clip(folds, 0, 1) * .75)
    spots, _ = cells(points, 2.8, 55)
    color = ear_paint(half, mixed(color, SPOT, .7 * smoothstep(.30, .12, spots) * smoothstep(0, .5, soft(points, 10, 56, 2))))
    gap = np.abs(z - (154.4 - .016 * x ** 2))
    lips = smoothstep(2.3, 1.2, gap - 1.6) * smoothstep(5, 8, y) * smoothstep(13.2, 11.0, x)
    color = mixed(color, LIP, .8 * lips)
    color = mixed(color, THROAT, (gap < 2.2) * (x < 11) * smoothstep(13.4, 11.0, y + .052 * x * x) * (y > 2))
    color = mixed(color, DEEP, .8 * smoothstep(2.0, 1.0, np.linalg.norm(half - (1.7, 19.0, 160.6), axis=1)))
    color = mixed(color, DEEP, .5 * smoothstep(8.2, 5.4, np.linalg.norm(half - EYE, axis=1)))
    color = color * (1 + .18 * small + .10 * hide(points, 1.35, 41))[:, None]
    skin = np.column_stack([color, .34 + .10 * small + .22 * lips + .12 * smoothstep(16, 22, y)])
    return np.where((material > .5)[:, None], eye_paint(points), skin)


def teeth_paint(points, material):
    """(red, green, blue, gloss) of the yellow teeth, browner at the root, and the wet gums."""
    small, wide = soft(points, .9, 57, 3, .6), soft(points, 3.0, 58, 3, .6)
    root = np.minimum(np.abs(points[:, 2] - 151.8), np.abs(points[:, 2] - 157.2))
    ivory = mixed(TOOTH, STAIN, .85 * smoothstep(2.0, .3, root + .5 * small) + .35 * np.clip(wide, 0, 1)) * (1 + .12 * small)[:, None]
    gums = mixed(GUM, THROAT, .35 + .5 * wide) * (1 + .2 * small)[:, None]
    tooth = smoothstep(.45, .6, material)
    return np.column_stack([mixed(gums, ivory, tooth), .74 - .10 * tooth + .08 * small])
