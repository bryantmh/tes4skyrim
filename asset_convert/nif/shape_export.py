"""Write a remodel's render shapes."""
import numpy as np

from asset_convert.nif.sse_nif import NifFormat


def lighting(tex_dir, key, double_sided, glossiness, specular, cubemap=None, reflection=1.0, through=0.0, glow=0.0):
    """A Skyrim lighting property: diffuse and normal maps, `cubemap` reflections masked by `<key>_m`, light let `through`.

    With `glow` the surface shines with its own colors, that many times over.
    """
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
    if glow:
        shader.skyrim_shader_type, shader.emissive_multiple = 2, glow
        flags.slsf_1_own_emit = shader.shader_flags_2.slsf_2_glow_map = 1
        shader.emissive_color.r = shader.emissive_color.g = shader.emissive_color.b = 1.0
        texture.textures[2] = texture.textures[0]
    elif cubemap:
        shader.skyrim_shader_type, shader.environment_map_scale = 1, reflection
        flags.slsf_1_environment_mapping = 1
        texture.textures[4] = cubemap.encode()
        texture.textures[5] = str(tex_dir / (key + "_m.dds")).replace("/", chr(92)).encode()
    shader.texture_set = texture
    return shader


def cut_out(shape, threshold=110):
    """Draw only what a shape's texture shows more solid than `threshold`."""
    shape.bs_properties[1] = NifFormat.NiAlphaProperty()
    shape.bs_properties[1].flags, shape.bs_properties[1].threshold = 4844, threshold


def swaying(shape):
    """Let the wind move a shape by its vertices' opacity, as Skyrim's plants; it needs a `BSLeafAnimNode` above it.

    Its light is a vanilla tree's, without a shine. Skyrim draws no such shape without an alpha test.
    See: docs/commentary/assets_redguard_visual_overhaul.md#palm-wind
    """
    if not shape.bs_properties[1]:
        cut_out(shape)
    shader = shape.bs_properties[0]
    own, more = shader.shader_flags_1, shader.shader_flags_2
    own.slsf_1_vertex_alpha = own.slsf_1_own_emit = own.slsf_1_remappable_textures = 1
    own.slsf_1_specular = 0
    more.slsf_2_tree_anim = more.slsf_2_double_sided = more.slsf_2_env_map_light_fade = more.slsf_2_soft_lighting = 1
    shader.emissive_multiple, shader.glossiness, shader.specular_strength = 1.0, 80.0, 1.0
    shader.lighting_effect_1 = shader.lighting_effect_2 = 2.0
    shader.texture_set.textures[2] = shader.texture_set.textures[0]


def seen_through(shape, solid):
    """Blend a glass shape over what is behind it, `solid` 0 to 1, by its vertices: the game dithers a material's own alpha."""
    shader = shape.bs_properties[0]
    shape.bs_properties[1] = NifFormat.NiAlphaProperty()
    shape.bs_properties[1].flags = 4333
    shader.shader_flags_1.slsf_1_vertex_alpha, shader.shader_flags_2.slsf_2_z_buffer_write = 1, 0
    for color in shape.data.vertex_colors:
        color.a = solid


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
    """Store entries 8-10 of every vertex as its color, which Skyrim multiplies into the texture, and 11 as its opacity."""
    data.has_vertex_colors = True
    data.vertex_colors.update_size()
    for color, entry in zip(data.vertex_colors, vertices):
        color.r, color.g, color.b, color.a = (*entry[8:11], entry[11] if len(entry) > 11 else 1.0)
    shader.shader_flags_2.slsf_2_vertex_colors = 1


def corner_payload(corners):
    """The `build_shape` payload for (triangles*3, 8) corner rows of position, normal and bottom-up uv."""
    rows = np.asarray(corners, float).copy()
    rows[:, 7] = 1 - rows[:, 7]
    points = rows[:, :3].reshape(-1, 3, 3)
    area = np.linalg.norm(np.cross(points[:, 1] - points[:, 0], points[:, 2] - points[:, 0]), axis=1)
    unique, index = np.unique(rows.round(5), axis=0, return_inverse=True)
    return {"verts": unique.tolist(), "tris": index.reshape(-1, 3)[area > 1e-3].tolist()}
