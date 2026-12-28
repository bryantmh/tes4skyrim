"""Cells the player must be able to sleep in: "Can't Wait" is dropped where a bed stands.

See: docs/commentary/tes5_import_world.md#cant-wait-cells-with-a-bed
"""

from .master_export import values_of
from .text_reader import get_int, get_str

#: CELL record flag 0x80000: "Can't Wait". Skyrim refuses to sleep there too.
CANT_WAIT_FLAG = 0x00080000
#: FURN MNAM flag 0x80000000: the furniture is slept in.
_SLEEP_FLAG = 0x80000000


def _bed_cells(refs: list, beds: set) -> set:
    """The cells (export hex, upper) holding a reference to one of `beds`."""
    return {get_str(r, 'ParentCELL').upper() for r in refs if get_str(r, 'NAME').upper() in beds}


def open_bed_cells(by_type: dict, master_export: dict) -> int:
    """Clear "Can't Wait" on every CELL of this plugin that holds a bed; how many it cleared.

    The master's references are read only when a flagged cell has no bed of this plugin's own.
    """
    flagged = [r for r in by_type.get('CELL', ()) if get_int(r, 'RecordFlags') & CANT_WAIT_FLAG]
    if not flagged:
        return 0
    furniture = list(by_type.get('FURN', ())) + values_of(master_export, 'FURN')
    beds = {get_str(r, 'FormID').upper() for r in furniture if get_int(r, 'MNAM.Flags') & _SLEEP_FLAG}
    cells = _bed_cells(by_type.get('REFR', ()), beds)
    if any(get_str(r, 'FormID').upper() not in cells for r in flagged):
        cells |= _bed_cells(values_of(master_export, 'REFR'), beds)
    opened = [r for r in flagged if get_str(r, 'FormID').upper() in cells]
    for rec in opened:
        rec['RecordFlags'] = str(get_int(rec, 'RecordFlags') & ~CANT_WAIT_FLAG)
    return len(opened)
