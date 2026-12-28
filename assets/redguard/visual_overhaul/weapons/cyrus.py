"""Cyrus's hilt: a fluted golden cup with an enameled face, a scalloped shell over the knuckles, and hooked arms."""
import numpy as np

from joinery import loft
from parts import circle, lathe, resampled, runs, sheet, sweep
from weapons.forging import UP, backward, rounded, spiral, turned

#: The cup's rim as a hexagon of (across, out) corners.
HEXAGON = ((5.2, -2.65), (5.2, 2.75), (0, 4.75), (-5.2, 2.75), (-5.2, -2.65), (0, -4.65))
#: The cup from its hollow over the rim to the blade, as (height, share of the hexagon).
CUP = ((5.15, .05), (5.1, .4), (4.95, .62), (4.75, .86), (4.45, .96), (4.42, 1.0), (4.6, 1.035), (4.85, 1.01), (5.0, .965), (5.2, .93), (5.7, .84), (6.2, .735), (6.4, .69), (6.6, .655), (6.75, .60), (6.78, .52))


def bowl(model, skin, corners, walls, flutes, tile=10.0):
    """A dished guard whose wall between its rim and its face is fluted."""
    around = 5 * flutes
    ring = rounded(corners, around)
    out = ring / np.linalg.norm(ring, axis=1, keepdims=True)
    wave = np.abs(np.sin(np.linspace(0, np.pi * flutes, around, endpoint=False))) - .5
    loops = []
    for height, share in walls:
        depth = .34 * np.clip((height - 4.86) / .3, 0, 1) * np.clip((6.62 - height) / .2, 0, 1)
        flat = ring * share + out * (wave * depth)[:, None]
        loops.append(np.column_stack([flat[:, 0], np.full(around, height), flat[:, 1]]))
    points = np.array(loops)
    points = np.concatenate([points, points[:, :1]], 1)
    uv = np.dstack(np.broadcast_arrays(runs(points[3])[None] / tile, np.array([h for h, _ in walls])[:, None] / tile))
    rows = sheet(points, uv)
    middle = rows.reshape(-1, 3, 8)[len(rows) // 6]
    model.add(skin, rows if middle[0, 3:6] @ (middle[0, 0], 0, middle[0, 2]) > 0 else backward(rows))


def enameled(model):
    """The cup's face: red enamel in a beaded gold frame, parted by leaves of gold that run up to the blade's collar."""
    ring = rounded(HEXAGON, 48)
    closed = np.vstack([ring, ring[:1]])
    points = np.array([np.column_stack([closed[:, 0] * s, np.full(49, y), closed[:, 1] * s]) for y, s in ((6.62, .60), (6.92, .5), (7.12, .38), (7.3, .2))])
    rows = sheet(points, np.dstack([points[..., 0], points[..., 2]]) / 8)
    model.add("enamel", rows if rows[:, 4].mean() > 0 else backward(rows))
    model.add("gold", sweep(np.column_stack([closed[:, 0] * .58, np.full(49, 6.8), closed[:, 1] * .58]), .13, 6, (.1, 8.0)), 1.1)
    for turn in np.arange(0, 360, 60) + 30:
        a = np.radians(turn)
        far = ring[np.argmin(np.abs(np.angle(np.exp(1j * (np.arctan2(ring[:, 1], ring[:, 0]) - a)))))]
        line = np.array([(far[0] * s, y, far[1] * s) for s, y in ((.57, 6.82), (.42, 7.1), (.3, 7.3), (.18, 7.5))])
        model.add("gold", sweep(resampled(line, 7), (.1, .26, .3, .24, .2, .22, .28), circle(8) * (1, .55), (.2, 8.0), up=UP))
    model.add("gold", loft(np.array([[(x * s, y, z * s) for x, z in ((1.45, -.3), (1.45, .3), (1.2, .55), (-1.2, .55), (-1.45, .3), (-1.45, -.3), (-1.2, -.55), (1.2, -.55))]
                                     for y, s in ((7.0, 1.25), (7.45, 1.2), (7.6, 1.0), (8.5, .96), (8.7, 1.05), (8.95, 1.0), (9.0, .9))]), 4, crease=30.0, tile=10.0))


def shell(model):
    """The scalloped leaf that rises from the cup's rim over the knuckles, its edge rolled."""
    t, s = np.linspace(0, 1, 12)[:, None], np.linspace(0, 1, 26)[None]
    left, right = 91 - 36 * t, np.interp(t, (0, .35, .67, .9, 1), (-8, 6, 24, 44, 54.5))
    turn = np.radians(right + (left - right) * s)
    rib = np.abs(np.sin(5 * np.pi * s)) ** .7 * (1 - t) ** .5 + .5 * (np.exp(-((s - .5) / .06) ** 2))
    base = np.interp(np.degrees(turn), (-30, 27, 60, 90, 120), (5.35, 5.75, 5.05, 4.8, 4.9))
    radius = base * (1 - t) + (4.8 + .55 * np.sin(np.pi * t)) * t
    height = np.broadcast_to(4.65 - 6.95 * t, turn.shape)
    faces = []
    for out in (.16 * rib + .1, .09 * rib - .1):
        reach = radius + out
        faces.append(np.dstack([reach * np.cos(turn), height, reach * np.sin(turn)]))
    uv = np.dstack(np.broadcast_arrays(s * .8, t * .8))
    for points, sign in zip(faces, (1, -1)):
        rows = sheet(points, uv)
        way = np.einsum("ij,ij->i", rows[:, 3:6], rows[:, :3] * (1, 0, 1)).mean()
        model.add("gold", rows if way * sign > 0 else backward(rows))
    middle = (faces[0] + faces[1]) / 2
    rim = np.vstack([middle[:, 0], middle[::-1, -1]])
    model.add("gold", sweep(resampled(rim[[0, 3, 6, 9, 11, 13, 15, 18, 21, 23]], 30), .17, 6, (.15, 8.0)), 1.08)


def arms(model):
    """The guard's crossbar with its two hooked ends and the arm that shields the knuckles, drawn out to buds."""
    bends = (((5.4, 3.95), (0, 4.0), (-5.2, 4.0), (-6.6, 4.25), (-7.25, 5.0), (-7.3, 6.1)), ((5.0, 3.95), (6.4, 3.85), (7.5, 3.3), (7.85, 2.4), (7.7, 1.4)),
             ((5.3, 3.95), (5.85, 2.9), (5.95, 0), (5.9, -2.6), (5.2, -3.9), (3.7, -4.8)))
    for bend, count, thick in zip(bends, (18, 10, 14), (.36, .33, .33)):
        path = resampled(np.array([(x, y, -1.5) for x, y in bend]), count)
        model.add("gold", sweep(path, np.interp(np.linspace(0, 1, count), (0, .7, 1), (1, .9, .55)) * thick, 8, (.25, 8.0)), 1.04)
        bud = ((-.3, .16), (-.15, .3), (0, .22), (.2, .36), (.45, .36), (.7, .2), (.85, .02))
        model.add("gold", lathe(path[-1], path[-1] - path[-2], bud, 10, (.3, 8.0)), 1.1)
    for x in (-3.6, 5.35):
        model.add("gold", lathe((x, 3.98, -1.5), (1, 0, 0), ((-.5, .36), (-.4, .5), (-.2, .44), (0, .55), (.2, .44), (.4, .5), (.5, .36)), 10, (.3, 8.0)))


def golden_hilt(model):
    """The whole hilt: a faceted pommel, a wire-bound grip, and the guard of cup, shell and arms."""
    turned(model, "gold", ((-7.15, .02), (-7.0, .3), (-6.75, .42), (-6.6, .75), (-5.75, 1.72), (-5.5, 1.74), (-4.9, 1.2), (-4.65, 1.0), (-4.45, 1.22), (-4.2, 1.28), (-3.95, 1.2)), 14, tint=1.05)
    heights, widths = (-4.1, -3, -1.5, 0, 1.5, 3, 4.6), (1.05, 1.22, 1.34, 1.38, 1.3, 1.16, 1.08)
    turned(model, "wire", list(zip(heights, widths)), 16, (1.0, 5.0), flat=.86)
    spiral(model, "gold", -3.9, 3.7, lambda y: np.interp(y, heights, widths) + .02, 5.5, .12, .86, 1.15)
    turned(model, "gold", ((3.5, 1.1), (3.6, 1.42), (3.9, 1.5), (4.1, 1.4), (4.3, 1.55), (4.6, 1.6), (4.9, 1.5)), 16)
    bowl(model, "gold", HEXAGON, CUP, 24)
    enameled(model)
    shell(model)
    arms(model)
