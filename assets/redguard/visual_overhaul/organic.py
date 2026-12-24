"""Grown things: bones, horns, branches and roots lofted through a few cross-sections, uneven all over."""
import numpy as np

from joinery import loft
from refine import unit


def tusk(model, skin, stations, sides=14, seed=0, lump=.05):
    """A bone through `stations` ((x, y, z), half thickness, half width, way across), uneven all over."""
    rng, turn, loops = np.random.default_rng(seed), 2 * np.pi * np.arange(sides) / sides, []
    path = np.array([station[0] for station in stations], float)
    ahead = unit(np.gradient(path, axis=0))
    waves = [(rng.uniform(0, 6), rng.uniform(.6, 1.9), n) for n in (2, 3, 5)]
    for i, (_, thick, wide, across) in enumerate(stations):
        side = unit(np.asarray(across, float) - ahead[i] * (np.asarray(across, float) @ ahead[i]))
        up = np.cross(side, ahead[i])
        rough = 1 + lump * sum(np.sin(n * turn + start + speed * i) for start, speed, n in waves) / 2
        loops.append(path[i] + (wide * rough * np.cos(turn))[:, None] * side + (thick * rough * np.sin(turn))[:, None] * up)
    model.lay(skin, loft, np.array(loops), crease=50.0, tile=2.2 * max(station[2] for station in stations) + 60)


def finer(stations, across, count):
    """`count` stations along the curve through a few ((place), thickness, width)."""
    places = np.array([place for place, *_ in stations], float)
    at = np.r_[0, np.cumsum(np.linalg.norm(np.diff(places, axis=0), axis=1))]
    fine = np.linspace(0, at[-1], count)
    curve = np.column_stack([smooth(at, places[:, axis], fine) for axis in range(3)])
    sizes = np.array([sizes for _, *sizes in stations], float)
    return [(spot, *(np.interp(where, at, sizes[:, k]) for k in (0, 1)), across) for spot, where in zip(curve, fine)], at


def smooth(at, values, fine):
    """A soft curve through `values`."""
    slope = np.gradient(values, at)
    i = np.clip(np.searchsorted(at, fine) - 1, 0, len(at) - 2)
    wide = at[i + 1] - at[i]
    t = (fine - at[i]) / wide
    return (2 * t ** 3 - 3 * t ** 2 + 1) * values[i] + (t ** 3 - 2 * t ** 2 + t) * wide * slope[i] + (3 * t ** 2 - 2 * t ** 3) * values[i + 1] + (t ** 3 - t ** 2) * wide * slope[i + 1]


def squared(sides, power=.5):
    """(across, up) places -1..1 round a rounded square; a lower `power` is squarer."""
    turn = 2 * np.pi * (np.arange(sides) + .5) / sides
    return tuple(np.sign(t) * np.abs(t) ** power for t in (np.cos(turn), np.sin(turn)))


def through(corners, u, v):
    """Loops through sections of 4 corners (upper left, upper right, lower ones back) at `u`, `v` in -1..1."""
    share = ((1 - u) * (1 + v) / 4, (1 + u) * (1 + v) / 4, (1 + u) * (1 - v) / 4, (1 - u) * (1 - v) / 4)
    return sum(corners[:, None, k] * share[k][..., None] for k in range(4))
