"""Placed water as Skyrim's own stream meshes carry it: a water-shaded surface and the volume that wets what enters it.

Every flag and constant is TundraStreamStraight01WaterA.nif's. The surface names no texture: its activator's water type
draws it, and the water runs along the mesh's V coordinate.
See: docs/commentary/tes4_export_redguard.md#streams
"""

import io
from dataclasses import dataclass

import numpy as np

from .nifcore import NifFormat

SKYRIM_VERSION, USER_VERSION, USER_VERSION_2 = 0x14020007, 12, 83
ENDIAN_LITTLE = 1
HAVOK_SCALE = 69.99125
ROOT_FLAGS, NODE_FLAGS = 2062, 14
#: BSXFlags: havok and external emittance.
BSX_FLAGS = 130
#: Havok material, collision layer (water) and convex radius of the water volume.
WATER_MATERIAL, WATER_LAYER, BOX_RADIUS = 1024582599, 11, 0.1
#: Collision object flags of a phantom that reports what enters it.
PHANTOM_FLAGS = 129
STATIC_MESH = 0x4000
#: BSWaterShaderProperty water_direction: along the mesh's V coordinate with its depth in the vertices' alpha, or still.
FLOWING, STILL = 3, 0


@dataclass
class Surface:
    """A water surface: vertex arrays (n x 3 points, n x 2 UVs, n opacities, flowing water's depth), triangles facing up, and the water's
    volume as (center x, y, top z, half width, half length, depth) boxes."""
    points: np.ndarray
    uvs: np.ndarray
    alpha: np.ndarray
    triangles: np.ndarray
    boxes: list
    flowing: bool = True


def water_nif(surface: Surface) -> bytes:
    """Skyrim NIF bytes of `surface`."""
    root = skyrim_root(b'RGWater', BSX_FLAGS)
    if surface.boxes:
        root.collision_object = _volume(root, surface.boxes)
    node = NifFormat.BSMultiBoundNode()
    node.flags, node.unknown_int = NODE_FLAGS, 1
    node.multi_bound = _bound(surface.points)
    node.add_child(_shape(surface))
    root.add_child(node)
    return nif_bytes(root)


def volume_nif(box: tuple) -> bytes:
    """Skyrim NIF bytes of one box of water with no surface; the water's level is where its reference stands.

    Its empty child is needed: the game reads a placed water's first child unchecked, and crashes when there is none.
    """
    root = skyrim_root(b'RGWater', BSX_FLAGS)
    root.collision_object = _volume(root, [box])
    root.add_child(NifFormat.NiNode())
    return nif_bytes(root)


def skyrim_root(name: bytes, bsx_flags: int):
    """A BSFadeNode with its BSXFlags."""
    root = NifFormat.BSFadeNode()
    root.name, root.flags = name, ROOT_FLAGS
    bsx = NifFormat.BSXFlags()
    bsx.name, bsx.integer_data = b'BSX', bsx_flags
    root.add_extra_data(bsx)
    return root


def nif_bytes(root) -> bytes:
    """The Skyrim NIF file whose tree `root` is."""
    data = NifFormat.Data(version=SKYRIM_VERSION, user_version=USER_VERSION, user_version_2=USER_VERSION_2)
    data.header.endian_type = ENDIAN_LITTLE
    data.roots = [root]
    buffer = io.BytesIO()
    data.write(buffer)
    return buffer.getvalue()


def _shape(surface: Surface):
    """The surface's NiTriShape under the water shader."""
    shape = NifFormat.NiTriShape()
    shape.name, shape.flags = b'RGWater:0', NODE_FLAGS
    colors = np.column_stack([np.ones((len(surface.alpha), 3)), surface.alpha])
    shape.data = geometry(surface.points, surface.uvs, colors, surface.triangles)
    shader = NifFormat.BSWaterShaderProperty()
    shader.shader_flags_1.slsf_1_vertex_alpha = shader.shader_flags_1.slsf_1_z_buffer_test = 1
    shader.shader_flags_2.slsf_2_z_buffer_write = shader.shader_flags_2.slsf_2_vertex_colors = 1
    shader.uv_scale.u = shader.uv_scale.v = 1.0
    flags = shader.water_shader_flags
    flags.swsf_1_water_toggle = flags.swsf_1_highlight_layer_toggle = flags.swsf_1_enabled = 1
    shader.water_direction = FLOWING if surface.flowing else STILL
    shape.bs_properties[0] = shader
    shape.update_tangent_space(as_extra=False)
    return shape


