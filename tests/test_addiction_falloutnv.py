"""Fallout's addictions: the exported fields, the converted chem and withdrawal, the notice, the stat.

See: docs/commentary/tes5_import_addiction_falloutnv.md
"""

import struct

import pytest

from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph
from tes4_export.record_types import falloutnv as export_fnv
from tes4_export.tes4_reader import Record, Subrecord
from tes5_import.record_types import addiction_falloutnv as addiction
from tes5_import.record_types import equipment, magic_variants, world_falloutnv

_JET = {'FormID': '00015164', 'EditorID': 'Jet', 'FULL': 'Jet', 'ENIT.Value': '20', 'ENIT.Flags': '1',
        'ENIT.Withdrawal': '00033067', 'ENIT.AddictionChance': '0.2', 'EffectCount': '1',
        'Effect[0].EFID': 'Skyrim:0000014B', 'Effect[0].Magnitude': '30', 'Effect[0].Duration': '108000'}
_GRAPE = {**_JET, 'FULL': 'Grape Mentats', 'ENIT.AddictionChance': '0'}
_WITHDRAWAL = {'FormID': '00033067', 'EditorID': 'WithdrawalJet', 'SPIT.Type': '10', 'EffectCount': '0'}


class _Writer:
    """Just enough PluginWriter: a fresh id per derive, and what was added."""

    def __init__(self):
        self.added = []

    def derive_formid(self, sig: str, edid: str) -> int:
        """A stand-in id per derive."""
        return 0x01000100 + len(self.added)

    def add_record(self, sig: str, data: bytes) -> None:
        """Keep what was written, by signature."""
        self.added.append((sig, data))


@pytest.fixture
def writer(monkeypatch):
    """A Fallout run's writer with the addiction records made."""
    monkeypatch.setattr(world_falloutnv, '_is_fallout', True, raising=False)
    magic_variants.reset()
    out = _Writer()
    sounds = [{'FormID': '0003DC5D', 'EditorID': 'UIHealthChemsAddicted'}]
    addiction.create_addiction_records(out, None, {'SOUN': sounds, 'SPEL': [_WITHDRAWAL], 'ALCH': [_JET, _GRAPE]}, {}, True)
    yield out
    addiction.create_addiction_records(out, None, {}, {}, False)


def _subs(record: bytes) -> list:
    """(signature, payload) of each subrecord."""
    out, at = [], 24
    while at < len(record):
        size = struct.unpack_from('<H', record, at + 4)[0]
        out.append((record[at:at + 4], record[at + 6:at + 6 + size]))
        at += 6 + size
    return out


def test_export_names_withdrawal_and_monitor():
    """ENIT's withdrawal and chance are exported, and the Usage Monitor by Skyrim's form."""
    rec = Record(type='ALCH', data_size=0, flags=0, form_id=0x15164)
    rec.subrecords = [Subrecord('ENIT', struct.pack('<iIIfI', 20, 1, 0x33067, 0.2, 0)),
                      Subrecord('EFID', struct.pack('<I', 0x14F)),
                      Subrecord('EFIT', struct.pack('<IIIIi', 30, 0, 108000, 0, -1))]
    lines = []
    export_fnv._emit_alch_deltas(lines, rec)
    assert {'ENIT.Withdrawal=00033067', 'ENIT.AddictionChance=0.2', 'Effect[0].EFID=Skyrim:0000014B'} <= set(lines)


def _entries(subs: list) -> list:
    """(MGEF, duration, condition functions) of each effect entry."""
    out = []
    for sig, data in subs:
        if sig == b'EFID':
            out.append([struct.unpack('<I', data)[0], 0, []])
        elif sig == b'EFIT':
            out[-1][1] = struct.unpack_from('<I', data, 8)[0]
        elif sig == b'CTDA':
            out[-1][2].append(struct.unpack_from('<H2xI', data, 8))
    return out


def test_chem_holds_its_withdrawal_off(writer):
    """A chem ends with the hold that lasts as long as it does; the engine is given nothing to roll for."""
    subs = _subs(equipment.convert_ALCH({**_JET, 'EffectCount': '2', 'Effect[1].EFID': '', 'Effect[1].Duration': '240'},
                                        writer))
    assert dict(subs)[b'ENIT'][8:] == bytes(12)
    assert _entries(subs)[-1][1] == 240


def test_quest_rolls_for_each_chem(writer):
    """The quest lists each chem that can addict, and its player alias carries the script that hears each dose."""
    quest = next(data for sig, data in writer.added if sig == 'QUST')
    vmad = dict(_subs(quest))[b'VMAD']
    assert b'You have become addicted to Jet.' in vmad and struct.pack('<If', 1, 30.0) in vmad
    assert vmad.endswith(b'TES4_ChemTaker' + bytes(3)) and dict(_subs(quest))[b'ALFR'] == struct.pack('<I', 0x14)
    assert b'Grape' not in vmad


def test_withdrawal_is_an_ability_held_off_by_its_chem(writer):
    """A withdrawal is an Ability, every effect of it off while the hold lasts, with the marker the runtime reads."""
    chem = {**_JET, 'EffectCount': '1', 'Effect[0].EFID': '', 'Effect[0].Duration': '240'}
    hold = _entries(_subs(b' ' * 24 + addiction.chem_hold(chem)))[0][0]
    subs = _subs(equipment.convert_SPEL(_WITHDRAWAL, writer))
    spit = struct.unpack_from('<IIIfII', dict(subs)[b'SPIT'])
    assert spit[2] == 4 and spit[4:] == (0, 0)
    entries = _entries(subs)
    assert all(conditions[0] == (214, hold) for _, _, conditions in entries)
    assert entries[-1][0] == addiction.withdrawn_marker()


def test_stat_reads_the_global():
    """`GetPCMiscStat "Times Addicted"` reads the count the notice keeps; the addiction tutorial waits for it."""
    body = 'scn T\nbegin GameMode\nif GetPCMiscStat "Times Addicted" > 0\nplayer.kill\nendif\nend\n'
    out = ScriptConverter(CrossRefGraph()).convert_standalone('T', body, 'Quest', 'T')
    assert 'GlobalVariable Property TES4TimesAddicted Auto' in out and 'TES4TimesAddicted.GetValueInt()' in out
