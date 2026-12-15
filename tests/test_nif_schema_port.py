"""The NIF code ported from PyFFI: strips, rounding, skin partitions, tangent space, versions, whole-file I/O.

Synthetic data only. Expected values are PyFFI 2.2.3's (its doctests, or its output on the same input).
See: docs/commentary/asset_convert_nif_core.md#ported-helpers
"""

import io

import pytest

from asset_convert.nif.nif_geometry import float_to_int, triangulate
from asset_convert.nif.nif_schema import version_number
from asset_convert.nif.nifcore import NifFormat


def test_triangulate_flips_winding_and_drops_degenerates():
    """PyFFI's doctest: alternating winding, degenerate triangles skipped, short strips ignored."""
    assert triangulate([[1, 0, 1, 2, 3, 4, 5, 6], [7, 8]]) == [(0, 2, 1), (1, 2, 3), (2, 4, 3), (3, 4, 5), (4, 6, 5)]


def test_float_to_int_rounds_half_away_and_survives_nan_and_inf():
    """PyFFI's doctest values."""
    assert [float_to_int(v) for v in (0.4, -0.4, 0.6, -0.6)] == [0, 0, 1, -1]
    assert float_to_int(float('nan')) == 0
    assert (float_to_int(float('inf')), float_to_int(-float('inf'))) == (2147483648, -2147483648)


def test_version_number_special_cases():
    """3.03 and NeoSteam's 'NS' have fixed numbers; a non-numeric part is unsupported."""
    assert (version_number('3.03'), version_number('NS'), version_number('10.0.1.3a')) == (0x03000300, 0x0A010000, -1)
    assert version_number('20.2.0.7') == 0x14020007


def _skinned_strip(n_bones):
    """A strip of quads along X, vertex i fully weighted to bone i // 2, as a skinned NiTriShape."""
    n_verts = 2 * n_bones
    data = NifFormat.NiTriShapeData()
    data.num_vertices = n_verts
    data.has_vertices = True
    data.vertices.update_size()
    for i, v in enumerate(data.vertices):
        v.x, v.y, v.z = float(i // 2), float(i % 2), 0.0
    data.set_triangles([(i, i + 1, i + 2) for i in range(n_verts - 2)])
    shape = NifFormat.NiTriShape()
    shape.data = data
    skin, skin_data, root = NifFormat.NiSkinInstance(), NifFormat.NiSkinData(), NifFormat.NiNode()
    skin.data, skin.skeleton_root, skin.num_bones = skin_data, root, n_bones
    skin.bones.update_size()
    skin_data.num_bones = n_bones
    skin_data.bone_list.update_size()
    for b, entry in enumerate(skin_data.bone_list):
        skin.bones[b] = NifFormat.NiNode()
        entry.num_vertices = 2
        entry.vertex_weights.update_size()
        for k, weight in enumerate(entry.vertex_weights):
            weight.index, weight.weight = 2 * b + k, 1.0
    shape.skin_instance = skin
    return shape


def test_skin_partition_splits_at_the_bone_limit_and_keeps_every_triangle():
    """Each partition holds at most the bone limit, triangles map back to the shape's, weights are kept."""
    shape = _skinned_strip(8)
    assert shape.update_skin_partition(maxbonesperpartition=3, maxbonespervertex=4) == 0.0
    blocks = list(shape.skin_instance.skin_partition.skin_partition_blocks)
    assert len(blocks) > 1 and all(b.num_bones <= 3 and b.num_strips == 0 for b in blocks)
    mapped = sorted(tuple(sorted(t)) for b in blocks for t in b.get_mapped_triangles())
    assert mapped == sorted(tuple(sorted(t)) for t in shape.data.get_triangles())
    for b in blocks:
        assert all(list(w) == [1.0, 0.0, 0.0, 0.0] for w in b.vertex_weights)


def test_tangent_space_without_a_usable_triangle_gets_the_fallback_frame():
    """Every vertex of a shape with only degenerate triangles gets bin = x cross n, tan = n cross bin."""
    shape = _skinned_strip(2)
    data = shape.data
    data.has_normals = True
    data.normals.update_size()
    for n in data.normals:
        n.x, n.y, n.z = 0.0, 0.0, 1.0
    data.num_uv_sets = 1
    data.uv_sets.update_size()
    data.set_triangles([(0, 0, 1)])
    shape.update_tangent_space(as_extra=False)
    assert all((t.x, t.y, t.z) == (1.0, 0.0, 0.0) for t in data.tangents)
    assert all((b.x, b.y, b.z) == (0.0, -1.0, 0.0) for b in data.bitangents)


@pytest.mark.parametrize('version, user_version, user_version_2', [(0x14000005, 11, 11), (0x14020007, 12, 83)])
def test_a_written_tree_reads_back(version, user_version, user_version_2):
    """Data writes a root and its child, and reads back the same versions, names and links."""
    data = NifFormat.Data(version, user_version, user_version_2)
    root, child = NifFormat.NiNode(), NifFormat.NiNode()
    root.name, child.name = b'Root', b'Child'
    root.add_child(child)
    data.roots = [root]
    stream = io.BytesIO()
    data.write(stream)
    back = NifFormat.Data()
    back.read(io.BytesIO(stream.getvalue()))
    assert (back.version, back.user_version, back.user_version_2) == (version, user_version, user_version_2)
    assert [b.name for b in back.roots[0].tree()] == [b'Root', b'Child']


def test_inspect_version_only_rejects_other_files():
    """A stream that is no NIF raises ValueError and is left where it was."""
    stream = io.BytesIO(b'TES4 not a mesh')
    with pytest.raises(ValueError):
        NifFormat.Data().inspect_version_only(stream)
    assert stream.tell() == 0
