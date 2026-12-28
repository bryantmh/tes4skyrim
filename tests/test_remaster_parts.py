"""Remade models put together from parts: scabbards, picked plants and containers that open."""
from pathlib import Path

import numpy as np
import pytest

from asset_convert.nif.render_shapes import collision_blocks, nif_bytes
from asset_convert.nif.shape_export import build_shape, lighting
from asset_convert.nif.sse_nif import NifFormat, read_nif
from asset_convert.remaster import assembly, item_models, plans
from asset_convert.remaster.assembly import PICKED, SCABBARD, Part
from asset_convert.remaster.blueprints import Opening

#: No turn and no shift.
STILL = np.eye(3), np.zeros(3)
#: The corners of a small triangle.
CORNERS = np.array([[0, 0, 0], [8, 0, 0], [0, 6, 2]], float)


def _shape(name='s'):
    """A lit triangle."""
    rows = np.hstack([CORNERS, np.tile([0, 0, 1], (3, 1)), [[0, 0], [1, 0], [0, 1]]])
    return build_shape(name, {'verts': rows.tolist(), 'tris': [[0, 1, 2]]}, lighting(Path('textures'), 'x', False, 60.0, 1.0))


def _model(*children, flags=2):
    """A NIF whose root holds `children` and behavior flags."""
    data, root, extra = NifFormat.Data(version=0x14020007, user_version=12, user_version_2=83), NifFormat.BSFadeNode(), NifFormat.BSXFlags()
    root.name, extra.name, extra.integer_data = b'thing', b'BSX', flags
    root.add_extra_data(extra)
    root.set_children(list(children))
    data.roots = [root]
    return data


def _node(name, children, shift=(0.0, 0.0, 0.0)):
    """A NiNode `shift` from its parent."""
    node = NifFormat.NiNode()
    node.name = name
    node.translation.x, node.translation.y, node.translation.z = shift
    node.set_children(children)
    return node


def _built(data, parts):
    """The root of `data` rebuilt with one new shape for each of `parts`, read back."""
    collision = collision_blocks(nif_bytes(data))
    out = assembly.rebuilt(data, collision, parts, [[_shape(f'new{i}')] for i in range(len(parts))], STILL)
    return read_nif(out).roots[0]


def test_a_mesh_saved_in_a_nodes_space_is_put_where_that_node_is():
    """The remaster's chairs are saved around the seat, not the floor their model stands on."""
    data = _model(_node(b'seat', [_shape()], shift=(0.0, 0.0, 46.6)))
    rows = np.hstack([CORNERS, np.zeros((3, 7))])
    matrix, offset = item_models.placed(data, [Part('m')], [[('mat', rows, np.array([[0, 1, 2]]))]])
    assert np.allclose(matrix, np.eye(3)) and np.allclose(offset, [0, 0, 46.6])
    with pytest.raises(ValueError, match='size'):
        item_models.placed(data, [Part('m')], [[('mat', rows * 3, np.array([[0, 1, 2]]))]])


def test_a_scabbard_hangs_on_the_node_the_engine_hides_it_by():
    """Drawn, a sword leaves its scabbard on the hip; both must stay apart."""
    data = _model(_node(b'Sword', [_shape(), _node(b'Scb', [_shape()], shift=(0.0, 2.0, 0.0))]))
    parts = [Part('blade'), Part('scabbard', SCABBARD)]
    assert np.allclose(assembly.resting(data.roots[0], parts, parts[1], STILL)[1], [0, -2, 0])
    root = _built(data, parts)
    held = {b.name: [c.name for c in b.children] for b in root.tree() if isinstance(b, NifFormat.NiNode)}
    assert held[b'Scb'] == [b'new1'] and b'new0' in held[b'thing']


def test_a_picked_plant_is_the_second_child_of_a_switch():
    """The engine turns the switch under the root when a plant is harvested."""
    root = _built(_model(_shape()), [Part('whole'), Part('bare', PICKED)])
    switch, = root.children
    assert isinstance(switch, NifFormat.NiSwitchNode) and (switch.unknown_flags_1, switch.unknown_int_1) == (3, 0)
    assert [[c.name for c in look.children] for look in switch.children] == [[b'new0'], [b'new1']]


