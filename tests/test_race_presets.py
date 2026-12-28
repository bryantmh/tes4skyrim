"""The race menu's presets a plugin adds. See: docs/commentary/tes4_export_redguard.md#new-character"""

import struct
from collections import defaultdict
from types import SimpleNamespace

from tes5_import.base import vanilla_races
from tes5_import.base.tes5_reader import subrecords
from tes5_import.record_types import race_presets

RACE, PRESET, TONE, OWN = 0x00013748, 0x0005B4F8, 0x000B3E87, 0x02123456


def _u32(value: int) -> bytes:
    """A little-endian U32."""
    return struct.pack('<I', value)


def _records() -> dict:
    """A race with one male skin tone layer of two tones, their colors, and its first preset."""
    layer = [(b'TINI', b'\x01\0'), (b'TINP', b'\x06\0'), (b'TINC', _u32(0x99)), (b'TINV', struct.pack('<f', 1)), (b'TIRS', b'\x4c\0'),
             (b'TINC', _u32(TONE)), (b'TINV', struct.pack('<f', 1)), (b'TIRS', b'\x4d\0')]
    npc = [(b'EDID', b'RedguardMalePreset01\0'), (b'FULL', _u32(0xEAC7)), (b'PNAM', _u32(1)), (b'PNAM', _u32(2)), (b'HCLF', _u32(3)),
           (b'NAM5', b'\xff\0'), (b'FTST', _u32(4)), (b'QNAM', bytes(12)), (b'NAM9', bytes(76)), (b'TINI', b'\x18\0'), (b'TINC', bytes(4))]
    return {(b'RACE', RACE): [(b'NAM0', b''), (b'MNAM', b''), *layer], (b'NPC_', PRESET): npc,
            (b'CLFM', TONE): [(b'CNAM', bytes((71, 51, 39, 0)))], (b'CLFM', 0x99): [(b'CNAM', bytes(4))]}


def test_preset_is_added_after_skyrims_own(monkeypatch):
    """The new NPC has its own ids and face, and the race lists it last; no Skyrim preset is written."""
    table = _records()
    for module in (vanilla_races, race_presets):
        monkeypatch.setattr(module, 'vanilla_subs', lambda sig, fid: table[sig, fid])
    monkeypatch.setattr(race_presets, 'updated_race', lambda _fid: [(b'EDID', b'R\0'), (b'RPRM', _u32(PRESET)), (b'RPRF', _u32(9))])
    monkeypatch.setattr(race_presets, 'get_formid', lambda rec, key: int(rec[key], 16))
    record = {'FormID': f'{OWN:08X}', 'EditorID': 'RGCyrusPreset', 'Copied': f'{PRESET:08X}', 'FULL': 'Cyrus',
              'Race': f'{RACE:08X}', 'Parts': '000513FF,000C3CDE', 'HairColor': '000F7565', 'Skin': f'{TONE:08X}', 'Morphs': ','.join(['0.5'] * 19)}
    made = []
    race_presets.build_race_presets({'XPRE': [record]}, SimpleNamespace(add_record=lambda sig, data: made.append((sig, data))))
    (sig, data), (race_sig, race) = made
    assert (sig, struct.unpack_from('<I', data, 12)[0]) == ('NPC_', OWN)
    subs = defaultdict(list)
    for tag, value in subrecords(data[24:]):
        subs[tag].append(value)
    assert (subs[b'EDID'], subs[b'FULL']) == ([b'RGCyrusPreset\0'], [b'Cyrus\0'])
    assert (subs[b'PNAM'], subs[b'HCLF']) == ([_u32(0x513FF), _u32(0xC3CDE)], [_u32(0xF7565)])
    assert (subs[b'TINI'], subs[b'TINC'], subs[b'TIAS']) == ([b'\x01\0'], [bytes((71, 51, 39, 0))], [b'\x4d\0'])
    assert b'FTST' not in subs and subs[b'NAM9'] == [struct.pack('<19f', *[0.5] * 19)]
    assert (race_sig, struct.unpack_from('<I', race, 12)[0]) == ('RACE', RACE)
    assert [value for _tag, value in subrecords(race[24:])] == [b'R\0', _u32(PRESET), _u32(OWN), _u32(9)]
