"""A mesh particle system keeps its own data block, and the meshes it draws are converted."""
import io

from asset_convert.nif.nif_converter import walk_node
from asset_convert.nif.nifcore import NifFormat


def _mesh_system():
    """A Nehrim-like rain system: 40 particles, one drop shape under the node its data names."""
    system, drops, drop = NifFormat.NiMeshParticleSystem(), NifFormat.NiNode(), NifFormat.NiTriShape()
    drop.data = NifFormat.NiTriShapeData()
    drop.data.num_vertices = 3
    drop.data.has_vertices = True
    drop.data.vertices.update_size()
    drop.data.num_triangles, drop.data.num_triangle_points, drop.data.has_triangles = 1, 3, True
    drop.data.triangles.update_size()
    drop.data.triangles[0].v_2, drop.data.triangles[0].v_3 = 1, 2
    drops.num_children = 1
    drops.children.update_size()
    drops.children[0] = drop
    system.data = NifFormat.NiMeshPSysData()
    system.data.unknown_int_2, system.data.unknown_node = 40, drops
    update = NifFormat.NiPSysMeshUpdateModifier()
    update.num_meshes = 1
    update.meshes.update_size()
    update.meshes[0] = drops
    system.num_modifiers = 1
    system.modifiers.update_size()
    system.modifiers[0] = update
    return system


def _converted():
    """The rain system after the converter's walk."""
    stats = {'strips_fixed': 0, 'properties_converted': 0}
    return walk_node(None, _mesh_system(), lambda path: path, stats)


def _drawn(system):
    """The node the system's update modifier draws."""
    return next(m for m in system.modifiers if isinstance(m, NifFormat.NiPSysMeshUpdateModifier)).meshes[0]


def test_mesh_system_keeps_its_data_class_and_fields():
    """A plain NiPSysData there is read past its end by the engine."""
    data = _converted().data
    assert type(data) is NifFormat.NiMeshPSysData
    assert data.unknown_int_2 == 40
    assert data.unknown_node is not None


def test_drawn_meshes_get_a_shader():
    """The update modifier holds the drops, outside the scene tree."""
    drops = _drawn(_converted())
    assert drops.children[0].bs_properties[0] is not None


def test_mesh_fields_survive_a_write_and_read():
    """The Skyrim block carries the pool size and the meshes' node after its prefix."""
    nif = NifFormat.Data(version=0x14020007, user_version=12, user_version_2=83)
    root = NifFormat.NiNode()
    root.num_children = 1
    root.children.update_size()
    root.children[0] = _converted()
    nif.roots = [root]
    stream = io.BytesIO()
    nif.write(stream)
    stream.seek(0)
    back = NifFormat.Data()
    back.read(stream)
    data = back.roots[0].children[0].data
    assert data.unknown_int_2 == 40
    assert data.unknown_node is _drawn(back.roots[0].children[0])
