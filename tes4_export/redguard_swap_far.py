"""The distant meshes of the scenery made from Skyrim's cliffs.

Skyrim has none for most of these pieces. Each gets three, about as fine as the ones it gives its mountain cliffs, shaded
as the real rock is.
See: docs/commentary/assets_redguard_visual_overhaul.md#cliffs-far
"""
import numpy as np
from scipy.spatial import cKDTree

from asset_convert.lod.lod_far_gen import write_shape_geometry
from asset_convert.lod.mesh_decimate import qem_decimate
from asset_convert.nif.render_shapes import diffuse_of, points_of, replace_geometry, shapes_of, triangles_of, uv_of
from asset_convert.nif.sse_nif import read_nif

from .redguard_swap_strata import ROCK

#: How many points each distance's mesh keeps, by the end of its name.
POINTS = {'_far': 400, '_far8': 130, '_far16': 40}
#: The mean light of the rock's vertex colors, which no distant mesh keeps.
SHADE = .68
#: How far a point may move, as a share of the piece's size, and how many of its normals make a distant one.
MOVE, NORMALS = .25, 8


def far_meshes(raw: bytes, finish) -> dict:
    """{end of the name: NIF} of the piece `raw`; `finish` gives the shapes left of it their texture, darker by `SHADE`."""
    out = {}
    for suffix, points in POINTS.items():
        shapes = [shape for shape in shapes_of(read_nif(raw)) if ROCK in diffuse_of(shape)]
        out[suffix] = replace_geometry(raw, finish(reduced(shapes, points)))
    return out


def reduced(shapes: list, points: int) -> list:
    """The `shapes` brought down to about `points` points together, with the rock's own normals; the ones that are left."""
    first = np.cumsum([0] + [len(points_of(shape)) for shape in shapes])
    old = np.vstack([points_of(shape) for shape in shapes])
    normals = np.array([(n.x, n.y, n.z) for shape in shapes for n in shape.data.normals])
    faces = np.vstack([triangles_of(shape) + start for shape, start in zip(shapes, first)])
    which = np.repeat(np.arange(len(shapes)), [len(triangles_of(shape)) for shape in shapes])
    spots, faces, uv, which = qem_decimate(old.astype(np.float32), faces.astype(np.int32),
                                           np.vstack([uv_of(shape) for shape in shapes]).astype(np.float32),
                                           points, MOVE, tri_mat=which.astype(np.int32))
    shaded = normals[cKDTree(old).query(spots, NORMALS)[1]].mean(1)
    shaded /= np.maximum(np.linalg.norm(shaded, axis=1, keepdims=True), 1e-6)
    return [shape for i, shape in enumerate(shapes) if write_shape_geometry(shape, spots, faces[which == i], uv, shaded)]
