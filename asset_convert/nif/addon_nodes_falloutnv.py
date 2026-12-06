"""FO3/FNV addon nodes: a mesh's `BSValueNode` names an ADDN by index.

Skyrim resolves the node's value against every loaded ADDN's `DATA` index,
and Skyrim.esm already owns 0-88, so FNV's own 0-36 would spawn vanilla
effects. Both the converted ADDN records and every mesh's addon nodes move
to `addon_index`.
See: docs/commentary/tes4_export_falloutnv.md#addon-nodes
"""

#: Offset added to a FO3/FNV ADDN index, clear of the vanilla and DLC indexes.
ADDON_INDEX_BASE = 20000
_PREFIX = b'AddOnNode'


def addon_index(index: int) -> int:
    """The Skyrim ADDN index of a FO3/FNV one."""
    return ADDON_INDEX_BASE + index


def _renamed(name: bytes, value: int) -> bytes:
    """`AddOnNode<old N><suffix>` with the converted index, any `@#n` suffix kept; other names unchanged."""
    if not name.startswith(_PREFIX):
        return name
    rest = name[len(_PREFIX):]
    digits = len(rest) - len(rest.lstrip(b'0123456789'))
    return _PREFIX + str(value).encode() + rest[digits:]


def remap_addon_nodes(data) -> int:
    """Move every `AddOnNode<N>` BSValueNode (name and value) to its
    converted index, and the sequence entries naming it; returns the number
    moved. Matched by class name, so the importer can share `addon_index`
    without loading pyffi.
    See: docs/commentary/tes4_export_falloutnv.md#addon-nodes
    """
    renamed, moved = {}, 0
    for block in data.blocks:
        if type(block).__name__ == 'BSValueNode' and block.value < ADDON_INDEX_BASE:
            block.value = addon_index(block.value)
            old = bytes(block.name)
            block.name = renamed[old] = _renamed(old, block.value)
            moved += 1
    for block in data.blocks:
        if type(block).__name__ == 'NiControllerSequence':
            for cb in block.controlled_blocks:
                cb.node_name = renamed.get(bytes(cb.node_name or b''), cb.node_name)
    return moved
