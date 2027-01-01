"""FO3/FNV talking activators' parting greetings move to a scene topic of their activator."""

import struct

from tes5_import.base.writer import pack_record, pack_string_subrecord
from tes5_import.dialogue import talker_greetings_falloutnv as greets
from tes5_import.overrides.builder import apply_changes, split_subrecords


class _Writer:
    """Mints one id per key."""

    def derive_formid(self, region, key):
        """A stable fake id."""
        return 0x01800000 | (sum(map(ord, f'{region}{key}')) & 0xFFFF)


def _line(fid, flags, *speakers, quest='00000010'):
    """A GREETING line of `quest` that each of `speakers` says."""
    rec = {'FormID': fid, 'ParentDIAL': '000000C8', 'DATA.Flags': str(flags), 'QSTI.Quest': quest,
           'ConditionCount': str(len(speakers))}
    for i, speaker in enumerate(speakers):
        rec[f'Condition[{i}].Raw'] = struct.pack('<IfHHIIII', 0, 1.0, 72, 0, speaker, 0, 0, 0).hex()
    return rec


def _plugin(lines, script=''):
    """A plugin with an intercom (id 30), its placed reference `DoorRef`, two quests and `lines`."""
    return {'DIAL': [{'FormID': '000000C8', 'EditorID': 'GREETING'}],
            'TACT': [{'FormID': '00000030', 'EditorID': 'Intercom', 'VNAM': '00000040'}],
            'REFR': [{'FormID': '00000050', 'EditorID': 'DoorRef', 'NAME': '00000030'}],
            'SCPT': [{'FormID': '00000060', 'SCTX': script}],
            'QUST': [{'FormID': '00000010', 'DATA.Priority': '5'}, {'FormID': '00000011', 'DATA.Priority': '60'}],
            'INFO': lines}


def test_only_the_activators_own_goodbye_lines_move(monkeypatch):
    """Goodbye lines of the intercom move, the higher quest's first; a menu greeting and another's line stay."""
    monkeypatch.setattr(greets, 'tact_voice', lambda rec: 1)
    monkeypatch.setattr(greets, 'read_getisid_fids', lambda rec, positive_only: {
        struct.unpack_from('<I', bytes.fromhex(rec[k]), 12)[0] for k in rec if k.endswith('.Raw')})
    lines = [_line('00000001', 1, 0x30), _line('00000002', 5, 0x30, quest='00000011'), _line('00000003', 0, 0x30),
             _line('00000004', 1, 0x31)]
    plugin = _plugin(lines)
    (tact, name, topic), = greets.move_parting_greetings(plugin, {}, _Writer())
    assert (tact, name) == (0x30, 'Intercom')
    moved = [rec['FormID'] for rec in plugin['INFO'] if rec['ParentDIAL'] != '000000C8']
    assert moved == ['00000002', '00000001']
    assert int(plugin['DIAL'][-1]['FormID'], 16) & 0xFFFFFF == topic & 0xFFFFFF


def test_a_talker_a_script_greets_through_keeps_its_lines(monkeypatch):
    """`DoorRef.SayTo player GREETING` says the lines from GREETING, so they stay there."""
    monkeypatch.setattr(greets, 'tact_voice', lambda rec: 1)
    monkeypatch.setattr(greets, 'read_getisid_fids', lambda rec, positive_only: {0x30})
    plugin = _plugin([_line('00000001', 1, 0x30)], r'begin OnActivate\r\nDoorRef.SayTo player GREETING\r\nend')
    assert greets.move_parting_greetings(plugin, {}, _Writer()) == []


def test_an_overridden_activator_carries_the_script():
    """A plugin's copy of a master's intercom, otherwise unchanged, gets TES4_TalkerGreets on the master's record."""
    base = {'Signature': 'TACT', 'FormID': '00000030', 'EditorID': 'Intercom'}
    plugin = {'TACT': [dict(base)]}
    greets.attach_talker_scripts(plugin, {0x30: 0x01800001})
    record, = plugin['TACT']
    changes = {key: value for key, value in record.items() if base.get(key) != value}
    master = pack_record('TACT', 0x30, 0, pack_string_subrecord('EDID', 'Intercom'))
    built, _applied, unmapped = apply_changes(master, changes, record, base)
    assert not unmapped
    assert [sig for sig, _data in split_subrecords(built)][:2] == [b'EDID', b'VMAD'] and b'TES4_TalkerGreets' in built
