"""FO3/FNV destruction data: exported as DEST.* keys, written back at the converted type's Skyrim position.

See: docs/commentary/tes4_export_falloutnv.md#destruction-data
"""
import struct

from tes4_export.record_types.destruction_falloutnv import emit_destruction
from tes4_export.tes4_reader import Record, Subrecord
from tes5_import.base.text_reader import unescape_value
from tes5_import.base.writer import pack_record, pack_subrecord
from tes5_import.record_types.destruction import with_destruction


def _subs(record: bytes) -> list:
    """The (signature, data) pairs of a packed record."""
    out, pos = [], 24
    while pos < len(record):
        size = struct.unpack_from('<H', record, pos + 4)[0]
        out.append((record[pos:pos + 4].decode(), record[pos + 6:pos + 6 + size]))
        pos += 6 + size
    return out


def _exported() -> dict:
    """A one-stage vertibird DEST as the exporter writes it."""
    subs = [Subrecord('EDID', b'Bus\0'), Subrecord('DEST', struct.pack('<iBBH', 500, 1, 1, 0)),
            Subrecord('DSTD', struct.pack('<BBBBiIIi', 0, 0, 3, 4, 0, 0x000AC3B0, 0x00012345, 2)),
            Subrecord('DMDL', b'vehicles\\bus_dead.nif\0'), Subrecord('DSTF', b'')]
    lines = []
    emit_destruction(lines, Record('ACTI', 0, 0, 0x000AC3AE, subs))
    return {k: unescape_value(v) for k, v in (line.split('=', 1) for line in lines)}


def test_the_export_writes_every_stage_field_and_its_model():
    """Header, stage fields (FormIDs in hex) and the stage's DMDL."""
    rec = _exported()
    assert rec['DEST.Health'] == '500' and rec['DEST.Count'] == '1'
    assert rec['DEST.Stage[0].DamageStage'] == '3' and rec['DEST.Stage[0].Flags'] == '4'
    assert rec['DEST.Stage[0].Explosion'] == '000AC3B0'
    assert rec['DEST.Stage[0].Model'] == 'vehicles\\bus_dead.nif'


def test_an_activator_gets_dest_after_its_model_and_before_its_keywords():
    """DEST lands after MODL, before KSIZ; Debris is nulled and DSTF ends the stage."""
    body = (pack_subrecord('EDID', b'Bus\0') + pack_subrecord('MODL', b'x.nif\0')
            + pack_subrecord('KSIZ', struct.pack('<I', 0)))
    out = with_destruction(_exported(), pack_record('ACTI', 0x10, 0, body))
    assert [s for s, _ in _subs(out)] == ['EDID', 'MODL', 'DEST', 'DSTD', 'DMDL', 'DSTF', 'KSIZ']
    assert struct.unpack_from('<I', out, 4)[0] == len(out) - 24
    dstd = dict(_subs(out))['DSTD']
    assert struct.unpack('<BBBBiIIi', dstd)[6:] == (0, 0)


def test_a_record_without_dest_or_of_a_type_without_one_is_unchanged():
    """No DEST keys, or a STAT output, leaves the bytes alone."""
    record = pack_record('ACTI', 0x10, 0, pack_subrecord('EDID', b'A\0'))
    assert with_destruction({}, record) == record
    stat = pack_record('STAT', 0x10, 0, pack_subrecord('EDID', b'A\0'))
    assert with_destruction(_exported(), stat) == stat
