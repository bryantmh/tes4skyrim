"""A master record copied into a child has every FormID restated.

See: docs/commentary/tes5_import_override.md#restating-a-copied-record
"""

import struct

from script_convert.pipeline import build_vmad_quest_fragments, build_vmad_quest_script
from tes5_import.base.tes5_reader import subrecords
from tes5_import.base.writer import pack_record, pack_subrecord
from tes5_import.overrides.formid_shift import shift_record

MAP = {6: 9}
OWN, MOVED = 0x06001234, 0x09001234


def _u32(*values) -> bytes:
    """The values as little-endian u32s."""
    return struct.pack(f'<{len(values)}I', *values)


def _shifted(sig: str, *subs) -> list:
    """The payloads of a record of `subs` [(tag, payload)] after the shift."""
    record = pack_record(sig, OWN, 0, b''.join(pack_subrecord(tag, data) for tag, data in subs))
    out = shift_record(record, MAP)
    assert struct.unpack_from('<I', out, 12)[0] == MOVED
    return [data for _, data in subrecords(out[24:])]


def test_npc_packages_and_info_choices_move():
    """The two lists whose dead entries hang Skyrim's load; a shared master's id stays."""
    assert _shifted('NPC_', ('PKID', _u32(OWN)), ('PKID', _u32(0x01000007))) == [_u32(MOVED), _u32(0x01000007)]
    assert _shifted('INFO', ('TCLT', _u32(OWN))) == [_u32(MOVED)]


def test_only_the_fields_of_that_record_move():
    """A tag is read as its record means it: a CELL's CNAM is no FormID, and a stride skips the counts."""
    assert _shifted('CELL', ('CNAM', _u32(OWN))) == [_u32(OWN)]
    assert _shifted('REGN', ('RDWT', _u32(OWN, OWN, OWN))) == [_u32(MOVED, OWN, MOVED)]


def test_condition_moves_what_its_function_reads():
    """GetIsID's parameter and a compared global move; GetActorValue's number does not."""
    def ctda(kind, comp, func, first, run_on=0, ref=0):
        """One CTDA payload."""
        return struct.pack('<B3xIHxxIIIIi', kind, comp, func, first, 0, run_on, ref, -1)
    assert _shifted('INFO', ('CTDA', ctda(4, OWN, 72, OWN, 2, OWN))) == [ctda(4, MOVED, 72, MOVED, 2, MOVED)]
    assert _shifted('INFO', ('CTDA', ctda(0, OWN, 14, OWN, 0, OWN))) == [ctda(0, OWN, 14, OWN, 0, OWN)]


def test_package_values_move_by_type():
    """PLDT and PDTO move only as references; CNAM as the combat style or an ObjectList input."""
    subs = [('CNAM', _u32(OWN)), ('PKCU', _u32(1, OWN, 1)), ('ANAM', b'Float\0'), ('CNAM', _u32(OWN)),
            ('ANAM', b'ObjectList\0'), ('CNAM', _u32(OWN)), ('PLDT', _u32(0, OWN, 5)), ('PLDT', _u32(8, OWN, 5))]
    out = _shifted('PACK', *subs)
    assert [out[i] for i in (0, 1, 3, 5, 6, 7)] == [
        _u32(MOVED), _u32(1, MOVED, 1), _u32(OWN), _u32(MOVED), _u32(0, MOVED, 5), _u32(8, OWN, 5)]


def test_quest_scripts_move_past_a_bool_and_in_its_aliases():
    """A Bool property is one byte, and the scripts of a quest's aliases bind records too."""
    def script(fid):
        """An attached script with a Bool before its object, and an alias script."""
        return build_vmad_quest_script('S', {'On': ('bool', True), 'Ref': ('object', fid)},
                                       [(3, [('A', {'Ref': fid})])], fid)
    assert _shifted('QUST', ('VMAD', script(OWN))) == [script(MOVED)]

    def fragments(fid):
        """A stage fragment with a property, and an alias script."""
        return build_vmad_quest_fragments('Q', [(10, 0)], {'P': fid}, None, [(3, [('A', {'Ref': fid})])], fid)
    assert _shifted('QUST', ('VMAD', fragments(OWN))) == [fragments(MOVED)]


def test_navmesh_links_and_oversized_payloads_move():
    """An NVNM's cell, linked mesh and door move, and a payload past 64 KB keeps its length."""
    def nvnm(fid):
        """An interior mesh with one vertex, no triangles, one link and one door."""
        return (_u32(12, 0, 0, fid, 1) + _u32(OWN, OWN, OWN) + _u32(0, 1) + struct.pack('<IIH', 0, fid, 3)
                + _u32(1) + struct.pack('<HII', 2, 7, fid) + _u32(0))
    assert _shifted('NAVM', ('NVNM', nvnm(OWN))) == [nvnm(MOVED)]
    assert _shifted('LCTN', ('LCID', _u32(OWN) * 20000)) == [_u32(MOVED) * 20000]
