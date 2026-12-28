"""Header flags of an override REFERENCE (REFR/ACHR/ACRE).

An override is the master's converted bytes with the author's subrecord
changes spliced in. Whether a placed reference starts disabled, or shows at a
distance, is authored in its record HEADER, which that splice never reads.

See: docs/commentary/tes5_import_override.md#override-reference-flags
"""

import struct

from ..base.text_reader import get_int

#: TES4 signatures of placed references.
REF_SIGS = frozenset({'REFR', 'ACHR', 'ACRE'})

DELETED = 0x20
PERSISTENT = 0x400
INITIALLY_DISABLED = 0x800
VISIBLE_WHEN_DISTANT = 0x8000

#: Header bits an override takes from its author wherever the record sits.
TAKEN = INITIALLY_DISABLED | VISIBLE_WHEN_DISTANT

#: GRUP types: a cell's children, and the persistent and temporary groups inside it.
CELL_CHILDREN, PERSISTENT_CHILDREN, TEMPORARY_CHILDREN = 6, 8, 9


def merge_flags(base: int, master_export: int, plugin_export: int,
                movable: bool = False) -> int:
    """`base` with the bits the author changed set to the plugin's value.

    Persistent decides the record's group, so it is taken only when the record
    is `movable`; one that is not, or whose master record is a deleted stub
    (nothing to compare the plugin with), comes back as `base`.
    """
    changed = master_export ^ plugin_export
    if master_export & DELETED or (changed & PERSISTENT and not movable):
        return base
    authored = changed & (TAKEN | PERSISTENT)
    return (base & ~authored) | (plugin_export & authored)


def moved_path(cell_path: tuple, cell_fid: int, flags: int) -> tuple:
    """The GRUP nesting of a reference with header `flags` in the cell at `cell_path`."""
    label = struct.pack('<I', cell_fid)
    kind = PERSISTENT_CHILDREN if flags & PERSISTENT else TEMPORARY_CHILDREN
    return cell_path + ((CELL_CHILDREN, label), (kind, label))


def with_authored_flags(record: bytes, master_rec: dict, rec: dict,
                        cell_fid: int = 0, cell_path: tuple = ()) -> tuple:
    """(A reference's `record` with its author's header flags, the nesting it moves to or ()).

    `cell_fid` and `cell_path` are the converted cell the PLUGIN has the
    reference in and that cell's nesting; without a path it cannot move.
    See: docs/commentary/tes5_import_override.md#override-reference-flags
    """
    head = struct.unpack_from('<I', record, 8)[0]
    flags = merge_flags(head, get_int(master_rec, 'RecordFlags'),
                        get_int(rec, 'RecordFlags'), bool(cell_path))
    path = (moved_path(cell_path, cell_fid, flags)
            if (head ^ flags) & PERSISTENT else ())
    return record[:8] + struct.pack('<I', flags) + record[12:], path
