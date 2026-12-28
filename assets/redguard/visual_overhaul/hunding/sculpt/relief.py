"""The plate designs painted on the source textures, traced as grooves and turned into relief heights.

Coordinates are fractions of the source texture. Its UVs are planar projections, so each design carries the exact
world rectangle the source stretches it over.
"""
import cv2
import numpy as np
from scipy.ndimage import map_coordinates

from cage_sculpt import spline

SIZE = 1024

CHEST = [
    [(.03, .50), (.09, .54), (.17, .615), (.25, .68), (.32, .645), (.40, .59), (.455, .555), (.462, .46), (.455, .37),
     (.42, .345), (.36, .335), (.30, .31), (.27, .27)],
    [(.27, .27), (.22, .225), (.15, .20), (.06, .215)],
    [(.27, .27), (.29, .21), (.35, .185), (.42, .20), (.455, .26), (.455, .37)],
    [(.205, .13), (.21, .05), (.27, .015), (.36, .02), (.40, .08), (.385, .15), (.33, .185)],
    [(.205, .13), (.15, .185), (.07, .18), (.02, .11), (.03, .05), (.10, .02), (.17, .05), (.205, .13)],
    [(.205, .13), (.24, .18), (.29, .21)],
    [(.40, .08), (.45, .115), (.517, .125)],
    [(.42, .20), (.47, .19), (.517, .188)],
    [(.06, .215), (.045, .33), (.055, .42), (.03, .50)],
    [(.25, .68), (.27, .73), (.33, .755), (.40, .75), (.455, .70), (.455, .555)],
    [(.03, .62), (.10, .60), (.17, .615)],
    [(.03, .72), (.12, .70), (.20, .715), (.27, .73)],
    [(.33, .755), (.34, .83), (.40, .875), (.47, .86), (.517, .80)],
    [(.10, .97), (.11, .87), (.17, .80), (.25, .79), (.33, .83), (.38, .93), (.39, 1.0)],
    [(.517, .555), (.517, 1.0)],
]
BACK = [
    [(0, .37), (.10, .39), (.21, .40), (.31, .385), (.39, .345), (.44, .31), (.50, .305)],
    [(.22, 0), (.29, .035), (.37, .06), (.44, .072), (.50, .075)],
    [(.44, .15), (.445, .22), (.42, .28), (.36, .32), (.31, .385)],
    [(.31, .385), (.30, .47), (.33, .55), (.40, .60), (.46, .62), (.50, .625)],
    [(.43, .37), (.42, .44), (.45, .50), (.50, .52)],
    [(0, .45), (.08, .50), (.18, .52), (.30, .50)],
    [(0, .60), (.10, .625), (.22, .625), (.33, .58)],
    [(0, .72), (.12, .735), (.25, .72), (.37, .67), (.43, .615)],
    [(0, .84), (.14, .84), (.28, .81), (.40, .76), (.50, .745)],
    [(.05, 1.0), (.18, .94), (.32, .89), (.43, .86), (.50, .855)],
]
GREAVE_FRONT = [
    [(.31, .02), (.27, .16), (.17, .25), (0, .31)],
    [(.50, .08), (.425, .16), (.42, .28), (.46, .35), (.50, .39)],
    [(.36, .10), (.36, .24), (.34, .35), (.23, .44), (.17, .56), (.17, .70)],
    [(.50, .465), (.42, .50), (.385, .60), (.385, .76), (.42, .84), (.50, .855)],
    [(.17, .70), (.21, .82), (.30, .87), (.42, .84)],
    [(0, .87), (.18, .90), (.34, .92), (.50, .925)],
]
GREAVE_SIDE = [
    [(0, .34), (.14, .31), (.28, .22), (.42, .15), (.50, .02)],
    [(0, .42), (.20, .40), (.38, .345), (.60, .315), (.78, .30)],
    [(.68, .405), (.50, .425), (.34, .50), (.27, .58), (.30, .66), (.37, .695), (.50, .66), (.66, .60)],
    [(.10, .90), (.24, .82), (.40, .73), (.56, .67), (.78, .635)],
    [(.10, .97), (.30, .865), (.50, .845), (.78, .84)],
    [(.78, 0), (.78, 1.0)],
]


class Design:
    """One traced design: grooves with full plates between, and the world rectangle it covers."""

    def __init__(self, lines, axes, first, last, mirror=None, soft=.045):
        """`axes` are the world axes of u and v; `first`/`last` the world corners at uv (0,0) and (1,1)."""
        self.axes, self.first, self.last = axes, np.array(first, float), np.array(last, float)
        if mirror is not None:
            lines = lines + [[(2 * mirror - u, v) for u, v in line] for line in lines]
        canvas = np.full((SIZE, SIZE), 255, np.uint8)
        for line in lines:
            path = np.round(spline(line) * SIZE * 16).astype(np.int32)
            cv2.polylines(canvas, [path], False, 0, 2, cv2.LINE_8, 4)
        gap = cv2.distanceTransform(canvas, cv2.DIST_L2, 5) / SIZE
        plate = 1 - np.exp(-(gap / soft) ** 1.3)
        bead = np.exp(-((gap - .017) / .007) ** 2)
        self.plate = cv2.GaussianBlur(plate.astype(np.float32), (0, 0), 3)
        self.bead = cv2.GaussianBlur(bead.astype(np.float32), (0, 0), 1.5)

    def sample(self, points):
        """(plate fullness, edge bead) 0..1 at world `points`, both 0 outside the rectangle."""
        uv = (points[:, self.axes] - self.first) / (self.last - self.first)
        place = np.stack([uv[:, 1], uv[:, 0]]) * (SIZE - 1)
        return [map_coordinates(grid, place, order=1, mode="nearest") for grid in (self.plate, self.bead)]


def designs():
    """Every traced design by the name of the cage region it covers."""
    return {
        "chest": Design(CHEST, [0, 2], (-262, 136), (108, -320), mirror=.517),
        "back": Design(BACK, [0, 2], (55, 139), (-263, -297), mirror=.5),
        "greave_front": Design(GREAVE_FRONT, [0, 2], (-260, -516), (-134, -976), mirror=.5, soft=.07),
        "greave_side": Design(GREAVE_SIDE, [1, 2], (-512, -516), (-346, -976), soft=.07),
    }
