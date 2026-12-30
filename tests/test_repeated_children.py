"""A child a source node links twice is kept once.

See: docs/commentary/asset_convert_nif.md#a-child-linked-twice
"""
from asset_convert.nif.nif_converter import _compact_children
from asset_convert.nif.nifcore import NifFormat


def test_a_repeated_link_and_an_empty_slot_go():
    """Order is kept, and two distinct shapes stay two."""
    node, first, second = NifFormat.NiNode(), NifFormat.NiTriShape(), NifFormat.NiTriShape()
    node.num_children = 4
    node.children.update_size()
    for i, child in enumerate((first, first, None, second)):
        node.children[i] = child
    _compact_children(node)
    assert node.num_children == 2 and node.children[0] is first and node.children[1] is second
