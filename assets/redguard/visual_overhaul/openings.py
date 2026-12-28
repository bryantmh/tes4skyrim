"""Windows and arches in doors: round iron bars, the boards framing an opening, and boards cut to a door's outline."""
import numpy as np
from shapely.geometry import Polygon, box as rectangle
from shapely.ops import unary_union

from joinery import box, shaped
from parts import sweep


def bar(model, middle, low, high, radius=2.7, collars=(0.0, .5, 1.0)):
    """One hammered iron bar standing at `middle` (x, y) from `low` to `high`, with `collars` at shares of its height."""
    path = np.column_stack([np.tile(np.asarray(middle, float), (9, 1)), np.linspace(low - 1, high + 1, 9)])
    model.add("iron", sweep(path, radius + .12 * np.sin(np.arange(9) * 2.1 + sum(middle)), 8, (.5, 60.0)))
    for share in collars:
        ring = path[:3].copy()
        ring[:, 2] = low + 2 + share * (high - low - 4) + np.array((-2, 0, 2))
        model.add("iron", sweep(ring, np.array((1.33, 1.55, 1.33)) * radius, 8, (.5, 30.0)))


def barred(model, spots, hole, faces, thin, skin):
    """Bars at the (n,) `spots` across an opening (`hole`: low, high), a crossbar, and boards framing it on both `faces`."""
    (low, high), wide = hole, 1 - thin
    middle = np.full(3, (low[thin] + high[thin]) / 2)
    for spot in spots:
        middle[wide] = spot
        bar(model, middle[:2], low[2], high[2])
    path = np.tile(middle, (9, 1))
    path[:, wide], path[:, 2] = np.linspace(low[wide], high[wide], 9), (low[2] + high[2]) / 2
    model.add("iron", sweep(path, 1.7, 6, (.5, 60.0)))
    casing(model, hole, faces, thin, skin)


def casing(model, hole, faces, thin, skin):
    """The four boards that frame an opening (`hole`: low, high), standing out of both `faces` of the door."""
    wide = 1 - thin
    for axis, side, reach in ((wide, 0, 0.0), (wide, 1, 0.0), (2, 0, 4.5), (2, 1, 4.5)):
        start, end = (np.array(corner, float) for corner in hole)
        start[thin], end[thin] = faces
        edge, other = hole[side][axis], 2 if axis == wide else wide
        start[axis], end[axis] = (edge - 1, edge + 5) if side else (edge - 5, edge + 1)
        start[other], end[other] = hole[0][other] - reach, hole[1][other] + reach
        model.add(skin, box(start, end, other, bevel=1.1, seed=3 * axis + side, tile=130.0))


def outline_of(shell, axis=0):
    """The outline of a door seen along `axis`, as a polygon with its openings."""
    flat = shell.points[shell.faces][:, :, [i for i in range(3) if i != axis]]
    whole = unary_union([Polygon(face).buffer(.05, join_style=2) for face in flat if Polygon(face).area > .01])
    return whole.buffer(-.05, join_style=2).simplify(.4)


def parts_of(shape):
    """The simple outlines a polygon or several of them are made of."""
    return [np.array(one.exterior.coords)[:-1] for one in getattr(shape, "geoms", [shape]) if one.geom_type == "Polygon" and one.area > 1]


def planked(model, skin, shape, across, low, high, gap=.6, **how):
    """Upright planks from `low` to `high` on x cut to the (y, z) polygon `shape` at the places `across`."""
    for number, (left, right) in enumerate(zip(across, across[1:])):
        for ring in parts_of(shape.intersection(rectangle(left + gap / 2, -1e4, right - gap / 2, 1e4))):
            model.lay(skin, shaped, ring, low + .35 * (number % 2), high - .5 * (number % 3), 0, upright=True, **how)


def rimmed(model, skin, ring, wide, low, high, **how):
    """Mitered boards `wide` across along each side of the convex polygon `ring`: inside it, or outside when negative."""
    ring = np.array(ring.exterior.coords)[:-1]
    ways = np.roll(ring, -1, 0) - ring
    area = (ring[:, 0] * np.roll(ring[:, 1], -1) - ring[:, 1] * np.roll(ring[:, 0], -1)).sum()
    inward = np.sign(area) * np.column_stack([-ways[:, 1], ways[:, 0]]) / np.linalg.norm(ways, axis=1)[:, None]
    before = np.roll(inward, 1, 0)
    inner = ring + wide * (inward + before) / (1 + (inward * before).sum(1))[:, None]
    for i, way in enumerate(ways):
        after = (i + 1) % len(ring)
        if np.linalg.norm(way) > 3:
            model.lay(skin, shaped, (ring[i], ring[after], inner[after], inner[i]), low, high, 0, upright=abs(way[1]) > abs(way[0]), **how)
