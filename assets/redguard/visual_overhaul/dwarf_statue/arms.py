"""The dwarven armor's three arms and its sword, each modeled about its own shoulder (or grip) as the source has it."""
from dataclasses import dataclass

import numpy as np

from cage_sculpt import along, smoothstep

GILT = 1.0


@dataclass(frozen=True)
class Arm:
    """An arm's landmarks as (y, z): its middle line, round plates (y, z, radius), the first two set in grooves, cuff rim, forearm panel and fist.

    `fist` is (center, the way the forearm points, the axis it closes around); `out` is the side its back faces.
    """

    line: tuple
    discs: tuple
    cuff: tuple
    panel: tuple
    fist: tuple
    out: int = 1

    def plate(self, brush):
        """Round shoulder and elbow plates, ribbed sleeves, the flared cuff, the forearm's panel and wrist rings."""
        x, y, z = brush.points.T
        path = np.array([(0, a, b) for a, b in self.line], float)
        place, _ = along(brush.points * (0, 1, 1), path)
        marks = np.r_[0, np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]
        side = smoothstep(2, 5, np.abs(x - .5))
        brush.engrave(side, [1, 2], [self.panel, *self.cuts()], self.discs[:2], high=1.4, soft=1.2)
        for a, b, r in self.discs:
            for way in (-1, 1):
                brush.boss((way * 13, a, b), (way, 0, 0), .8 * r, 1.0, reach=12.5)
        sleeve = smoothstep(18, 21, place) * smoothstep(marks[1] - 8, marks[1] - 11, place)
        brush.swell(sleeve * .7 * (np.abs(np.sin(place * .55)) ** .7 - .5))
        elbow = smoothstep(marks[1] + 6, marks[1] + 8, place) * smoothstep(marks[2], marks[2] - 2, place)
        brush.swell(elbow * 1.0 * (np.abs(np.sin(place * .8)) ** .7 - .5))
        wrist = np.exp(-((np.abs(place - marks[3] + 1) - 2.2) / 1.0) ** 2)
        brush.swell(1.1 * wrist, .8 * wrist)
        self.rim(brush)

    def cuts(self):
        """The grooves across the arm: under the shoulder plate and above the elbow plate."""
        (a, b, r), *_ = self.discs
        way = np.array(self.line[1], float) - self.line[0]
        way /= np.linalg.norm(way)
        across = np.array((-way[1], way[0]))
        middle = np.array((a, b)) + way * (r + 5)
        return [[tuple(middle + across * t + way * (-.018 * t * t)) for t in (-18, -9, 0, 9, 18)]]

    def rim(self, brush):
        """The rolled edge of the cuff, all the way round the forearm."""
        first, last = np.array(self.cuff, float)
        middle, reach = (first + last) / 2, np.linalg.norm(last - first) / 2
        way = (last - first) / (2 * reach)
        around = np.array((-way[1], way[0]))
        gap = brush.points[:, 1:] - middle
        far = np.abs(gap @ around)
        lip = np.exp(-(far / 1.5) ** 4) * (np.abs(gap @ way) < reach + 6)
        brush.swell(1.4 * lip, .9 * lip)

    def close_fist(self, brush):
        """The gauntlet closed round its grip, in place of the source's box: four fingers, a thumb, a knuckle plate."""
        center, way, axis = (np.array(part, float) for part in self.fist)
        way = way / np.linalg.norm(way)
        axis = axis - way * (axis @ way)
        axis /= np.linalg.norm(axis)
        c = brush.local(center, [np.cross(way, axis) * self.out, axis, way])
        x, y, z = c.points.T
        c.cut(np.where(np.linalg.norm(c.points, axis=1) < 32, z + 11, -50))
        c.tube([(0, 0, -17), (1, 0, -9), (3, 0, -1)], (7.5, 7.5, 6.6), k=2)
        c.slab((5.0, 0, -2.5), (3.0, 9.4, 7.0), rounding=2.2, k=1.6)
        for at, size in ((-7.6, 2.5), (-2.6, 2.7), (2.5, 2.7), (7.4, 2.4)):
            c.tube([(5.5, at, 3), (4.5, at, 7.2), (-1, at, 8.6), (-5.6, at, 5.2), (-5.4, at, .6), (-1.5, at, -1.2)],
                   (size, size, size, size * .95, size * .88, size * .8), k=.5, smooth=False)
            c.ball((6, at, 5.6), (2.2, 2.5, 2.4), k=.4, material=GILT)
            c.ball((-3.6, at, 8.2), (2.1, 2.2, 1.9), k=.4)
        c.tube([(-3.5, -8, -7), (-6.8, -5.5, -2.5), (-8, .5, 1.5), (-7, 5, 3)], (3, 2.7, 2.4, 1.9), k=.7)
        c.slab((7.6, 0, -3), (1.1, 8.0, 5.0), rounding=.8, k=.5, material=GILT)


