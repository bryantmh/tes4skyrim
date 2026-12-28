"""Item entries of an actor, container or leveled list: `(FormID, count)`, with an authored condition after it.

See: docs/commentary/tes_runtime_condition.md#authored-condition
"""

import struct

from .text_reader import get_float
from .writer import pack_subrecord


def worn(rec: dict, key: str) -> tuple:
    """`(condition,)` when the entry `key` is authored worn (0-1), else ()."""
    condition = get_float(rec, f'{key}.Condition', 1.0)
    return (condition,) if condition != 1.0 else ()


def coed(condition: float) -> bytes:
    """An ownerless COED's payload."""
    return struct.pack('<IIf', 0, 0, condition)


def condition_sub(condition: float = 1.0) -> bytes:
    """The ownerless COED that gives the entry before it `condition`; b'' for a whole item."""
    return pack_subrecord('COED', coed(condition)) if condition != 1.0 else b''


def item_sub(fid: int, count: int, condition: float = 1.0) -> bytes:
    """An entry's CNTO, and its COED when worn."""
    return pack_subrecord('CNTO', struct.pack('<Ii', fid, count)) + condition_sub(condition)
