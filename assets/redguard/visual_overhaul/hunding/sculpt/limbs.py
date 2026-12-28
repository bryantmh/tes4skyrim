"""Armor plates, straps and hands along the source cage's limb center lines."""
import numpy as np

from cage_sculpt import along, bands, lames, smoothstep

GILT = 1.0
RIGHT_ARM = [(-314, 70, 48), (-314, -30, 50), (-312, -112, 58), (-311, -285, 92), (-316, -385, 150), (-313, -571, 351)]
LEFT_ARM = [(60, -52, 60), (165, -64, 10), (183, -70, -60), (243, -80, -279), (288, -93, -530), (292, -95, -600)]
LEG = [(-165, -50, -390), (-197, -300, -470), (-197, -440, -535), (-197, -428, -640), (-197, -410, -990)]


def limb(clay, low, high, path, reach):
    """(indices, points, arc length, 0..1 skin weight) of the clay around one limb inside a box."""
    near = clay.near(np.array(low, float), np.array(high, float), 0)
    p = clay.points[near]
    s, gap = along(p.astype(float), np.array(path, float))
    return near, p, s, smoothstep(reach, reach * .8, gap)


def swell(s, at, wide, high):
    """A muscle bulge along a limb."""
    return high * np.exp(-((s - at) / wide) ** 2)


def gild(clay, near, amount):
    """Tint the clay at `near` toward gilt."""
    clay.material[near] = np.maximum(clay.material[near], amount)


def plate_right_arm(clay):
    """Layered pauldron, rerebrace, winged elbow cop and a fluted vambrace with a flared cuff."""
    near, p, s, skin = limb(clay, (-460, -720, -80), (-235, 110, 430), RIGHT_ARM, 140)
    if len(near):
        skin = skin * smoothstep(-238, -262, p[:, 0])
        turn = np.arctan2(p[:, 0] + 314, p[:, 2] - np.interp(s, (0, 356, 650), (48, 92, 351)))
        flute = np.abs(np.cos(turn * 5)) ** 3 * smoothstep(425, 450, s) * smoothstep(610, 590, s)
        straps = bands(s, [(212, 8, 5), (330, 7, 5), (432, 7, 5), (612, 9, 8), (636, 7, 5)])
        height = lames(s, -20, 54, 4, 10) + straps + 5 * flute + swell(s, 270, 38, 7) + swell(s, 490, 45, 5)
        clay.dist[near] -= skin * height
        gild(clay, near, skin * bands(s, [(212, 7, .8), (330, 6, .8), (432, 6, .8), (612, 8, .9)]))
    for side in (-1, 1):
        clay.ball((-314 + side * 54, -384, 128), (12, 40, 40), k=5)
        clay.ball((-314 + side * 64, -384, 128), (8, 17, 17), k=2, material=GILT)
    clay.ball((-314, -404, 98), (46, 34, 34), k=12)


def close_right_hand(clay):
    """The gauntlet gripping the sword: four curled fingers, thumb, knuckle plate."""
    c = clay.local((-314, -655, 392), [(1, 0, 0), (0, -.9598, -.2807), (0, -.2807, .9598)])
    c.ball((-10, -34, 0), (32, 30, 46), k=10)
    c.tube([(1, -96, -110), (0, -68, -62), (-6, -32, -4)], (37, 32, 28), k=16)
    for at, size in ((-37, 11), (-12.5, 12.6), (12.5, 13), (37, 12)):
        c.tube([(-34, -26, at), (-36, 6, at), (-16, 27, at), (12, 26, at), (26, 8, at), (20, -8, at)],
               (size, size + 1, size, size * .94, size * .88, size * .8), k=2.2, smooth=False)
        c.ball((-38, 5, at), (8, 11, 10), k=2.5)
        c.ball((-14, 34, at), (10, 6, 9), k=2.5)
    c.tube([(6, -40, 26), (30, -24, 34), (36, 4, 32), (22, 26, 28)], (13, 13, 12, 9), k=3)


def plate_left_arm(clay):
    """Layered pauldron over the robe, rerebrace, elbow cop and vambrace down to the shield."""
    near, p, s, skin = limb(clay, (96, -200, -612), (322, 60, 110), LEFT_ARM, 115)
    if len(near):
        skin = skin * smoothstep(98, 130, p[:, 0])
        turn = np.arctan2(p[:, 1] + 80, p[:, 0] - np.interp(p[:, 2], (-600, -279, -60), (292, 243, 183)))
        flute = np.abs(np.cos(turn * 4)) ** 3 * smoothstep(450, 470, s) * smoothstep(630, 610, s)
        straps = bands(s, [(262, 7, 5), (374, 7, 5), (448, 7, 5), (636, 9, 7)])
        height = lames(s, 62, 60, 3, 10) + straps + 5 * flute + swell(s, 318, 36, 6) + swell(s, 510, 45, 5)
        clay.dist[near] -= skin * height
        gild(clay, near, skin * bands(s, [(262, 6, .8), (374, 6, .8), (448, 6, .8), (636, 8, .9)]))
    clay.ball((236, -46, -284), (42, 26, 38), k=10)
    clay.ball((238, -24, -284), (17, 9, 17), k=2, material=GILT)


def close_left_hand(clay):
    """The left fist closed on the shield's inner grip."""
    clay.ball((284, -94, -566), (24, 42, 34), k=10)
    clay.ball((288, -94, -588), (20, 40, 18), k=6)
    for y, size in ((-127, 10), (-105, 11), (-83, 11), (-62, 9.5)):
        clay.tube([(268, y, -560), (270, y, -588), (286, y, -603), (304, y, -598), (312, y, -582)],
                  (size, size + 1, size, size * .9, size * .8), k=2)
    clay.tube([(284, -136, -545), (300, -138, -566), (308, -118, -570)], (11, 11, 8), k=3)


def plate_leg(clay):
    """Cuisse straps, knee cop with side wings, the flared greave lip and calf strap."""
    near, _, s, skin = limb(clay, (-290, -560, -985), (-100, -60, -260), LEG, 128)
    if len(near):
        straps = bands(s, [(150, 9, 5), (228, 7, 5), (846, 9, 6), (868, 7, 5)])
        clay.dist[near] -= skin * (lames(s, 235, 36, 4, 8) + straps)
        gild(clay, near, skin * bands(s, [(150, 8, .8), (228, 6, .8), (846, 8, .9)]))
    c = clay.fold(-197)
    c.ball((0, -486, -520), (56, 46, 40), k=12)
    c.tube([(66, -400, -560), (64, -470, -526), (48, -514, -512), (0, -524, -506)], (6, 7, 8, 9), k=4, material=GILT)
    c.ball((62, -440, -508), (12, 44, 40), k=6)
    c.ball((72, -440, -508), (8, 18, 18), k=2, material=GILT)
    c.tube([(0, -520, -516), (0, -511, -580), (0, -488, -700)], (9, 7, 1), k=8)


def shoe_foot(clay):
    """The sabaton: overlapping toe plates and a sole line."""
    near = clay.near(np.array((-285., -680, -1085)), np.array((-110., -345, -960)), 0)
    y, z = clay.points[near, 1], clay.points[near, 2]
    clay.dist[near] -= smoothstep(-1066, -1050, z) * lames(-y + .35 * (z + 1000), 460, 34, 5, 7)
    c = clay.fold(-197)
    c.ball((0, -622, -1052), (60, 44, 27), k=22)
    sole = [(0, -668, -1068), (44, -650, -1068), (62, -600, -1068), (62, -480, -1068), (60, -366, -1068)]
    c.tube(sole, 8, k=3, material=GILT)
