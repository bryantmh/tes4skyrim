"""Write render meshes while retaining the conversion’s Havok collision."""
import io
import struct

import numpy as np

from asset_convert.nif.sse_nif import NifFormat, read_nif


def lighting(tex_dir, key, double_sided, glossiness, specular):
    """Make a Skyrim lighting property with diffuse and tangent-space normal maps."""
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
        p.x, p.y, p.z, n.x, n.y, n.z, uv.u, uv.v = entry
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
    """Replace the render shapes while retaining the shipped root and collision."""
    data = read_nif(raw)
    root = data.roots[0]
    if not all(isinstance(child, NifFormat.NiTriShape) for child in root.children):
        raise ValueError("The source NIF contains an unexpected render child")
    root.set_children(shapes)
    stream = io.BytesIO()
    data.write(stream)
    replacement = stream.getvalue()
    baseline = collision_blocks(raw)
    if not baseline or collision_blocks(replacement) != baseline:
        raise ValueError("Source collision changed during NIF serialization")
    return replacement


