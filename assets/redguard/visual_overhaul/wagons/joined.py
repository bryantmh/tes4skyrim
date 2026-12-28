"""The wagons' joined parts: the caravan's wheel and shutter, and the whole ox wagon, built board by board."""
import numpy as np

from cloth import canopy
from joinery import Joiner, loft
from parts import lathe, sweep

#: The ox wagon leans on its shafts: its own corner, and its ways across, along and up as rows.
CORNER = np.array((-77.0, -86, 48))
LEAN = np.array(((.993, 0, -.119), (-.029, .969, -.245), (.115, .247, .962)))


def felloe(turn, half, seed, inner=77.0, outer=96.0):
    """One curved piece of a wheel's rim about the x axis, its middle at `turn` radians."""
    loops = []
    for angle in np.linspace(turn - half, turn + half, 5):
        ring = ((1.5, inner + 1), (3, inner), (13, inner), (14.5, inner + 1), (14.5, outer), (1.5, outer))
        loops.append([(x, radius * np.cos(angle), radius * np.sin(angle)) for x, radius in ring])
    return loft(np.array(loops), seed)


def wheel(shell):
    """The caravan's painted wheel: ten felloes in an iron tire, four turned spokes, and a banded hub."""
    model = Joiner(seed=11, vary=.07)
    for step in range(10):
        turn = (step + .5) * np.pi / 5
        model.lay("wheelwood", felloe, turn, np.pi / 10 - .0012)
        seam = turn + np.pi / 10
        spot = np.array((0, np.cos(seam), np.sin(seam)))
        model.board("iron", spot * 80 + (15, 0, 0), spot * 91 + (15, 0, 0), 9, 1.6, up=(1, 0, 0), bevel=.4)
        model.rivets("iron", [spot * r + (16, 0, 0) for r in (82, 89)], (1, 0, 0), 1.2)
    model.add("iron", lathe((8, 0, 0), (1, 0, 0), ((-8, 93.6), (-8, 97), (-7, 98), (7, 98), (8, 97), (8, 93.6)), 40, (9, 72.0)))
    spoke = ((0, 7.4), (8, 6.6), (12, 5), (17, 6), (22, 4.4), (38, 5.2), (50, 4.4), (54, 5.6), (58, 4.6), (66, 5.4))
    for way in ((0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)):
        model.add("redpaint", lathe(np.array((9.5, 0, 0)) + 12 * np.array(way), way, spoke, 10, (.4, 72.0)))
    hub = ((-16, .05), (-16, 7), (-15, 8), (-9, 9.5), (-8, 14), (-2, 16.5), (14, 17.4), (16, 16), (16.6, 9), (18.5, 8), (19, .05))
    model.add("redpaint", lathe((0, 0, 0), (1, 0, 0), hub, 20, (1.2, 72.0)))
    for low, high, radius in ((-7, -3.5, 16.4), (10.5, 14.5, 17.9)):
        ring = ((low, radius - 3), (low, radius), (high, radius + .6), (high, radius - 3))
        model.add("iron", lathe((0, 0, 0), (1, 0, 0), ring, 20, (1.5, 72.0)))
    return model


def shutter(shell):
    """A louvered shutter: two stiles, two rails and nine tilted slats between them."""
    model = Joiner(seed=21)
    for y in (-13.4, 13.4):
        model.box("shutterwood", (-4, y - 2.6, -32), (4, y + 2.6, 32), 2, bevel=.6)
    for z in (-29.3, 29.3):
        model.box("shutterwood", (-3.6, -11, z - 2.7), (3.6, 11, z + 2.7), 1, bevel=.6)
    for step in range(9):
        z = -23.6 + 5.9 * step
        model.board("shutterwood", (0, -11, z), (0, 11, z), 8.8, 1.2, up=(.82, 0, .57), bevel=.3)
    model.rivets("iron", [(side * 4.1, y, z) for side in (-1, 1) for y in (-13.4, 13.4) for z in (-29.3, 29.3)], (1, 0, 0), .8)
    return model


def leaning(model):
    """Set a model built level at the ox wagon's own corner, leaning as it does."""
    for rows in (part for parts in model.rows.values() for part in parts):
        rows[:, :3] = rows[:, :3] @ LEAN + CORNER
        rows[:, 3:6] = rows[:, 3:6] @ LEAN
    return model