def geometry(points: np.ndarray, uvs: np.ndarray, colors: np.ndarray, triangles: np.ndarray):
    """NiTriShapeData of vertex arrays (n x 3 points, n x 2 UVs, n x 4 colors) and triangles, its normals smooth."""
    data = NifFormat.NiTriShapeData()
    data.num_vertices = len(points)
    data.has_vertices = data.has_normals = data.has_vertex_colors = data.has_triangles = True
    data.num_uv_sets = data.bs_num_uv_sets = 1
    data.consistency_flags = STATIC_MESH
    for array in (data.vertices, data.normals, data.vertex_colors, data.uv_sets):
        array.update_size()
    for i, (p, n, (u, v), rgba) in enumerate(zip(points, _normals(points, triangles), uvs, colors)):
        vertex, normal, color, uv = data.vertices[i], data.normals[i], data.vertex_colors[i], data.uv_sets[0][i]
        vertex.x, vertex.y, vertex.z = map(float, p)
        normal.x, normal.y, normal.z = map(float, n)
        uv.u, uv.v = float(u), float(v)
        color.r, color.g, color.b, color.a = map(float, rgba)
    data.num_triangles = len(triangles)
    data.num_triangle_points = 3 * len(triangles)
    data.triangles.update_size()
    for triangle, (a, b, c) in zip(data.triangles, triangles):
        triangle.v_1, triangle.v_2, triangle.v_3 = int(a), int(b), int(c)
    data.update_center_radius()
    return data


def _normals(points: np.ndarray, triangles: np.ndarray) -> np.ndarray:
    """Unit vertex normals, each the sum of its triangles' weighted by their area."""
    a, b, c = (points[triangles[:, k]] for k in range(3))
    face = np.cross(b - a, c - a)
    out = np.zeros_like(points, float)
    for k in range(3):
        np.add.at(out, triangles[:, k], face)
    return out / np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-9)


def _bound(points: np.ndarray):
    """The culling box round the surface."""
    lo, hi = points.min(0), points.max(0)
    box = NifFormat.BSMultiBoundOBB()
    box.center.x, box.center.y, box.center.z = map(float, (lo + hi) / 2)
    box.size.x, box.size.y, box.size.z = map(float, np.maximum((hi - lo) / 2, 1.0))
    box.rotation.set_identity()
    bound = NifFormat.BSMultiBound()
    bound.data = box
    return bound


def _volume(root, boxes: list):
    """The phantom that is water to whatever enters one of `boxes`."""
    shapes = NifFormat.bhkListShape()
    shapes.material.material = WATER_MATERIAL
    shapes.num_sub_shapes = shapes.num_unknown_ints = len(boxes)
    shapes.sub_shapes.update_size()
    shapes.unknown_ints.update_size()
    for i, box in enumerate(boxes):
        shapes.sub_shapes[i] = _box(*box)
    phantom = NifFormat.bhkSimpleShapePhantom()
    phantom.shape = shapes
    phantom.havok_col_filter.layer = WATER_LAYER
    collision = NifFormat.bhkSPCollisionObject()
    collision.target, collision.flags, collision.body = root, PHANTOM_FLAGS, phantom
    return collision


def _box(x: float, y: float, top: float, half_x: float, half_y: float, depth: float):
    """One upright box of water, `depth` down from `top`."""
    box = NifFormat.bhkBoxShape()
    sizes = [v / HAVOK_SCALE for v in (half_x, half_y, depth / 2)]
    box.dimensions.x, box.dimensions.y, box.dimensions.z = sizes
    box.minimum_size, box.radius = min(sizes), BOX_RADIUS
    placed = NifFormat.bhkConvexTransformShape()
    placed.shape, placed.unknown_float_1 = box, BOX_RADIUS
    box.material.material = placed.material.material = WATER_MATERIAL
    at = placed.transform
    at.set_identity()
    at.m_14, at.m_24, at.m_34 = (v / HAVOK_SCALE for v in (x, y, top - depth / 2))
    at.m_44 = 0.0
    return placed
