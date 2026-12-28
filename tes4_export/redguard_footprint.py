"""Where the player stands on a scripted object: the outline of its model from above, and the heights of its floors.

Redguard's S_PlayerStand tests the model under Cyrus's feet. The catacombs' four pressure plates are triangles set edge
to edge, so the middle of one lies in its neighbor's bounding box.
See: docs/commentary/tes4_export_redguard.md#standing-on
"""

import math

from .redguard_scene import skyrim_angles, skyrim_matrix, to_skyrim_dir, transform

#: A corner nearer than this to the line between its neighbors adds nothing to the outline.
STRAIGHT = 1.0
#: The upward part of a face's unit normal, at least, for the player to stand on it (Skyrim walks up to 50 degrees).
WALKABLE = 0.6
#: Floors no further apart than this are one band: TMRgSoup allows the feet 32 below a band and 48 above it.
BAND_GAP = 80.0
#: Outlines sharing less than this only touch: a bridge's spans, the catacombs' plates 17 apart.
OVERLAP = 16.0


def _turn(a: tuple, b: tuple, c: tuple) -> float:
    """Twice the signed area of a, b, c: above 0 when they turn left."""
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _half(points: list) -> list:
    """One side of the hull of points in order, without corners that are almost straight."""
    out = []
    for p in points:
        while len(out) > 1 and _turn(out[-2], out[-1], p) <= STRAIGHT * math.dist(out[-2], p):
            out.pop()
        out.append(p)
    return out[:-1]


def hull(points) -> list:
    """The convex outline of (x, y) points, counterclockwise."""
    ordered = sorted(set(points))
    return _half(ordered) + _half(ordered[::-1])


def _unturned(model, rotation) -> list:
    """`model`'s points round its origin, posed at `rotation` with its heading taken off."""
    yaw = skyrim_angles(skyrim_matrix(rotation))[2]
    c, s = math.cos(yaw), math.sin(yaw)
    posed = [to_skyrim_dir(transform(v, rotation)) for v in model.vertices]
    return [(x * c - y * s, x * s + y * c, z) for x, y, z in posed]


def box(model, rotation) -> list:
    """The middle x and y, the top, and half the width and depth of `model` round its origin, its heading taken off."""
    (x0, y0, _), (x1, y1, top) = [tuple(f(axis) for axis in zip(*_unturned(model, rotation))) for f in (min, max)]
    return [(x0 + x1) / 2, (y0 + y1) / 2, top, (x1 - x0) / 2, (y1 - y0) / 2]


def footprint(model, rotation) -> list:
    """`model`'s outline round its origin (x, y, x, y...), its heading taken off; empty without area."""
    corners = hull((round(x, 1), round(y, 1)) for x, y, _ in _unturned(model, rotation))
    return [v for corner in corners for v in corner] if len(corners) > 2 else []


def floors(model, rotation) -> list:
    """The heights over `model`'s origin that one stands at on it, posed at `rotation`: low, high, low, high...,
    lowest band first. Empty for a model with no face that points up."""
    posed = [to_skyrim_dir(transform(v, rotation)) for v in model.vertices]
    spans = sorted((min(p[2] for p in face), max(p[2] for p in face)) for face in
                   ([posed[i] for i in f.vertices] for f in model.faces) if _upward(face) >= WALKABLE)
    bands = []
    for low, high in spans:
        if bands and low - bands[-1][1] <= BAND_GAP:
            bands[-1][1] = max(bands[-1][1], high)
        else:
            bands.append([low, high])
    return [v for band in bands for v in band]


def heights(model, rotation) -> list:
    """The lowest and highest point of `model` over its origin, posed at `rotation`."""
    tall = [p[2] for p in _unturned(model, rotation)]
    return [min(tall), max(tall)]


def seen_from_above(model, position, rotation) -> list:
    """The convex outline of `model` in the world, posed at `rotation` at `position`: (x, y) corners."""
    x, y, _ = to_skyrim_dir(position)
    posed = (to_skyrim_dir(transform(v, rotation)) for v in model.vertices)
    return hull((round(x + p[0], 1), round(y + p[1], 1)) for p in posed)


def lies_over(small: list, large: list) -> bool:
    """Whether the outline `small`, of less area, reaches `OVERLAP` or more into the outline `large`."""
    if len(small) < 3 or len(large) < 3 or _area(small) >= _area(large):
        return False
    return _reaches(small, large) and _reaches(large, small)


def _reaches(outline: list, into: list) -> bool:
    """Whether some corner of `outline` lies `OVERLAP` or more inside each side of the convex outline `into`."""
    return all(max(_turn(a, b, p) for p in outline) >= OVERLAP * math.dist(a, b) for a, b in zip(into, into[1:] + into[:1]))


def _area(outline: list) -> float:
    """The area of a convex outline."""
    return sum(_turn(outline[0], b, c) for b, c in zip(outline[1:], outline[2:])) / 2


def _upward(face: list) -> float:
    """The z of a face's unit normal (Newell's sum); 0 for a face without area."""
    pairs = list(zip(face, face[1:] + face[:1]))
    normal = [sum((a[i] - b[i]) * (a[j] + b[j]) for a, b in pairs) for i, j in ((1, 2), (2, 0), (0, 1))]
    length = math.hypot(*normal)
    return normal[2] / length if length else 0.0
