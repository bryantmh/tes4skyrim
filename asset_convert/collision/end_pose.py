"""Whether an animated object carries people: does a point stand on its collision once a clip has run?

See: docs/commentary/tes5_import_navmesh.md#a-path-toggle-that-is-a-floor
"""

import numpy as np

from asset_convert.collision.collision_extract import TES4_HAVOK_TO_GAME, body_points
from asset_convert.collision.door_geometry import end_pose, node_local

#: How far a walking surface may lie below or above an authored path point, which floats over the floor.
_BELOW, _ABOVE = 96.0, 16.0

#: Half the room an actor needs: the surface must reach this far round the point, or it is a sunken wall's edge.
_ROOM = 24.0

#: Share of an object's linked points that must stand on it: strays of a door or gate stay under a sixth.
_SHARE = 0.25

_PROBES = ((0.0, 0.0), (_ROOM, 0.0), (-_ROOM, 0.0), (0.0, _ROOM), (0.0, -_ROOM))


def _name(node) -> str:
    name = getattr(node, 'name', b'')
    return name.decode('latin1') if isinstance(name, bytes) else str(name)


def _collect(node, frame, pose, out) -> None:
    """Append the triangles of every collision body under `node`, placed by `pose`; `frame` is the parent's (R, T, s)."""
    R, T, s = frame
    lr, lt = node_local(node, pose.get(_name(node)))
    T = T + R @ (np.asarray(lt, float) * s)
    R = R @ np.asarray(lr, float)
    s *= getattr(node, 'scale', 1.0) or 1.0
    body = getattr(getattr(node, 'collision_object', None), 'body', None)
    points = body_points(body, TES4_HAVOK_TO_GAME) if body is not None else []
    if points:
        out.append((np.asarray(points, float) * s @ R.T + T).reshape(-1, 3, 3))
    for child in getattr(node, 'children', None) or []:
        if child is not None:
            _collect(child, (R, T, s), pose, out)


def _heights(tris, x: float, y: float):
    """The heights of every triangle over (x, y)."""
    a, b, c = tris[:, 0], tris[:, 1], tris[:, 2]
    det = (b[:, 1] - c[:, 1]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 1] - c[:, 1])
    flat = np.abs(det) > 1e-6
    a, b, c, det = a[flat], b[flat], c[flat], det[flat]
    u = ((b[:, 1] - c[:, 1]) * (x - c[:, 0]) + (c[:, 0] - b[:, 0]) * (y - c[:, 1])) / det
    v = ((c[:, 1] - a[:, 1]) * (x - c[:, 0]) + (a[:, 0] - c[:, 0]) * (y - c[:, 1])) / det
    w = 1.0 - u - v
    inside = (u >= 0) & (v >= 0) & (w >= 0)
    return (u * a[:, 2] + v * b[:, 2] + w * c[:, 2])[inside]


def _stands_on(tris, point) -> bool:
    """True when the surface lies under `point` with an actor's room round it."""
    x, y, z = point
    return all(np.any((h >= z - _BELOW) & (h <= z + _ABOVE))
               for h in (_heights(tris, x + dx, y + dy) for dx, dy in _PROBES))


def carries(data, points) -> bool:
    """True when `_SHARE` of `points` (the model's own space) stand on the TES4 mesh `data` at the end of one of its clips."""
    for seq in (b for b in data.blocks if type(b).__name__ == 'NiControllerSequence'):
        out, pose = [], end_pose(seq)
        for root in data.roots:
            _collect(root, (np.eye(3), np.zeros(3), 1.0), pose, out)
        if out:
            tris = np.concatenate(out)
            if sum(_stands_on(tris, p) for p in points) >= _SHARE * len(points):
                return True
    return False
