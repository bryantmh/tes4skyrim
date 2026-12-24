"""A converted NIF's drawn shapes: read out in place, turned and set down, and exchanged while its Havok collision stays
byte for byte the same.

See: docs/commentary/assets_redguard_visual_overhaul.md#how
"""
import io
import struct

import numpy as np

from asset_convert.nif.sse_nif import NifFormat, read_nif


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
    """Replace the render shapes, retaining the root, its moving nodes and the collision.

    `shapes` is a list, or {node name: list} with '' for the root; every shape is given in the root's own space.
    A list goes into the one node a weapon or an item hangs all its shapes on.
    """
    data = read_nif(raw)
    root = data.roots[0]
    parts = shapes if isinstance(shapes, dict) else {'': shapes}
    nodes = [child for child in root.children if not isinstance(child, NifFormat.NiTriShape)]
    if set(parts) == {''} and len(nodes) == len(root.children) == 1:
        parts = {nodes[0].name.decode('latin1'): parts['']}
    if {node.name.decode('latin1') for node in nodes} != set(parts) - {''}:
        raise ValueError("The source NIF contains an unexpected render child")
    for node in nodes:
        own = parts[node.name.decode('latin1')]
        for shape in own:
            turn = np.array(node.rotation.as_list()) / node.scale
            bake(shape, turn, -turn @ np.array(node.translation.as_list()))
        node.set_children(list(own))
    root.set_children(list(parts.get('', ())) + nodes)
    stream = io.BytesIO()
    data.write(stream)
    replacement = stream.getvalue()
    if collision_blocks(replacement) != collision_blocks(raw):
        raise ValueError("Source collision changed during NIF serialization")
    return replacement


def nif_bytes(data) -> bytes:
    """A NIF's bytes."""
    stream = io.BytesIO()
    data.write(stream)
    return stream.getvalue()


def shapes_of(data) -> list:
    """The drawn shapes of a NIF, their node transforms baked in and their controllers gone."""
    return [shape for root in data.roots for shape in _drawn_below(root, np.eye(3), np.zeros(3))]


def _drawn_below(node, matrix, offset) -> list:
    """The drawn shapes below `node`, whose own space `matrix` and `offset` carry to the root's."""
    out = []
    for child in getattr(node, 'children', ()):
        if child is None:
            continue
        turn = matrix @ np.array(child.rotation.as_list()).T * child.scale
        at = matrix @ np.array(child.translation.as_list()) + offset
        if isinstance(child, NifFormat.NiTriShape) and diffuse_of(child):
            bake(child, turn, at)
            child.controller = None
            out.append(child)
        else:
            out += _drawn_below(child, turn, at)
    return out


def points_of(shape):
    """A shape's points as an (n, 3) array."""
    return np.array([(v.x, v.y, v.z) for v in shape.data.vertices])


def triangles_of(shape):
    """A shape's triangles as an (n, 3) array of point numbers."""
    return np.array([(t.v_1, t.v_2, t.v_3) for t in shape.data.triangles])


def uv_of(shape):
    """A shape's first texture coordinates as an (n, 2) array."""
    return np.array([(t.u, t.v) for t in shape.data.uv_sets[0]])


def set_points(shape, points) -> None:
    """Move a shape's points to `points`, its skin and transform untouched."""
    for vertex, (x, y, z) in zip(shape.data.vertices, points.tolist()):
        vertex.x, vertex.y, vertex.z = x, y, z
    shape.data.update_center_radius()


def bake(shape, matrix, offset) -> None:
    """Move a shape's own points and normals by `matrix` and `offset`, leaving it no transform."""
    turn = matrix / np.cbrt(abs(np.linalg.det(matrix)))
    for vertex, new in zip(shape.data.vertices, (points_of(shape) @ matrix.T + offset).tolist()):
        vertex.x, vertex.y, vertex.z = new
    for normal in shape.data.normals:
        normal.x, normal.y, normal.z = (turn @ (normal.x, normal.y, normal.z)).tolist()
    shape.translation.x = shape.translation.y = shape.translation.z = 0.0
    shape.rotation.set_identity()
    shape.scale = 1.0
    shape.data.update_center_radius()
    shape.update_tangent_space(as_extra=False)


def place(shapes: list, matrix, old, fit: str) -> None:
    """Turn and scale `shapes`, and center them on the points `old`: on its `base`, up to its `top` or in its `center`."""
    points = np.vstack([points_of(s) for s in shapes]) @ matrix.T
    offset = (old.min(0) + old.max(0) - points.min(0) - points.max(0)) / 2
    if fit != 'center':
        offset[2] = old[:, 2].min() - points[:, 2].min() if fit == 'base' else old[:, 2].max() - points[:, 2].max()
    for shape in shapes:
        bake(shape, matrix, offset)


def lighting_of(shape):
    """A shape's lighting property, None if it has none."""
    return next((p for p in shape.bs_properties if isinstance(p, NifFormat.BSLightingShaderProperty)), None)


def diffuse_of(shape) -> str:
    """The forward-slash path of a shape's color texture, '' without one (editor markers) or for blood."""
    prop = lighting_of(shape)
    path = prop.texture_set.textures[0].decode('latin1') if prop and prop.texture_set else ''
    return '' if 'blood' in path.lower() else path.lower().replace('\\', '/')
