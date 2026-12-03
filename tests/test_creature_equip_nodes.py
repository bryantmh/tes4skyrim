"""Creature sheath nodes: hidden where the rig authors none, beside the rig's own where it does.

See: docs/commentary/asset_convert_creature.md#equip-node-synthesis
"""

from asset_convert.nif.pyffi_monkey_patch import apply_patches
apply_patches()

from pyffi.formats.nif import NifFormat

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


def test_sheath_with_no_authored_counterpart_hides_the_weapon():
    """Oblivion creatures never show a sheathed weapon, so a synthesized sheath node is hidden."""
    nodes = _by_name(_rig())
    for name in ('WeaponSword', 'WeaponDagger', 'WeaponAxe', 'WeaponMace'):
        node, parent = nodes[name]
        assert parent == 'Bip01 Pelvis' and node.flags & 1, name
    for name in ('WeaponBack', 'WeaponBow', 'WeaponStaff'):
        node, parent = nodes[name]
        assert parent == 'Bip01 Spine2' and node.flags & 1, name
    assert not nodes['WEAPON'][0].flags & 1


def test_authored_sheaths_are_renamed_and_shared_visibly():
    """SideWeapon/BackWeapon become Skyrim's names; the per-type nodes copy their placement and stay shown."""
    nodes = _by_name(_rig(sheaths=True))
    assert 'SideWeapon' not in nodes and 'BackWeapon' not in nodes
    for name, parent, z in (('WeaponSword', 'Bip01 Pelvis', 14.0), ('WeaponMace', 'Bip01 Pelvis', 14.0),
                            ('WeaponBack', 'Bip01 Spine2', 11.0), ('WeaponBow', 'Bip01 Spine2', 11.0)):
        node, got = nodes[name]
        assert got == parent and not node.flags & 1, name
        assert abs(node.translation.z - z) < 1e-6, name


@pytest.mark.skipif(not os.path.exists(GOBLIN), reason='goblin export assets missing')
def test_converted_goblin_skeleton_keeps_sheaths_hidden(tmp_path):
    """The node walk resets every node's flags; the hidden sheath nodes must still ship hidden."""
    out = tmp_path / 'skeleton.nif'
    convert_nif(GOBLIN, str(out), creature=True)
    data = NifFormat.Data()
    with open(out, 'rb') as fh:
        data.read(fh)
    flags = {bytes(b.name).decode('latin-1'): b.flags for b in data.blocks if isinstance(b, NifFormat.NiNode)}
    for name in ('WeaponSword', 'WeaponMace', 'WeaponBack', 'WeaponBow'):
        assert flags[name] & 1, name
    assert not flags['WEAPON'] & 1 and not flags['SHIELD'] & 1
