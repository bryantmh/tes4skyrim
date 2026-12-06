"""FO3/FNV destruction data (DEST, then DSTD / DMDL / DSTF per stage): the layout Skyrim kept.

See: docs/commentary/tes4_export_falloutnv.md#destruction-data
"""
import struct

from ..tes4_reader import Record, get_formid_str, get_string
from .common import escape_value

#: DSTD (20 bytes): Health %, Index, Damage Stage, Flags, Self Damage per Second, Explosion, Debris, Debris Count.
_STAGE_FIELDS = ('Health', 'Index', 'DamageStage', 'Flags', 'SelfDamage', 'Explosion', 'Debris', 'DebrisCount')


def _stage_lines(prefix: str, data: bytes) -> list:
    """One DSTD's KEY=VALUE lines; the two FormIDs as hex."""
    values = struct.unpack_from('<BBBBiIIi', data, 0)
    return [f'{prefix}.{name}={get_formid_str(v) if name in ("Explosion", "Debris") else v}'
            for name, v in zip(_STAGE_FIELDS, values)]


def emit_destruction(lines: list, rec: Record):
    """DEST.Health / Count / Flags and DEST.Stage[i].* (with .Model from the stage's DMDL), when the record has DEST."""
    stage = -1
    for sub in rec.subrecords:
        if sub.type == 'DEST' and len(sub.data) >= 6:
            health, count, flags = struct.unpack_from('<iBB', sub.data, 0)
            lines += [f'DEST.Health={health}', f'DEST.Count={count}', f'DEST.Flags={flags}']
        elif sub.type == 'DSTD' and len(sub.data) >= 20:
            stage += 1
            lines += _stage_lines(f'DEST.Stage[{stage}]', sub.data)
        elif sub.type == 'DMDL' and stage >= 0:
            lines.append(f'DEST.Stage[{stage}].Model={escape_value(get_string(sub))}')