def ox_wagon(shell):
    """The ox wagon: a plank bed on an iron axle, raked stakes with rails, a driver's seat, shafts, and a carpet for a roof."""
    model = Joiner(seed=31, vary=.12)
    for step in range(9):
        left = 4 + 17 * step
        model.box("plank", (left, 1, 14.5), (left + 16.4, 219, 19.5), 1, bevel=.8, stations=4)
        model.rivets("iron", [(left + side, y, 19.6) for side in (4, 12.4) for y in (9, 110, 211)], (0, 0, 1), .9)
    for x in (2.5, 157.5):
        model.box("oldwood", (x - 2.5, 0, 0), (x + 2.5, 220, 20.6), 1, bevel=.9, stations=4)
    for y in (3, 74, 146, 217):
        model.box("oldwood", (5, y - 3, .5), (155, y + 3, 14), 0, bevel=.8)
    stakes(model)
    model.add("iron", sweep([(-29, 105, -6), (5, 105, -6), (80, 105, -7), (155, 105, -6), (169, 105, -6)], 4.2, 10, (.4, 72.0)))
    for x in (12, 148):
        model.box("oldwood", (x - 5, 97, -10), (x + 5, 113, .6), 1, bevel=.8)
    seat(model)
    for x, end in ((35, 46), (127, 140)):
        path = [(x, 205, 9), (x, 232, 9), ((x + end) / 2, 320, 9.5), (end, 408, 12), (end + .6, 416, 13)]
        model.add("oldwood", sweep(path, (4.4, 4.4, 3.9, 3.3, 2.4), 10, (.35, 72.0), turned=True))
        for y in (224, 402):
            model.add("iron", lathe((x + (end - x) * (y - 205) / 205, y, 9 + (3 if y > 300 else 0)), (0, 1, .02), ((-3, 3), (-3, 4.9), (3, 4.9), (3, 3)), 12))
    for low, high in (((13, 175, 20), (9, 180, 131)), ((151, 175, 20), (152, 175, 131)), ((-1, 2, 80), (-5, -1, 159)), ((162, 2, 80), (167, 1, 159))):
        model.add("iron", sweep([low, high], 2.3, 9, (.3, 72.0)))
        model.rivets("iron", [high], (0, 0, 1), 3.4)
    leaning(model)
    top = canopy(shell.on("138_3", "44_7"), (CORNER, LEAN))
    for skin, parts in top.rows.items():
        model.rows.setdefault(skin, []).extend(parts)
    return model


def stakes(model):
    """The four raked corner stakes, the side and tail rails between them, and the rope that lashes each joint."""
    corners = (((16, 15, 19), (-4, 1, 83)), ((16, 147, 19), (-4, 147, 83)), ((146, 15, 19), (165, 1, 83)), ((146, 147, 19), (166, 147, 83)))
    for low, high in corners:
        model.board("oldwood", low, high, 10, 9.4, up=(0, 1, 0), bevel=1.2, taper=.92, stations=3, worn=.5)
        way = np.subtract(high, low) / np.linalg.norm(np.subtract(high, low))
        for lift in (31, 34, 37):
            model.add("cord", lathe(np.array(low) + lift * way, way, ((-1.4, 6), (0, 7.3), (1.4, 6)), 8, (.6, 20.0)))
    for start, end in (((5.5, 9, 53), (5.5, 150, 53)), ((157, 9, 53), (157, 150, 53)), ((8, 7.5, 53), (154, 7.5, 53))):
        up = (0, 0, 1)
        model.board("oldwood", start, end, 4.2, 10.5, up=up, bevel=.9, stations=3, worn=.5)


def seat(model):
    """The driver's bench: an iron bracket, two boards to sit on, and a raked back of four."""
    for x in (70, 92):
        model.add("iron", sweep([(x, 200, 19), (x, 203, 32), (x, 211, 38.5), (x, 220, 39)], 1.9, 8, (.3, 60.0)))
        model.board("oldwood", (x, 200, 38), (x, 188, 83), 4, 2.6, up=(0, 1, .2), bevel=.5)
    for y in (202.5, 216):
        model.box("plank", (57, y - 6.4, 38.5), (105, y + 6.4, 42), 0, bevel=.6)
    for step in range(4):
        low = 44 + 9.8 * step
        model.board("plank", (52, 199.5 - .265 * (low - 38), low + 4.6), (110, 199.5 - .265 * (low - 38), low + 4.6), 2.4, 9.2, bevel=.6)
