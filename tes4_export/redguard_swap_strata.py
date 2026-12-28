"""Skyrim's cliffs as layered sandstone: the rock's triangles with the overhaul's own pictures laid on them by height.

The beds run level round every rock, whichever way it is turned; what lies flat shows the plain face of a bed.
See: docs/commentary/assets_redguard_visual_overhaul.md#sandstone
"""
from pathlib import Path

import numpy as np

from asset_convert.nif.render_shapes import diffuse_of, points_of, triangles_of
from asset_convert.nif.shape_export import build_shape, lighting

#: What marks the rock's own texture: the other shapes are dirt and pebbles blended over it.
ROCK = 'mountainslab'
#: The pictures: beds seen from the side, the face of one from above, and the beds as they look from afar.
FOLDER, SIDE, FLAT, FAR = Path('textures/redguard/scenery'), 'sandstone', 'sandstone_flat', 'sandstone_far'
#: Units a repeat of the pictures covers, by the start of the mesh's name: mountains stand at a third of their size.
REPEATS = {'rockcliff': 520.0, 'rockl': 400.0, 'mountain': 1500.0}
#: How far up a triangle faces to count as flat, and how far the beds swell (in repeats) over how many repeats.
LEVEL, SWELL, WAVE = .8, .035, 1.7
#: Glossiness and specular strength of dry stone.
DULL = (20.0, .25)


def layered(shapes: list, name: str, far: bool = False) -> list:
    """The rock among `shapes` of the mesh `name` as sandstone, the others as they are; `far` puts it all on one picture."""
    repeat = next(size for start, size in REPEATS.items() if name.startswith(start))
    out = [shape for shape in shapes if ROCK not in diffuse_of(shape)]
    rows = np.concatenate([corners(shape) for shape in shapes if ROCK in diffuse_of(shape)])
    uv, flat = laid(rows[..., :3], repeat)
    rows[..., 6:8] = uv
    parts, width = ([(FAR, np.ones(len(rows), bool))], 8) if far else ([(SIDE, ~flat), (FLAT, flat)], 11)
    for stem, own in parts:
        if own.any():
            points, index = np.unique(rows[own][..., :width].reshape(-1, width).round(5), axis=0, return_inverse=True)
            payload = {'verts': points.tolist(), 'tris': index.reshape(-1, 3).tolist()}
            out.append(build_shape(f'{name}_{stem}', payload, lighting(FOLDER, stem, False, *DULL)))
    return out


def corners(shape):
    """The (n, 3, 11) corner rows of a shape's triangles: place, normal, room for the texture's place, light."""
    data, count = shape.data, shape.data.num_vertices
    light = [(c.r, c.g, c.b) for c in data.vertex_colors] if data.has_vertex_colors else np.ones((count, 3))
    rows = np.column_stack([points_of(shape), [(n.x, n.y, n.z) for n in data.normals], np.zeros((count, 2)), light])
    rows = rows[triangles_of(shape)]
    return rows[np.linalg.norm(facing(rows[..., :3].round(5)), axis=1) > 1e-2]


def facing(points):
    """The ways (n, 3, 3) triangles face, as long as twice their area."""
    return np.cross(points[:, 1] - points[:, 0], points[:, 2] - points[:, 0])


def laid(points, repeat: float):
    """((n, 3, 2) texture places, which are flat) of (n, 3, 3) triangles: beds by height, or the ground plan where flat."""
    way = facing(points)
    way = np.abs(way / np.linalg.norm(way, axis=1, keepdims=True))
    x, y, z = np.moveaxis(points / repeat, -1, 0)
    flat, swell = way[:, 2] > LEVEL, SWELL * (np.sin(x * 2 * np.pi / WAVE + 1) + np.sin(y * 2 * np.pi / WAVE))
    side = np.stack([np.where((way[:, 0] > way[:, 1])[:, None], y, x), -(z + swell)], -1)
    return np.where(flat[:, None, None], np.stack([x, y], -1), side), flat
