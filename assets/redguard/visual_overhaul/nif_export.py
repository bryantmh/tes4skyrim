"""Write render meshes while retaining the conversion’s Havok collision."""
import io
import struct

import numpy as np

from asset_convert.nif.sse_nif import NifFormat, read_nif


def lighting(tex_dir, key, double_sided, glossiness, specular, cubemap=None, reflection=1.0, through=0.0):
    """A Skyrim lighting property: diffuse and normal maps, `cubemap` reflections masked by `<key>_m`, light let `through`."""
    shader = NifFormat.BSLightingShaderProperty()
    shader.skyrim_shader_type = 0
    shader.uv_scale.u = shader.uv_scale.v = shader.alpha = 1.0
    shader.texture_clamp_mode = 3
    flags = shader.shader_flags_1
    flags.slsf_1_z_buffer_test = flags.slsf_1_specular = 1
    flags.slsf_1_cast_shadows = flags.slsf_1_recieve_shadows = 1
    shader.shader_flags_2.slsf_2_z_buffer_write = 1
    shader.shader_flags_2.slsf_2_double_sided = int(double_sided)
    shader.glossiness = glossiness
    shader.specular_strength = specular
    shader.specular_color.r, shader.specular_color.g, shader.specular_color.b = (1.0, .96, .86)
    texture = NifFormat.BSShaderTextureSet()
    texture.num_textures = 9
    texture.textures.update_size()
    for i, suffix in enumerate(("", "_n")):
        texture.textures[i] = (str(tex_dir / (key + suffix + ".dds")).replace("/", chr(92))).encode()
    if through:
        shader.shader_flags_2.slsf_2_soft_lighting = 1
        shader.lighting_effect_1, texture.textures[2] = through, texture.textures[0]
    if cubemap:
        shader.skyrim_shader_type, shader.environment_map_scale = 1, reflection
        flags.slsf_1_environment_mapping = 1
        texture.textures[4] = cubemap.encode()
        texture.textures[5] = str(tex_dir / (key + "_m.dds")).replace("/", chr(92)).encode()
    shader.texture_set = texture
    return shader


def build_shape(name, payload, shader, flags=14):
    """Write normal, UV and indexed triangle arrays for one Blender material."""
    vertices, tris = payload["verts"], payload["tris"]
    positions = np.asarray(vertices)[:, :3]
    triangles = np.asarray(tris)
    cross = np.cross(positions[triangles[:, 1]] - positions[triangles[:, 0]],
                     positions[triangles[:, 2]] - positions[triangles[:, 0]])
    assert np.all(np.linalg.norm(cross, axis=1) > 1e-5), name
    assert len(vertices) < 65536 and len(tris) < 65536
    data = NifFormat.NiTriShapeData()
    data.num_vertices = len(vertices)
    data.has_vertices = data.has_normals = True
    data.vertices.update_size()
    data.normals.update_size()
    data.num_uv_sets = 1
    data.uv_sets.update_size()
    for p, n, uv, entry in zip(data.vertices, data.normals, data.uv_sets[0], vertices):
        p.x, p.y, p.z, n.x, n.y, n.z, uv.u, uv.v = entry[:8]
    if len(vertices[0]) > 8:
        paint_vertices(data, vertices, shader)
    data.num_triangles, data.num_triangle_points = len(tris), 3 * len(tris)
    data.has_triangles = True
    data.triangles.update_size()
    for tri, (a, b, c) in zip(data.triangles, tris):
        tri.v_1, tri.v_2, tri.v_3 = a, b, c
    data.update_center_radius()
    shape = NifFormat.NiTriShape()
    shape.flags, shape.name, shape.data = flags, name.encode(), data
    shape.bs_properties[0] = shader
    shape.update_tangent_space(as_extra=False)
    return shape


def paint_vertices(data, vertices, shader):
    """Store entries 8-10 of every vertex as its color, which Skyrim multiplies into the texture."""
    data.has_vertex_colors = True
    data.vertex_colors.update_size()
    for color, entry in zip(data.vertex_colors, vertices):
        color.r, color.g, color.b, color.a = (*entry[8:11], 1.0)
    shader.shader_flags_2.slsf_2_vertex_colors = 1


def collision_blocks(raw):
    """Return the raw Havok blocks in a single-root Skyrim NIF."""
    data = NifFormat.Data()
    data.inspect(io.BytesIO(raw))
    header = data.header
    end = len(raw) - 8
    if struct.unpack_from("<2I", raw, end) != (1, 0):
        raise ValueError("Expected a single NIF root at index zero")
    start = end - sum(header.block_size)
    return collect_collision_blocks(raw, header, start)


def collect_collision_blocks(raw, header, start):
    """Copy the collision block spans using the NIF header's type and size tables."""
    collision = []
    for index, size in zip(header.block_type_index, header.block_size):
        kind = header.block_types[index]
        if kind.startswith(b"bhk"):
            collision.append((kind, raw[start:start + size]))
        start += size
    return collision


def replace_geometry(raw, shapes):
    """Replace the render shapes, retaining the root and collision."""
    data = read_nif(raw)
    root = data.roots[0]
    if not all(isinstance(child, NifFormat.NiTriShape) for child in root.children):
        raise ValueError("The source NIF contains an unexpected render child")
    root.set_children(list(shapes))
    stream = io.BytesIO()
    data.write(stream)
    replacement = stream.getvalue()
    baseline = collision_blocks(raw)
    if not baseline or collision_blocks(replacement) != baseline:
        raise ValueError("Source collision changed during NIF serialization")
    return replacement


def corner_payload(corners):
    """The `build_shape` payload for (triangles*3, 8) corner rows of position, normal and bottom-up uv."""
    rows = np.asarray(corners, float).copy()
    rows[:, 7] = 1 - rows[:, 7]
    points = rows[:, :3].reshape(-1, 3, 3)
    area = np.linalg.norm(np.cross(points[:, 1] - points[:, 0], points[:, 2] - points[:, 0]), axis=1)
    unique, index = np.unique(rows.round(5), axis=0, return_inverse=True)
    return {"verts": unique.tolist(), "tris": index.reshape(-1, 3)[area > 1e-3].tolist()}
