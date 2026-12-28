"""The show, light and scroll tracks a gun clip puts on a weapon's parts.

See: docs/commentary/asset_convert_falloutnv.md#gun-part-states
"""

import numpy as np

from asset_convert.nif import gun_part_states_falloutnv as states
from asset_convert.nif.nif_flags import TT_SCALE_V, TT_TRANSLATE_V
from asset_convert.nif.morphs import object_palette
from asset_convert.nif.nifcore import NifFormat
from asset_convert.nif.sequences import transform_manager


def _state(kind, times, values, node='##Part'):
    """A PartState over plain lists."""
    return states.PartState(node, kind, np.array(times), np.array(values, dtype=float).reshape(len(times), -1))


def test_a_cut_visibility_holds_its_last_key():
    """A spin loop cut out of a clip starts in the state the clip was in, not halfway to the next."""
    cut = _state('vis', [0.0, 1.0], [0, 1]).cut(0.5, 1.5)
    assert cut.times.tolist() == [0.0, 0.5, 1.0] and cut.values[:, 0].tolist() == [0.0, 1.0, 1.0]


def test_scroll_and_scale_fold_into_one_offset():
    """A Max-method scale about the center moves the offset with it: S * (T - C) + C."""
    desc = NifFormat.TexDesc()
    desc.has_texture_transform, desc.transform_type = True, 1
    desc.tiling.u = desc.tiling.v = 1.0
    desc.center_offset.u = desc.center_offset.v = 0.5
    own = [_state(TT_SCALE_V, [0.0, 1.0], [1.0, 0.1]), _state(TT_TRANSLATE_V, [0.0, 1.0], [0.0, 5.0])]
    curves = {op: values[-1][0] for op, _, values in states._uv_curves(own, desc)}
    assert curves[TT_SCALE_V] == 0.1 and abs(curves[TT_TRANSLATE_V] - 0.95) < 1e-9


def test_a_shot_hides_the_part_and_shares_the_shader_controller():
    """Two sequences each get their entries, the shader one controller."""
    node, shape, shader = NifFormat.NiNode(), NifFormat.NiTriShape(), NifFormat.BSLightingShaderProperty()
    node.name, shape.name = b'##Part', b'##Part:0'
    shape.bs_properties[0] = shader
    targets = {'##Part': (node, None, None), '##Part:0': (shape, shader, None)}
    tracks = [_state('vis', [0.0, 0.1], [1, 0]), _state('color', [0.0], [[1, 0, 0]], '##Part:0')]
    seqs = [NifFormat.NiControllerSequence(), NifFormat.NiControllerSequence()]
    for seq in seqs:
        states.add_states(seq, tracks, targets)
        assert [bytes(cb.controller_type) for cb in seq.controlled_blocks] == [
            b'NiVisController', b'BSLightingShaderPropertyColorController']
        assert [k.value for k in seq.controlled_blocks[0].interpolator.data.data.keys] == [1, 0]
    assert seqs[0].controlled_blocks[1].controller is seqs[1].controlled_blocks[1].controller is shader.controller


def test_a_root_part_makes_no_loop():
    """A mesh whose root is the part (the backpack guns): its visibility must not lead back to its own manager."""
    root = NifFormat.NiNode()
    root.name = b'##Part'
    manager, _ = transform_manager(root, object_palette([root]), [root])
    seq = NifFormat.NiControllerSequence()
    manager.num_controller_sequences = 1
    manager.controller_sequences.update_size()
    manager.controller_sequences[0] = seq
    states.add_states(seq, [_state('vis', [0.0], [1])], {'##Part': (root, None, None)})
    entry = seq.controlled_blocks[0].controller
    assert root.controller is manager
    assert manager not in list(entry.tree())


def test_a_track_needs_the_mesh_to_author_its_controller(tmp_path):
    """The Gatling laser's glow names the Plasma Caster's body too, which has no controller for it."""
    root, shape = NifFormat.NiNode(), NifFormat.NiTriShape()
    root.name, shape.name = b'Gun', b'##Body:0'
    material, glow = NifFormat.NiMaterialProperty(), NifFormat.NiMaterialColorController()
    glow.target_color = 3
    material.add_controller(glow)
    root.add_child(shape)
    shape.num_properties = 1
    shape.properties.update_size()
    shape.properties[0] = material
    shape.add_controller(NifFormat.NiVisController())
    path = tmp_path / 'gun.nif'
    data = NifFormat.Data(version=0x14020007, user_version=11, user_version_2=34)
    data.roots = [root]
    with open(path, 'wb') as f:
        data.write(f)
    assert states.source_parts(str(path))['##Body:0'][0] == {'vis', 'color'}
    material.controller = None
    with open(path, 'wb') as f:
        data.write(f)
    assert states.source_parts(str(path))['##Body:0'][0] == {'vis'}
