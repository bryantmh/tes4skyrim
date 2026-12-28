"""The body sections FO3/FNV hide a severed limb by reach the converted shape."""
from asset_convert.character.dismember_falloutnv import SECTIONS_NAME, write_sections
from asset_convert.nif.nifcore import NifFormat

TRIANGLES = [(0, 1, 2), (1, 2, 3), (2, 3, 4)]


def _shape():
    """A NIF of one skinned shape whose single partition draws TRIANGLES."""
    data, shape, skin = NifFormat.Data(), NifFormat.NiTriShape(), NifFormat.BSDismemberSkinInstance()
    skin.skin_partition = NifFormat.NiSkinPartition()
    skin.skin_partition.num_skin_partition_blocks = 1
    skin.skin_partition.skin_partition_blocks.update_size()
    part = skin.skin_partition.skin_partition_blocks[0]
    part.num_vertices, part.has_vertex_map = 5, True
    part.vertex_map.update_size()
    for i in range(5):
        part.vertex_map[i] = i
    part.num_triangles, part.has_faces = len(TRIANGLES), True
    part.triangles.update_size()
    for own, (own.v_1, own.v_2, own.v_3) in zip(part.triangles, TRIANGLES):
        pass
    shape.skin_instance = skin
    data.roots = [shape]
    return data, shape, skin


def _runs(sections):
    """What `write_sections` leaves on the shape: (section, triangles) runs, None without the extra data."""
    data, shape, skin = _shape()
    write_sections(data, {id(skin): (skin, sections)})
    extra = [e for e in shape.extra_data_list if e.name == SECTIONS_NAME]
    return [(run >> 16, run & 0xFFFF) for run in extra[0].data] if extra else None


def test_runs_follow_the_partitions_order():
    """The runtime reads one section per triangle in the order the partition lists them."""
    assert _runs(dict(zip(map(frozenset, TRIANGLES), (0, 0, 3)))) == [(0, 2), (3, 1)]


def test_a_new_triangle_takes_its_points_commonest_section():
    """The rebuild may retriangulate; no triangle may go without a section."""
    assert _runs({frozenset((0, 1, 2)): 7, frozenset((1, 2, 3)): 7}) == [(7, 3)]


def test_a_shape_not_authored_in_sections_gets_none():
    """Skyrim's own meshes are cut by the cap's plane instead."""
    data, shape, _ = _shape()
    assert write_sections(data, {}) == 0 and not shape.num_extra_data_list
