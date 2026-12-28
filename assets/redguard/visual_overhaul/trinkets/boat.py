"""The Silver Boat: a jeweler's model of a three-masted ship, all of silver, on the measures of the one in the world."""
import numpy as np

from joinery import Joiner, turned_over
from parts import hang, lathe, resampled, sheet, sweep

#: The hull along its length (bow at -y): half width at the rail, rail height, keel height.
STATIONS = ((-15.8, .06, -7.9, -8.6), (-14.2, 1.1, -8.2, -10.6), (-12, 2.3, -8.6, -12.6), (-9.4, 3.4, -8.9, -13.9), (-5, 4.2, -9.2, -14.2), (0, 4.4, -9.2, -14.2),
            (4.2, 4.3, -9.0, -14.2), (6.0, 4.3, -8.7, -14.2), (6.4, 4.3, -7.2, -14.2), (10, 4.0, -6.8, -13.9), (13, 3.6, -6.3, -12.8), (15.8, 3.1, -5.9, -11.2))
#: A mast's place, its top, and its two sails as (yard height, foot height, half width).
MASTS = ((-6.8, 11.4, ((3.4, -7.2, 6.6), (10.3, 4.4, 4.4))), (.5, 14.1, ((5.7, -6.6, 7.7), (13.0, 6.5, 5.5))), (10.3, 12.7, ((4.8, -5.4, 6.6), (11.4, 5.7, 4.2))))


def hull(model):
    """The hull: rounded sides with planked wales, a deck, a raised stern and a flat transom."""
    rows, shares = [], np.array((0, .16, .34, .55, .76, .92, 1.0))
    for y, wide, rail, keel in STATIONS:
        curve = np.array((.04, .42, .72, .91, 1.0, 1.0, .97))
        rows.append([(wide * c, y, keel + (rail - keel) * s) for c, s in zip(curve, shares)])
    points = np.array(rows)
    for side in (1, -1):
        flank = points * (side, 1, 1)
        faces = sheet(flank, flank[..., 1:] / 14)
        model.add("silver", faces if (faces[:, 3] * side).mean() > 0 else turned_over(faces))
        for at, thick in ((3, .14), (5, .16), (6, .24)):
            model.add("silver", sweep(resampled(flank[:, at], 27), thick, 6, (.1, 14.0)), 1.08)
        for y in np.arange(-9, 13.5, 2.5):
            spot = np.array([np.interp(y, points[:, 0, 1], points[:, 4, axis]) for axis in range(3)]) * (side, 1, 1)
            model.add("dark", lathe(spot, (side, 0, 0), ((.02, .34), (.06, .3), (.05, .02)), 8))
            model.add("silver", sweep(spot + (side * .05, 0, 0) + np.array([(0, .42 * np.cos(a), .42 * np.sin(a)) for a in np.linspace(0, 2 * np.pi, 9)]), .08, 5, (.1, 14.0)), 1.1)
    deck = np.array([[(-wide * .95, y, rail - .45), (wide * .95, y, rail - .45)] for y, wide, rail, _ in STATIONS])
    faces = sheet(deck, deck[..., :2] / 14)
    model.add("silver", faces if faces[:, 5].mean() > 0 else turned_over(faces), .8)
    stern = points[-1]
    across = np.stack([stern * (-1, 1, 1), stern], 1)
    faces = sheet(across, across[..., [0, 2]] / 14)
    model.add("silver", faces if faces[:, 4].mean() > 0 else turned_over(faces))
    for x in (-1.8, 0, 1.8):
        model.box("dark", (x - .55, 15.75, -8.6), (x + .55, 15.9, -7.4), 0, bevel=.03, tile=14.0)
        for low, high in (((x - .75, 15.7, -8.75), (x + .75, 16.0, -8.55)), ((x - .75, 15.7, -7.45), (x + .75, 16.0, -7.25))):
            model.box("silver", low, high, 0, bevel=.05, tile=14.0)


def sail(model, y, top, foot, half):
    """A square sail filled by the wind, hung from its yard and sheeted at its foot."""
    across, down = np.meshgrid(np.linspace(-1, 1, 13), np.linspace(0, 1, 9))
    belly = 1.5 * (1 - across ** 2) ** .8 * np.sin(np.pi * np.clip(down * .9 + .08, 0, 1))
    x = across * half * (.84 + .16 * down)
    points = np.dstack([x, y - .45 - belly, top + (foot - top) * down + .7 * down * (1 - across ** 2)])
    for sign in (-1, 1):
        face = points + (0, .05 * sign, 0)
        faces = sheet(face, np.dstack([x, points[..., 2]]) / 14)
        model.add("silver", faces if faces[:, 4].mean() * sign > 0 else turned_over(faces), 1.05)
    for at in (-.66, -.33, 0, .33, .66):
        column = int(round((at + 1) * 6))
        model.add("silver", sweep(points[:, column] - (0, .06, 0), .055, 4, (.1, 14.0)), .8)
    model.add("silver", sweep(np.array([(-half * .95, y - .3, top), (0, y - .3, top + .12), (half * .95, y - .3, top)]), (.10, .22, .10), 6, (.1, 14.0)))


def rigging(model, y, top, wide):
    """Shrouds from the rail to the mast on both sides, with their ratlines."""
    for side in (-1, 1):
        feet = [np.array((side * wide, y + d, -8.8)) for d in (.4, 1.3, 2.2)]
        head = np.array((side * .2, y + .2, top * .62))
        for foot in feet:
            model.add("silver", sweep(hang(foot, head, .1, 5), .05, 4, (.1, 14.0)))
        for share in np.linspace(.08, .7, 7):
            model.add("silver", sweep(np.array([foot + (head - foot) * share for foot in feet]), .035, 4, (.1, 14.0)))


def silver_boat(source):
    """The whole ship: hull, three masts with filled sails, tops, pennants, shrouds and bowsprit."""
    model = Joiner(seed=20, vary=.03)
    hull(model)
    for y, top, sails in MASTS:
        model.add("silver", lathe((0, y, -9.6), (0, 0, 1), ((0, .42), (.6, .34), (top + 6, .22), (top + 9.6, .10), (top + 9.9, .02)), 8, (.1, 14.0)))
        model.add("silver", lathe((0, y, sails[0][0] + .5), (0, 0, 1), ((-.5, .3), (0, .85), (.7, .95), (.75, .8), (.2, .6)), 12, (.3, 14.0)))
        for yard, foot, half in sails:
            sail(model, y, yard, foot, half)
        pennant = np.array([[(0, y + t * 2.9, top + z * (1 - t) - .25 + .16 * np.sin(5 * t)) for z in (0, -.95)] for t in np.linspace(0, 1, 7)])
        for sign in (-1, 1):
            faces = sheet(pennant + (.03 * sign, 0, 0), pennant[..., 1:] / 14)
            model.add("silver", faces if faces[:, 3].mean() * sign > 0 else turned_over(faces), 1.1)
        rigging(model, y, top, np.interp(y, [s[0] for s in STATIONS], [s[1] for s in STATIONS]))
    sprit = np.array([(0, -13.6, -8.0), (0, -15.8, -6.9)])
    model.add("silver", sweep(sprit, (.26, .1), 6, (.1, 14.0)))
    for first, last in (((0, -15.6, -7.0), (0, -6.8, 9.0)), ((0, -6.8, 10.4), (0, .5, 12.4)), ((0, .5, 12.6), (0, 10.3, 10.6))):
        model.add("silver", sweep(hang(first, last, .35, 7), .05, 4, (.1, 14.0)))
    return model
