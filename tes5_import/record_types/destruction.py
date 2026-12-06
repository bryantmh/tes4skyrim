"""Destruction data (DEST, DSTD, DMDL, DSTF) on a converted record, at its Skyrim position.

FO3/FNV and Skyrim share the layout; the exporter writes it as DEST.* keys.
See: docs/commentary/tes4_export_falloutnv.md#destruction-data
"""
import struct

from ..base.text_reader import get_formid, get_int, get_str
from ..base.writer import pack_subrecord
from .common import pack_string_subrecord, prefix_path

_HEAD = frozenset({'EDID', 'VMAD', 'OBND', 'FULL', 'MODL', 'MODT', 'MODS'})

#: Output type -> the subrecords that come before DEST in it (xEdit wbDefinitionsTES5).
_BEFORE_DEST = {
    **dict.fromkeys(('ACTI', 'TACT', 'DOOR', 'MSTT', 'PROJ', 'FURN'), _HEAD),
    'CONT': _HEAD | {'COCT', 'CNTO', 'COED'},
    'MISC': _HEAD | {'ICON', 'MICO'},
    'WEAP': _HEAD | {'ICON', 'MICO', 'EITM', 'EAMT'},
    'LIGH': _HEAD - {'FULL'},
    'NPC_': frozenset({'EDID', 'VMAD', 'OBND', 'ACBS', 'SNAM', 'INAM', 'VTCK', 'TPLT', 'RNAM', 'SPCT', 'SPLO'}),
}


def _stage(rec: dict, i: int) -> bytes:
    """One stage: DSTD (Debris nulled: DEBR is not converted), its DMDL, then the DSTF end marker."""
    key = f'DEST.Stage[{i}]'
    dstd = struct.pack('<BBBBiIIi', get_int(rec, f'{key}.Health', 0), get_int(rec, f'{key}.Index', i),
                       get_int(rec, f'{key}.DamageStage', 0), get_int(rec, f'{key}.Flags', 0),
                       get_int(rec, f'{key}.SelfDamage', 0), get_formid(rec, f'{key}.Explosion'), 0, 0)
    model = get_str(rec, f'{key}.Model')
    dmdl = pack_string_subrecord('DMDL', prefix_path(model)) if model else b''
    return pack_subrecord('DSTD', dstd) + dmdl + pack_subrecord('DSTF', b'')


def pack_destruction(rec: dict) -> bytes:
    """The record's DEST block, or b'' when it authors none."""
    if 'DEST.Health' not in rec:
        return b''
    count = 0
    while f'DEST.Stage[{count}].Health' in rec:
        count += 1
    head = struct.pack('<iBBH', get_int(rec, 'DEST.Health', 0), count, get_int(rec, 'DEST.Flags', 0), 0)
    return pack_subrecord('DEST', head) + b''.join(_stage(rec, i) for i in range(count))


def with_destruction(rec: dict, record: bytes) -> bytes:
    """`record` (a packed record) with the source's DEST block inserted after the subrecords its type puts first."""
    before = _BEFORE_DEST.get(record[:4].decode('ascii', 'replace'))
    block = pack_destruction(rec) if before else b''
    if not block:
        return record
    pos = 24
    while pos + 6 <= len(record) and record[pos:pos + 4].decode('ascii', 'replace') in before:
        pos += 6 + struct.unpack_from('<H', record, pos + 4)[0]
    body = record[24:pos] + block + record[pos:]
    return record[:4] + struct.pack('<I', len(body)) + record[8:24] + body