RIGHT = Arm(((-3, -5), (10, -57), (3, -77), (-20, -113)), ((-3, -8, 9.5), (8, -55, 7.5), (-14, -89, 4.4), (-17.5, -100, 3)), ((-13, -71), (18, -91)),
            ((-9, -79), (-17, -86), (-21, -100), (-19, -107), (-12, -103), (-3, -84), (-9, -79)),
            ((1, -30, -128), (0, -.55, -.83), (0, .83, -.55)), -1)
LOW = Arm(((-6, 0), (-40, -42), (-63, -48), (-105, -48)), ((-9, -2, 9.5), (-38, -39.5, 7.5), (-78, -42.5, 4.4), (-91, -45, 3)), ((-66, -30), (-64, -66)),
          ((-70, -35), (-84, -36), (-100, -41), (-102, -48), (-90, -51), (-70, -50), (-70, -35)),
          ((0, -119, -57), (0, -.84, -.54), (0, .76, -.65)))
LEVEL = Arm(((-6, 0), (-40, -42), (-63, -48), (-107, -49)), ((-9, -2, 9.5), (-40, -40, 7.5), (-78, -42.5, 4.4), (-90, -44, 3)), ((-66, -30), (-64, -66)),
            ((-70, -35), (-84, -36), (-98, -41), (-99, -46), (-90, -49), (-70, -49), (-70, -35)),
            ((0, -120, -50.5), (0, -1, 0), (0, 0, 1)))


def forge_blade(brush):
    """The broad sword: a fullered blade with worn edges, a stepped guard, a wound grip and a capped pommel."""
    x, y, z = brush.points.T
    blade = smoothstep(74, 71, z)
    wide = np.interp(z, (-155.5, -132), (.6, 7.8))
    thick = np.interp(np.abs(y) / wide, (0, .32, .5, .72, 1), (2.3, 2.3, 3.6, 3.2, .3)) * np.interp(z, (-156, -130), (.2, 1))
    brush.clay.dist[:] = np.max([np.abs(x) - thick, np.abs(y) - wide, z - 78, -156 - z], axis=0) * .8 * brush.size
    groove = np.exp(-((np.abs(y) - 3.6) / .5) ** 2) * blade * (z > -128)
    brush.swell(-.5 * groove)
    for at in range(-112, 70, 38):
        brush.engrave(blade * (np.abs(z - at) < 9), [1, 2], [], [(0, at, 2.6)], high=.7, soft=.7, bead=.4, edge=.7)
    for edge in (-1, 1):
        brush.tube([(0, 0, 83), (0, 10 * edge, 82.6), (0, 18 * edge, 82.8), (0, 23.4 * edge, 84.2)], (4.4, 3.6, 2.6, 1.0), k=.8,
                   material=GILT)
    brush.slab((0, 0, 78), (4.6, 9.2, 2.2), rounding=1.0, k=.6)
    brush.tube([(0, 0, 84), (0, 0, 148)], 3.5, k=.4, smooth=False)
    grip = (z > 87) * (z < 146) * (np.hypot(x, y) < 6)
    brush.swell(grip * .55 * np.sin(z * 1.5 + np.arctan2(y, x)))
    for at, wide in ((88, 4.6), (145, 4.8), (151, 5.0)):
        brush.tube([(0, 0, at - .8), (0, 0, at + .8)], wide, k=.4, smooth=False, material=GILT)
    brush.ball((0, 0, 153), (4.6, 4.6, 3.4), k=.6)
