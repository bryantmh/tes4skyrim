"""Oblivion-format arrows at Skyrim's length, and the mesh of the arrow in flight.

See: docs/commentary/asset_convert_arrows.md
"""

import io
import os

import numpy as np

from asset_convert.nif.nifcore import NifFormat

#: How far the nock lies behind the tip on Skyrim's iron arrow, where the drawing hand closes.
SKYRIM_NOCK = 58.23

#: The source's Prn value as it lies in the file, by which an Oblivion-format arrow says it hangs on the quiver.
_QUIVER_PRN = b'\x06\x00\x00\x00Quiver'

#: The node holding the quiver and the arrows in it.
_QUIVER_NODE = b'ArrowQuiver'

#: BSXFlags of a vanilla flight mesh without an addon node.
_FLIGHT_BSX = 195

_FLIGHT_SUFFIX = '_flight'

#: Extra data only an item in the inventory or on a body needs.
_ITEM_EXTRAS = (b'Prn', b'INV')


def is_quiver_arrow_nif(blob: bytes) -> bool:
    """True for the bytes of a source arrow, whose Prn is Quiver."""
    return _QUIVER_PRN in blob


def flight_path(path: str) -> str:
    """The path of the mesh an arrow's projectile flies as."""
    stem, ext = os.path.splitext(path)
    return stem + _FLIGHT_SUFFIX + ext


def _name(block) -> bytes:
    """A block's name without its terminator."""
    return bytes(getattr(block, 'name', b'') or b'').rstrip(b'\0')


def _is_quiver_arrow(root) -> bool:
    """True when the root's own Prn is Quiver."""
    return any(_name(extra) == b'Prn' and bytes(extra.string_data).rstrip(b'\0') == b'Quiver'
               for extra in getattr(root, 'extra_data_list', ()) if isinstance(extra, NifFormat.NiStringExtraData))


def _nock_depth(node, linear, origin) -> float:
    """How far behind the origin the arrow under `node` reaches along Y, the quiver left out."""
    if node is None or _name(node) == _QUIVER_NODE:
        return 0.0
    turn = np.array([[getattr(node.rotation, f'm_{i}{j}') for j in (1, 2, 3)] for i in (1, 2, 3)]) * node.scale
    origin = np.array([node.translation.x, node.translation.y, node.translation.z]) @ linear + origin
    linear = turn @ linear
    depth = 0.0
    data = getattr(node, 'data', None)
    if data is not None and getattr(data, 'num_vertices', 0):
        points = np.array([(v.x, v.y, v.z) for v in data.vertices]) @ linear + origin
        depth = -points[:, 1].min()
    return max([depth] + [_nock_depth(child, linear, origin) for child in getattr(node, 'children', ())])


def _scale_vectors(vectors, factor: float) -> None:
    """Multiply the x, y and z of each vector."""
    for v in vectors:
        v.x, v.y, v.z = v.x * factor, v.y * factor, v.z * factor


def _scale_node(node, factor: float) -> None:
    """Move a node's or shape's offset."""
    _scale_vectors([node.translation], factor)


def _scale_points(data, factor: float) -> None:
    """Resize a shape's points and their bounding sphere."""
    _scale_vectors([*data.vertices, data.center], factor)
    data.radius *= factor


def _scale_body(body, factor: float) -> None:
    """Move a body and resize its inertia, which grows with the square of the length."""
    _scale_vectors([body.translation, body.center], factor)
    for cell in ('m_11', 'm_12', 'm_13', 'm_21', 'm_22', 'm_23', 'm_31', 'm_32', 'm_33'):
        setattr(body.inertia, cell, getattr(body.inertia, cell) * factor * factor)


def _scale_box(box, factor: float) -> None:
    """Resize a collision box."""
    _scale_vectors([box.dimensions], factor)
    box.radius *= factor


def _scale_hull(hull, factor: float) -> None:
    """Resize a convex hull and the distances of its planes."""
    _scale_vectors(hull.vertices, factor)
    hull.radius *= factor
    for normal in hull.normals:
        normal.w *= factor


def _scale_joint(joint, factor: float) -> None:
    """Move both ends of the joint between arrow and quiver."""
    _scale_vectors([joint.prismatic.pivot_a, joint.prismatic.pivot_b], factor)


#: What a source arrow is made of -> how each part is resized.
_SCALERS = ((NifFormat.NiAVObject, _scale_node), (NifFormat.NiGeometryData, _scale_points),
            (NifFormat.bhkRigidBody, _scale_body), (NifFormat.bhkBoxShape, _scale_box),
            (NifFormat.bhkConvexVerticesShape, _scale_hull), (NifFormat.bhkPrismaticConstraint, _scale_joint))


def fit_arrow_to_draw(data) -> float:
    """Resize a source arrow so its nock lies where Skyrim's drawing hand closes; the factor, 0 for any other mesh.

    See: docs/commentary/asset_convert_arrows.md#arrow-length
    """
    root = data.roots[0] if data.roots else None
    if root is None or not _is_quiver_arrow(root):
        return 0.0
    depth = _nock_depth(root, np.eye(3), np.zeros(3))
    if depth <= 0.0:
        return 0.0
    for block in {id(b): b for b in root.tree()}.values():
        for kind, scale in _SCALERS:
            if isinstance(block, kind):
                scale(block, SKYRIM_NOCK / depth)
    return SKYRIM_NOCK / depth


def _drop_quiver(node) -> None:
    """Take the quiver out from under `node`, at any depth."""
    kept = [child for child in getattr(node, 'children', ()) if child is not None and _name(child) != _QUIVER_NODE]
    if hasattr(node, 'children'):
        node.set_children(kept)
    for child in kept:
        _drop_quiver(child)


def write_flight_mesh(blob: bytes, dst_path: str) -> None:
    """Write the arrow alone, of the converted arrow `blob`, beside `dst_path`: one free body, as vanilla's flight meshes.

    See: docs/commentary/asset_convert_arrows.md#flight-mesh
    """
    data = NifFormat.Data()
    data.read(io.BytesIO(blob))
    root = data.roots[0]
    _drop_quiver(root)
    extras = [e for e in root.extra_data_list if e is not None and _name(e) not in _ITEM_EXTRAS]
    root.num_extra_data_list = len(extras)
    root.extra_data_list.update_size()
    for i, extra in enumerate(extras):
        root.extra_data_list[i] = extra
        if isinstance(extra, NifFormat.BSXFlags):
            extra.integer_data = _FLIGHT_BSX
    if root.collision_object is not None:
        root.collision_object.body.num_constraints = 0
        root.collision_object.body.constraints.update_size()
    with open(flight_path(dst_path), 'wb') as f:
        data.write(f)
