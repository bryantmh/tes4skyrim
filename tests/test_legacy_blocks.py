"""Morrowind block types the old nif.xml never declared are read, and none Skyrim lacks is left in the tree.

See: docs/commentary/asset_convert_nif.md#legacy-block-types
"""

import io

import pytest

from asset_convert.nif.nif_converter import convert_nif
from asset_convert.nif.nif_converter_morrowind import convert_legacy_nodes
from asset_convert.nif.nifcore import NifFormat
from asset_convert.nif.object_anim_morrowind import animate_timeline

#: NetImmerse 4.0.0.2, the version every Morrowind mesh is written in.
MORROWIND = 0x04000002


def _sorted_mesh(accumulator: str) -> bytes:
    """A Morrowind file: root > NiSortAdjustNode > a node, with the sort node's `accumulator` block after them."""
    root, sort, inner, trailing = (NifFormat.NiNode(), NifFormat.NiSortAdjustNode(), NifFormat.NiNode(),
                                   NifFormat.NiNode())
    root.name, sort.name, inner.name, trailing.name = b'Root', b'Sort', b'Inner', b'Trailing'
    root.add_child(sort)
    sort.add_child(inner)
    root.add_child(trailing)
    data = NifFormat.Data(version=MORROWIND)
    data.roots = [root]
    out = io.BytesIO()
    data.write(out)
    raw = out.getvalue()
    name = b'NiNode'
    last = raw.rfind(len(name).to_bytes(4, 'little') + name)
    block = len(accumulator).to_bytes(4, 'little') + accumulator.encode('ascii')
    count = raw.index(b'\n') + 1 + 4
    blocks = int.from_bytes(raw[count:count + 4], 'little')
    footer = raw.rfind((1).to_bytes(4, 'little') + (0).to_bytes(4, 'little'))
    assert last < footer
    return raw[:count] + (blocks + 1).to_bytes(4, 'little') + raw[count + 4:footer] + block + raw[footer:]


@pytest.mark.parametrize('accumulator', ['NiAlphaAccumulator', 'NiClusterAccumulator'])
def test_a_sorted_mesh_is_read_and_loses_no_node(accumulator):
    """The empty accumulator block does not fail the file, and the sort node becomes one Skyrim knows."""
    data = NifFormat.Data()
    data.read(io.BytesIO(_sorted_mesh(accumulator)))
    data.roots = [r for r in data.roots if isinstance(r, NifFormat.NiNode)]
    assert convert_legacy_nodes(data) == 1
    nodes = [b for b in data.roots[0].tree() if isinstance(b, NifFormat.NiNode)]
    assert {bytes(n.name) for n in nodes} == {b'Root', b'Sort', b'Inner', b'Trailing'}
    assert {type(n).__name__ for n in nodes} == {'NiNode'}


def _flipbook_mesh(swing: bool) -> bytes:
    """A Morrowind file: root > a one-second NiFltAnimationNode of four nodes, as OpenMW reads its bytes."""
    root, book = NifFormat.NiNode(), NifFormat.NiFltAnimationNode()
    root.name, book.name, book.duration = b'Root', b'Digits', 1.0
    book.flags = 0x40 if swing else 0
    root.add_child(book)
    for i in range(4):
        digit = NifFormat.NiNode()
        digit.name = b'Digit%d' % i
        book.add_child(digit)
    data = NifFormat.Data(version=MORROWIND)
    data.roots = [root]
    out = io.BytesIO()
    data.write(out)
    return out.getvalue()


def _shown(sequence, time: float) -> list:
    """The names of the frames a sequence shows at `time`."""
    out = []
    for block in sequence.controlled_blocks:
        keys = [k for k in block.interpolator.data.data.keys if k.time <= time]
        if keys[-1].value:
            out.append(bytes(block.node_name))
    return out


def test_a_written_flipbook_shows_one_frame_at_rest(tmp_path):
    """Through the whole converter: an item no record places as scenery has no animation, so its other frames are hidden."""
    (tmp_path / 'book.nif').write_bytes(_flipbook_mesh(False))
    convert_nif(str(tmp_path / 'book.nif'), str(tmp_path / 'out.nif'))
    data = NifFormat.Data()
    data.read(io.BytesIO((tmp_path / 'out.nif').read_bytes()))
    frames = [b for b in data.roots[0].tree() if bytes(getattr(b, 'name', b'')).endswith(b' Frame')]
    assert [f.flags & 1 for f in frames] == [0, 1, 1, 1]


def test_a_repeated_child_shows_its_one_frame_again():
    """A child listed twice is one frame shown twice; each text-key group plays its own stretch of the turns."""
    data = NifFormat.Data()
    data.read(io.BytesIO(_flipbook_mesh(False)))
    book = data.roots[0].children[0]
    book.children[3] = book.children[1]
    keys = NifFormat.NiTextKeyExtraData()
    keys.num_text_keys = 4
    keys.text_keys.update_size()
    for key, (text, time) in zip(keys.text_keys, (('Rise: Start', 0), ('Rise: Stop', .5), ('Fall: Start', .5), ('Fall: Stop', 1))):
        key.value, key.time = text, time
    data.blocks.append(keys)
    assert convert_legacy_nodes(data) == 1
    root = data.roots[0]
    assert len(root.children[0].children) == 3 and animate_timeline(data, root, keyed=True) == 2
    clips = {bytes(seq.name): [_shown(seq, t) for t in (.1, .3)] for seq in root.controller.controller_sequences}
    assert clips == {b'Rise': [[b'Digit0 Frame'], [b'Digit1 Frame']], b'Fall': [[b'Digit2 Frame'], [b'Digit1 Frame']]}


@pytest.mark.parametrize('swing, step, order', [(False, 0.25, (0, 1, 2, 3)), (True, 0.125, (0, 1, 2, 3, 2, 1))])
def test_a_flipbook_node_shows_its_children_in_turn(swing, step, order):
    """Read, rewritten as nodes Skyrim knows, and played as one looping Idle; at rest only the first child is drawn."""
    data = NifFormat.Data()
    data.read(io.BytesIO(_flipbook_mesh(swing)))
    assert convert_legacy_nodes(data) == 1
    root = data.roots[0]
    assert {type(b).__name__ for b in root.tree()} == {'NiNode'}
    frames = root.children[0].children
    assert [f.flags & 1 for f in frames] == [0, 1, 1, 1]
    assert animate_timeline(data, root, keyed=False) == 1
    idle = root.controller.controller_sequences[0]
    assert bytes(idle.name) == b'Idle' and idle.stop_time == pytest.approx(step * len(order))
    assert [_shown(idle, step * (n + 0.5)) for n in range(len(order))] == [[b'Digit%d Frame' % i] for i in order]