def test_a_chest_gets_the_sequences_the_engine_plays():
    """The clasp rides on the lid and turns first; closing ends where opening began."""
    parts = [Part('body'), Part('lid', name='Lid1', place=(0.0, 10.0, 20.0), opening=Opening('Lid1', 'after', rotation=(0.0, 0.0, 10.0))),
             Part('clasp', name='Lid2', parent='Lid1', opening=Opening('Lid2', 'before', rotation=(0.0, 0.0, 80.0)))]
    root = _built(_model(_shape()), parts)
    assert next(e for e in root.extra_data_list if isinstance(e, NifFormat.BSXFlags)).integer_data == 3
    lid = next(c for c in root.children if c.name == b'Lid1')
    assert [c.name for c in lid.children if isinstance(c, NifFormat.NiNode)] == [b'Lid2']
    opening, closing = root.controller.controller_sequences
    assert (opening.name, closing.name) == (b'Open', b'Close') and opening.cycle_type == closing.cycle_type == 2
    assert opening.stop_time == pytest.approx(0.55) and closing.stop_time == pytest.approx(0.8)
    assert [k.value for k in opening.text_keys.text_keys] == [b'start', b'end']

    def turns(sequence):
        """Each moving node's first and last turn."""
        keys = {b.node_name: b.interpolator.data.quaternion_keys for b in sequence.controlled_blocks}
        return {name: [list(own)[0].value.w, list(own)[-1].value.w] for name, own in keys.items()}

    opened, closed = turns(opening), turns(closing)
    assert opened[b'Lid2'] == pytest.approx([1.0, np.cos(np.radians(40))], abs=1e-4)
    assert closed[b'Lid1'] == pytest.approx(opened[b'Lid1'][::-1], abs=1e-4)


def test_unreal_turns_read_as_nif_ones():
    """A yaw turns the other way once y is mirrored, and a quaternion says the same as its matrix."""
    x_axis = assembly.turned((0.0, 90.0, 0.0)) @ [1, 0, 0]
    assert np.allclose(x_axis, [0, -1, 0], atol=1e-9)
    w, x, y, z = assembly.quaternion(assembly.turned((0.0, 90.0, 0.0)))
    assert np.allclose([w, x, y, z], [np.sqrt(0.5), 0, 0, -np.sqrt(0.5)], atol=1e-6)


def test_the_meshes_a_form_names_say_what_they_are():
    """One mesh, a scabbard, a picked look; a set that means nothing known is not put together."""
    def roles(*names):
        """What `plans.pieces` makes of meshes with these names."""
        return [(p.mesh, p.role) for p in plans.pieces([f'Art/{n}' for n in names])]

    assert roles('SM_axe') == [('Art/SM_axe', '')]
    assert roles('SM_sword', 'SM_sword_Scabbard') == [('Art/SM_sword', ''), ('Art/SM_sword_Scabbard', SCABBARD)]
    assert roles('SM_pod', 'SM_pod_Egg', 'SM_pod_Base', 'SM_pod_Empty') == [('Art/SM_pod', ''), ('Art/SM_pod_Empty', PICKED)]
    assert not roles('SM_ball', 'SM_stand') and not roles('SM_mound', 'SM_egg', 'SM_mound_Empty')


def test_a_model_gets_the_parts_most_of_its_items_are_drawn_with():
    """One odd item does not keep 139 potions old; a chest that opens goes before a statue of it."""
    bottle, brandy = [Part('potion01')], [Part('potion01'), Part('brandy')]
    assert plans.most_drawn([bottle] * 139 + [brandy]) == bottle
    assert not plans.most_drawn([bottle, [Part('other')]]) and not plans.most_drawn([])
    chest = [Part('body'), Part('lid', name='Lid1', opening=Opening('Lid1', 'after'))]
    assert plans.most_drawn([[Part('chest')], chest]) == chest
