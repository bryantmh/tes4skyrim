"""What is solid of the two heads of the palace's drawbridge, and how their models stand in the world.

The source stands each head on a foot before the wall. It goes: the wall runs on under the head, which grows out of it as a corbel.
`stonework.py` lays the stones that are seen.
See: docs/commentary/assets_redguard_visual_overhaul.md#bridge
"""
from dataclasses import replace

import numpy as np

from refine import unit

#: {model: (the wall it stands on, its place in the world, its turn about z in half circles)}.
HEADS = {"pebkbrbs": ("palace", (10896.0, 11620.0, 1548.0), 1), "peftbrbs": ("city", (10896.0, 10501.0, 1325.0), 0)}
#: What reaches below this height is the foot, and the place, across and up, where the city's foot met its corbel.
FOOT, KNEE = 1000.0, (10757.0, 1321.0)
#: The corbel's half width, its middle, and the place inside the city's wall it starts from, in line with its upper part.
SIDE, MIDDLE, ROOT = 224.0, 10896.0, (10656.0, 1119.0)


def in_world(points, name):
    """The (n, 3) `points` of a head's model where they stand in the world."""
    _, at, half = HEADS[name]
    return points * ((-1, -1, 1) if half else (1, 1, 1)) + at


def placed_back(rows, name):
    """World `rows` (places, and normals after them where there are any) as the model of the head `name` holds them."""
    _, at, half = HEADS[name]
    turn, out = np.array((-1, -1, 1) if half else (1, 1, 1)), rows.copy()
    out[:, :3] = (rows[:, :3] - at) * turn
    out[:, 3:6] = rows[:, 3:6] * (turn if rows.shape[1] > 3 else 1)
    return out


def corbel():
    """[(3, 3)] triangles that carry the city's head from its wall up to its knee, faced outward."""
    left, right = MIDDLE - SIDE, MIDDLE + SIDE
    low, high = [np.array([(x, *place) for x in (left, right)]) for place in (ROOT, KNEE)]
    heel = [np.array((x, 10501.0, 1325.0)) for x in (left, right)]
    return [np.array(tri) for tri in ((low[0], high[1], low[1]), (low[0], high[0], high[1]),
                                      (low[0], heel[0], high[0]), (low[1], high[1], heel[1]))]


def head(shell, name, make):
    """What is solid of one head, in the world's places; `make` gives an empty model."""
    world = replace(shell, points=in_world(shell.points, name))
    corners = world.points[world.faces]
    corners = corners[corners[..., 2].min(1) > FOOT]
    if name == "peftbrbs":
        corners = np.concatenate([corners, corbel()])
    looks = unit(np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]))
    model = make()
    model.add("solid", np.column_stack([corners.reshape(-1, 3), np.repeat(looks, 3, 0), np.zeros((3 * len(corners), 2))]))
    return model
