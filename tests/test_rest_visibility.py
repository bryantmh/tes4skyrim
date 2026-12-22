"""A mesh nothing animates shows the pose Oblivion loads it into."""

import pytest

from asset_convert.nif.nifcore import NifFormat
from asset_convert.nif.sequences import apply_rest_visibility


def _sequence(name, visible):
    """A sequence holding each {node name: visible} constant."""
    seq = NifFormat.NiControllerSequence()
    seq.name = name
    seq.num_controlled_blocks = len(visible)
    seq.controlled_blocks.update_size()
    for block, (node, shown) in zip(seq.controlled_blocks, visible.items()):
        block.node_name = node
        block.controller_type = b'NiVisController'
        block.interpolator = NifFormat.NiBoolInterpolator()
        block.interpolator.bool_value = shown
    return seq


def _hidden(sequences):
    """The names of the panes hidden at rest under a manager holding `sequences`."""
    root = NifFormat.NiNode()
    root.controller = NifFormat.NiControllerManager()
    root.controller.num_controller_sequences = len(sequences)
    root.controller.controller_sequences.update_size()
    for i, (name, visible) in enumerate(sequences):
        root.controller.controller_sequences[i] = _sequence(name, visible)
    root.num_children = 2
    root.children.update_size()
    for i, name in enumerate((b'day', b'lit')):
        root.children[i] = NifFormat.NiNode()
        root.children[i].name = name
    apply_rest_visibility(root)
    return {bytes(c.name) for c in root.children if int(c.flags) & 1}


DAY, LIT = {b'day': True, b'lit': False}, {b'day': False, b'lit': True}


@pytest.mark.parametrize('sequences, hidden', [
    ([(b'Unequip', DAY), (b'Stagger', LIT)], {b'lit'}),
    ([(b'Stagger', LIT), (b'Unequip', DAY)], {b'day'}),
    ([(b'Forward', LIT), (b'SpecialIdle', DAY)], {b'lit'}),
    ([(b'Forward', LIT), (b'AutoLoop', DAY)], set()),
    ([(b'Forward', LIT)], {b'day'}),
])
def test_the_pose_the_object_loads_into_decides(sequences, hidden):
    """Idle or SpecialIdle decides, else the first sequence; a running AutoLoop hides nothing."""
    assert _hidden(sequences) == hidden
