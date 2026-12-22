"""Creature sheath nodes: hidden where the rig authors none, beside the rig's own where it does.

See: docs/commentary/asset_convert_creature.md#equip-node-synthesis
"""


from asset_convert.nif.nifcore import NifFormat

import os

import pytest

from asset_convert.character.equipment_rig import add_creature_equip_nodes, prepare_creature_rig
from asset_convert.nif.nif_converter import convert_nif

GOBLIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'export', 'Oblivion.esm',
                      'meshes', 'creatures', 'goblin', 'skeleton.nif')


def _node(name, parent=None, t=(0.0, 0.0, 0.0)):
    """A NiNode named `name` at local translation `t`, added under `parent`."""
    node = NifFormat.NiNode()
    node.name = name.encode('latin-1')
    node.translation.x, node.translation.y, node.translation.z = t
    node.scale = 1.0
    if parent is not None:
        parent.add_child(node)
    return node


def _rig(sheaths=False):
    """A minimal creature rig: root, pelvis, spine chain, right hand with its Weapon node."""
    root = _node('Bip01')
    pelvis = _node('Bip01 Pelvis', root)
    spine = _node('Bip01 Spine', pelvis)
    spine2 = _node('Bip01 Spine2', _node('Bip01 Spine1', spine))
    _node('Weapon', _node('Bip01 R Hand', spine2), (9.0, 2.0, 0.0))
    if sheaths:
        _node('SideWeapon', pelvis, (8.0, 3.0, 14.0))
        _node('BackWeapon', spine2, (22.0, -6.0, 11.0))
    data = NifFormat.Data()
    data.roots = [root]
    prepare_creature_rig(data)
    add_creature_equip_nodes(data)
    return root


def test_a_rig_without_bip01_bones_takes_its_sheaths_on_the_root():
    """The riekling's `B_Bip01` rig still gets every sheath, unseen, so no weapon falls back to its feet."""
    root = _node('Scene Root')
    _node('WEAPON', _node('B_Bip01 R Hand', _node('B_Bip01 Pelvis', root)))
    data = NifFormat.Data()
    data.roots = [root]
    add_creature_equip_nodes(data)
    nodes = _by_name(root)
    for name in ('WeaponSword', 'WeaponDagger', 'WeaponAxe', 'WeaponMace', 'WeaponBack', 'WeaponBow', 'WeaponStaff'):
        node, parent = nodes[name]
        assert parent == 'Scene Root' and node.scale < 0.01


def _by_name(root):
    """{name: (node, parent name)} over the rig tree."""
    out = {}

    def walk(node, parent):
        """Record `node` and recurse into its NiNode children."""
        out[node.name.decode()] = (node, parent)
        for child in node.children:
            if isinstance(child, NifFormat.NiNode):
                walk(child, node.name.decode())
    walk(root, None)
    return out


def test_sheath_with_no_authored_counterpart_shrinks_the_weapon():
    """Oblivion creatures never show a sheathed weapon, so a synthesized sheath node is too small to see."""
    nodes = _by_name(_rig())
    for name in ('WeaponSword', 'WeaponDagger', 'WeaponAxe', 'WeaponMace'):
        node, parent = nodes[name]
        assert parent == 'Bip01 Pelvis' and node.scale < 0.01, name
    for name in ('WeaponBack', 'WeaponBow', 'WeaponStaff'):
        node, parent = nodes[name]
        assert parent == 'Bip01 Spine2' and node.scale < 0.01, name
    assert nodes['WEAPON'][0].scale == 1.0


def test_authored_sheaths_are_renamed_and_shared_visibly():
    """SideWeapon/BackWeapon become Skyrim's names; the per-type nodes copy their placement and stay shown."""
    nodes = _by_name(_rig(sheaths=True))
    assert 'SideWeapon' not in nodes and 'BackWeapon' not in nodes
    for name, parent, z in (('WeaponSword', 'Bip01 Pelvis', 14.0), ('WeaponMace', 'Bip01 Pelvis', 14.0),
                            ('WeaponBack', 'Bip01 Spine2', 11.0), ('WeaponBow', 'Bip01 Spine2', 11.0)):
        node, got = nodes[name]
        assert got == parent and node.scale == 1.0, name
        assert abs(node.translation.z - z) < 1e-6, name


def _handless(authored=None):
    """A handless rig (root 40 up, 100-unit bound) through `add_creature_equip_nodes`; `authored` names a head node."""
    scene = _node('Scene')
    body = _node('Bip01 NonAccum', _node('Bip01', scene, (0.0, 0.0, 40.0)))
    head = _node('Bip01 Head', body, (0.0, 23.0, 5.0))
    if authored:
        _node(authored, head, (0.0, 2.0, 3.0))
    bound = NifFormat.BSBound()
    bound.center.z = bound.dimensions.z = 50.0
    scene.num_extra_data_list = 1
    scene.extra_data_list.update_size()
    scene.extra_data_list[0] = bound
    data = NifFormat.Data()
    data.roots = [scene]
    add_creature_equip_nodes(data)
    return scene, _by_name(scene)


@pytest.mark.parametrize('name', ['NPC L MagicNode [LMag]', 'NPC R MagicNode [RMag]'])
def test_a_rig_without_hands_casts_from_its_magic_node_or_its_aim_height(name):
    """Nehrim's spider casts from its magicNode; a Morrowind netch from 0.75 of its bound, not from the floor."""
    assert _handless('magicNode')[1][name][1] == 'magicNode'
    scene, nodes = _handless()
    node, parent = nodes[name]
    assert parent == 'Bip01 NonAccum'
    assert node.get_transform(scene).m_43 == pytest.approx(75.0)


@pytest.mark.skipif(not os.path.exists(GOBLIN), reason='goblin export assets missing')
def test_converted_goblin_skeleton_keeps_sheaths_unseen(tmp_path):
    """The shipped sheath nodes are too small to see, and the hand nodes full size."""
    out = tmp_path / 'skeleton.nif'
    convert_nif(GOBLIN, str(out), creature=True)
    data = NifFormat.Data()
    with open(out, 'rb') as fh:
        data.read(fh)
    scales = {bytes(b.name).decode('latin-1'): b.scale for b in data.blocks if isinstance(b, NifFormat.NiNode)}
    for name in ('WeaponSword', 'WeaponMace', 'WeaponBack', 'WeaponBow'):
        assert scales[name] < 0.01, name
    assert scales['WEAPON'] == scales['SHIELD'] == 1.0
