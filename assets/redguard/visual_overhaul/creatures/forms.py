"""Animal shapes: bodies lofted through measured cross-sections, fins, feathers, beaks and eyes, as rows of face corners.

Every shape is colored by a function of its points, multiplied into the pale skins of `coats.py`.
"""
import numpy as np

from cage_sculpt import spline
from parts import circle, moving_frames, runs, sheet, sweep
from refine import unit


def smooth(line, count):
    """`count` rows evenly spread along the smooth curve through the rows of `line`, whose first three are its place."""
    fine = spline(np.asarray(line, float), steps=12)
    place = runs(fine[:, :3])
    even = np.linspace(0, place[-1], count)
    return np.column_stack([np.interp(even, place, column) for column in fine.T])


def outward(rows, middle):
    """`rows` facing away from `middle` (one point per row), turned round when most face it."""
    if np.einsum("ij,ij->i", rows[:, 3:6], rows[:, :3] - middle).mean() > 0:
        return rows
    tris = rows.reshape(-1, 3, 8)[:, ::-1].copy()
    tris[:, :, 3:6] *= -1
    return tris.reshape(-1, 8)


def body(stations, count=48, sides=24, up=(0, 0, 1), tile=(2.0, 30.0), square=2.0):
    """A closed body through `stations`: (x, y, z, half width, height above, depth below), seen with `up` on top.

    `square` above 2 fills the cross-section out toward a box; `tile` is (repeats around, length of one along).
    """
    line = smooth(stations, count)
    path, wide, high, low = line[:, :3], line[:, 3], line[:, 4], line[:, 5]
    side, above = moving_frames(path, up)
    turn = circle(sides)
    turn = np.sign(turn) * np.abs(turn) ** (2 / square)
    lift = np.where(turn[None, :, 1] > 0, high[:, None], low[:, None]) * turn[None, :, 1]
    points = path[:, None] + (wide[:, None] * turn[None, :, 0])[..., None] * side[:, None] + lift[..., None] * above[:, None]
    uv = np.dstack(np.broadcast_arrays(np.linspace(0, tile[0], sides + 1)[None], (runs(path) / tile[1])[:, None]))
    rows = sheet(points, uv)
    return outward(rows, path[np.abs(rows[:, None, :3] - path[None]).sum(2).argmin(1)])


def foil(front, back, thick, spans=18, chords=12, tile=20.0):
    """A closed fin or wing between a `front` and a `back` edge, `thick` at its root and thinning to its tip."""
    front, back = smooth(front, spans), smooth(back, spans)
    turn = np.linspace(0, 2 * np.pi, 2 * chords + 1)
    along = (1 - np.cos(turn)) / 2
    middle = (front + back) / 2
    way = unit(np.gradient(middle, axis=0))
    normal = unit(np.cross(way, back - front + 1e-6 * way))
    normal[np.linalg.norm(back - front, axis=1) < 1e-3] = normal[len(normal) // 2]
    fade = np.linspace(1, .12, spans)[:, None] * thick
    profile = 1.6 * np.sqrt(along) * (1 - along) ** .8 * np.sign(np.sin(turn) + 1e-12)
    points = front[:, None] + along[None, :, None] * (back - front)[:, None] + (fade * profile)[..., None] * normal[:, None]
    chord = np.linalg.norm(back - front, axis=1)[:, None]
    uv = np.dstack(np.broadcast_arrays(along[None] * chord / tile, (runs(middle) / tile)[:, None]))
    rows = sheet(points, uv)
    return outward(rows, middle[np.abs(rows[:, None, :3] - middle[None]).sum(2).argmin(1)])


def feather(root, tip, wide, normal, bow=.06, steps=7, sweep_back=0.0):
    """One feather from `root` to `tip`, `wide` across, its broad side facing `normal`; the vane bows and rounds off."""
    root, tip = np.asarray(root, float), np.asarray(tip, float)
    t = np.linspace(0, 1, steps)
    way, size = unit(tip - root), np.linalg.norm(tip - root)
    face = unit(np.asarray(normal, float) - way * (np.asarray(normal, float) @ way))
    across = np.cross(way, face)
    middle = root + np.outer(t, tip - root) + np.outer(size * bow * 4 * t * (1 - t), face)
    middle += np.outer(size * sweep_back * t ** 2, across)
    half = wide / 2 * np.clip(.55 + 1.1 * t, 0, 1) * np.sqrt(np.clip(1 - np.maximum(t - .72, 0) ** 2 / .0785, 0, 1))
    span = np.array((-1, -.5, 0, .5, 1.0))
    points = middle[:, None] + (half[:, None] * span)[..., None] * across
    points -= (np.abs(span)[None] * half[:, None] * .18)[..., None] * face
    uv = np.dstack(np.broadcast_arrays((span * .5 + .5)[None], t[:, None]))
    rows = sheet(points, uv)
    return rows if rows[:, 3:6].mean(0) @ face > 0 else outward(rows, rows[:, :3] - face)


def ball(center, radii, sides=14):
    """An eye, a snout tip or a knuckle."""
    turn = np.linspace(-np.pi / 2, np.pi / 2, sides // 2 + 2)
    ring = circle(sides)
    points = np.stack(np.broadcast_arrays(np.cos(turn)[:, None] * ring[None, :, 0], np.cos(turn)[:, None] * ring[None, :, 1],
                                          np.sin(turn)[:, None]), -1) * np.asarray(radii, float) + center
    uv = np.dstack(np.broadcast_arrays(np.linspace(0, 1, sides + 1)[None], np.linspace(0, 1, len(turn))[:, None]))
    return outward(sheet(points, uv), np.asarray(center, float))


def rod(points, radii, sides=8, tile=(1.0, 12.0), count=16):
    """A round limb, spine or claw along the smooth curve through `points`."""
    line = smooth(np.column_stack([points, np.broadcast_to(radii, len(points))]), count)
    return sweep(line[:, :3], line[:, 3], sides, tile)


def mirrored(rows):
    """`rows` on the other side of x = 0."""
    tris = rows.reshape(-1, 3, 8)[:, ::-1].copy()
    tris[:, :, (0, 3)] *= -1
    return tris.reshape(-1, 8)


def both(model, skin, rows, tint):
    """Add `rows` and their mirror image."""
    model.add(skin, rows, tint(rows) if callable(tint) else tint)
    other = mirrored(rows)
    model.add(skin, other, tint(other) if callable(tint) else tint)


def mix(first, second, amount):
    """Per-row colors between two, by `amount` 0..1."""
    amount = np.clip(amount, 0, 1)[:, None]
    return np.asarray(first, float) * (1 - amount) + np.asarray(second, float) * amount


def ramp(low, high, value):
    """0 at `low`, 1 at `high`, smooth between."""
    t = np.clip((value - low) / (high - low), 0, 1)
    return t * t * (3 - 2 * t)


def mottle(points, size, seed=0):
    """Soft blotches about `size` units across, roughly -1..1."""
    ways = np.random.default_rng(seed).normal(size=(9, 4))
    total = sum(np.sin(points @ (way[:3] / np.linalg.norm(way[:3])) * 2 * np.pi / size * 1.3 ** (i / 2) + 9 * way[3])
                for i, way in enumerate(ways))
    return total / 4.5
