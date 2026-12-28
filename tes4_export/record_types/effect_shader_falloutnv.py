"""What a FO3/FNV effect shader holds past TES4's 224-byte DATA: particle rotation, holes, edge and sprite sheet.

See: docs/commentary/tes5_import_magic.md#effect-shader-tail
"""

from ..tes4_reader import Record, get_subrecord
from .common import emit_icon

#: Where TES4's DATA ends, and where FO3/FNV's does.
_TAIL_START, _TAIL_END = 224, 308


def emit_effect_shader_deltas(lines: list, rec: Record) -> None:
    """An EFSH's holes texture and the raw bytes TES4's DATA lacks."""
    emit_icon(lines, "NAM7", rec, "NAM7")
    data = get_subrecord(rec, "DATA")
    if data and len(data.data) >= _TAIL_END:
        lines.append(f"DATA.Tail={data.data[_TAIL_START:_TAIL_END].hex()}")
