"""The dwarven armor's head: a tusked mask under a fluted helmet, with winged ears, a pipe horn and one long side horn."""
import numpy as np

from cage_sculpt import smoothstep

GILT, MIDDLE = 1.0, 2.5


def mask_face(brush):
    """The mask's brow, lidded eyes, cheeks, broad nose and mustache."""
    c = brush.fold(MIDDLE)
    c.ball((9, -19.5, 157), (6, 4.5, 6), k=2)
    c.ball((6.6, -24.5, 165.6), (4.6, 3.6, 3.0), k=1.2, carve=True)
    c.ball((6.6, -20.8, 165.4), (2.9, 2.6, 2.3), k=.4)
    c.tube([(2.6, -22.8, 165), (6.6, -23.9, 167.4), (11, -21, 166)], (.6, .8, .5), k=.4)
    c.tube([(2.6, -22.8, 165), (6.6, -23.6, 163.4), (11, -21, 166)], (.5, .6, .4), k=.4)
    c.tube([(0, -24.5, 170), (5, -25.3, 169.5), (11, -22.5, 172.5), (16.5, -14, 178)], (2, 2, 1.8, 1), k=.9, material=GILT)
    c.tube([(0, -23.5, 175), (5, -23, 174), (10, -20, 177.5)], (1.3, 1.3, .7), k=.8)
    c.tube([(0, -24, 170), (0, -26, 161), (0, -28, 154)], (1.9, 2.2, 3.0), k=1.6)
    c.ball((3.2, -25.6, 153.6), (2.3, 2.7, 1.9), k=.9)
    c.ball((2.0, -28.2, 151.8), (.9, 1.3, .8), k=.4, carve=True)
    c.tube([(1, -26.5, 150.5), (6.5, -25.5, 149.5), (10.5, -22, 144), (10.5, -19, 136.5)], (1.8, 2.1, 1.9, .7), k=.8)
    c.tube([(5, -24.6, 156), (9, -23.6, 152.5), (12.5, -19.5, 147)], (.5, .7, .4), k=1.4, carve=True)


def open_mouth(brush):
    """The round open mouth with its teeth, two tusks and the pointed beard."""
    c = brush.fold(MIDDLE)
    ring = [(8.2 * np.sin(a), -23.5 - .8 * np.cos(a), 142.5 + 6.6 * np.cos(a)) for a in np.linspace(0, np.pi, 8)]
    c.tube(ring, 1.7, k=1.2)
    c.ball((0, -25, 142), (6.2, 6.5, 5.0), k=.8, carve=True)
    for x in (1.1, 3.2):
        c.tube([(x, -22.8, 147.6), (x, -23.6, 144.8)], (1.1, .6), k=.3, smooth=False, material=GILT)
    c.tube([(5, -22.8, 137.5), (5.6, -25.4, 141.5), (5.2, -26.2, 146.6)], (1.5, 1.2, .35), k=.4, material=GILT)
    c.tube([(0, -22.5, 138), (0, -25, 133), (0, -25.8, 129.6)], (4.2, 2.6, .6), k=1.4)
    c.tube([(3, -24, 137), (2, -26, 133), (.4, -26.4, 129.8)], (.45, .5, .3), k=.7, carve=True)


def flute_helm(brush):
    """Flutes running back over the helmet, its rim above the brow, and the banded guard down the neck."""
    c = brush.fold(MIDDLE)
    x, y, z = c.points.T
    dome = smoothstep(166, 170, z) * smoothstep(188, 185, z) * smoothstep(-16, -11, y) * smoothstep(9, 11, x)
    c.swell(dome * .8 * (np.abs(np.sin((z + .35 * y) * .55)) ** .7 - .5))
    side = smoothstep(11, 14, x) * smoothstep(-1, 3, y) * smoothstep(140, 144, z) * smoothstep(184, 180, z) * (x < 30)
    c.engrave(side, [1, 2], [[(2, 183), (7, 170), (9, 156), (14, 142)], [(12, 180), (14, 166), (17, 150)]], [(5, 163, 4.5)],
              high=1.2, soft=1.1)
    back = smoothstep(6, 9, y) * smoothstep(11, 9.5, x) * smoothstep(137, 139, z) * smoothstep(187, 185, z)
    step = np.mod((z - 137) / 6.1, 1)
    c.swell(back * 1.3 * ((.3 + .7 * (1 - step)) * smoothstep(0, .14, step) - .4), .7 * back * np.exp(-((step - .2) / .07) ** 2))
    c.tube([(10.5, 9, 186), (10.8, 17, 174), (12, 19, 158), (16, 20.5, 141)], 1.3, k=.7, material=GILT)
    flap = smoothstep(12, 14, x) * smoothstep(138, 140, z) * smoothstep(155, 152, z) * smoothstep(5, 1, y) * (x < 30)
    c.swell(flap * .9 * (np.abs(np.sin((z + .5 * x) * .8)) ** .7 - .5))


def spread_ears(brush):
    """The winged ears: a gilt spine, a lower edge and feathered ribs between them."""
    c = brush.fold(MIDDLE)
    c.tube([(16, -7, 157), (22, -6.5, 166.5), (32.5, -5.5, 177.3)], (2.0, 1.7, .5), k=.9, material=GILT)
    c.tube([(18, -6.5, 152), (26, -6, 160.5), (32.7, -5.5, 177)], (1.6, 1.4, .4), k=.9, material=GILT)
    x, y, z = c.points.T
    wing = smoothstep(17, 20, x) * smoothstep(152, 155, z) * (x < 36) * (np.abs(y + 5) < 9) * (z < 180)
    c.swell(wing * .7 * (np.abs(np.sin((x * .7 - z * .7) * .75)) ** .7 - .5))
    c.boss((17.5, -6, 158), (1, -.5, 0), 3.6, .9)


def raise_horns(brush):
    """The pipe horn over the brow, banded and open at its end, and the long horn on one side."""
    c = brush.fold(MIDDLE)
    c.tube([(1, -13, 183), (1, -18.5, 188), (1, -23, 191.8)], (4.4, 3.6, 2.7), k=1.2, smooth=False)
    c.tube([(0, -14.8, 184.8), (0, -16, 185.9)], 4.9, k=.5, smooth=False, material=GILT)
    c.tube([(0, -21.9, 190.9), (0, -22.9, 191.8)], 3.4, k=.4, smooth=False, material=GILT)
    c.ball((0, -25, 193.6), (1.9, 3.2, 2.6), k=.3, carve=True)
    horn = [(-8, -7, 181.5), (-15, -7, 186), (-20.6, -7, 190.3), (-21.4, -6.2, 195.5), (-20.8, -5.2, 200.6)]
    brush.tube(horn, (3.4, 2.9, 2.4, 1.6, .4), k=1.0)
    for t in (.12, .3, .5, .68):
        i = t * 4
        a, b = np.array(horn[int(i)]), np.array(horn[int(i) + 1])
        at, way = a + (b - a) * (i % 1), .35 * (b - a) / np.linalg.norm(b - a)
        brush.tube([at - way, at + way], 3.9 - 2.4 * t, k=.4, smooth=False, material=GILT)


STROKES = (mask_face, open_mouth, flute_helm, spread_ears, raise_horns)
