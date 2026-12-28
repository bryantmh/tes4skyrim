"""The shared birthsigns' spells packaged into LegacyRuntime.esp (tools/release/sign_spells.py)."""
import struct

import pytest

from tes5_import.base.text_reader import get_formid_index_offset
from tools.release import sign_spells

_SELF_ABILITY = {'Signature': 'SPEL', 'SPIT.Type': '4', 'SPIT.Cost': '0', 'SPIT.Flags': '0'}


def _spell(fid: str, edid: str, code: str, value: str) -> dict:
    """An ability with one effect of magnitude 10."""
    return {**_SELF_ABILITY, 'FormID': fid, 'EditorID': edid, 'FULL': edid, 'EffectCount': '1',
            'Effect[0].EFID': code, 'Effect[0].Magnitude': '10', 'Effect[0].Area': '0', 'Effect[0].Duration': '0',
            'Effect[0].Type': 'Self', 'Effect[0].ActorValue': value}


def _records(_folder, _plugin, _types) -> dict:
    """A game's Fortify Attribute with its own art, one sign's ability and a spell no sign gives."""
    owner = {'_plugin': 'Game.esm', '_masters': []}
    return {'SPEL': [{**_spell('00000A01', 'SignLady', 'FOAT', '5'), **owner},
                     {**_spell('00000A02', 'Other', 'FOAT', '0'), **owner}],
            'MGEF': [{'Signature': 'MGEF', 'FormID': '00000B01', 'EditorID': 'FOAT', 'FULL': 'Fortify Attribute',
                      'DATA.Flags': '1055858', 'DATA.School': '5', 'DATA.Light': '0003AB82',
                      'DATA.EffectShader': '000562C8', **owner}]}


@pytest.fixture
def signs(monkeypatch):
    """`sign_spells` for one sign giving SignLady."""
    plan = {'birthsign': {'rows': [{'ids': ['Game.esm@00000A01']}]}}
    monkeypatch.setattr(sign_spells, 'shared_plan', lambda *_: ('oblivion', plan, ('x', 'Game.esm')))
    monkeypatch.setattr(sign_spells, 'chargen_records', _records)
    return sign_spells.sign_spells('export')


def _form_ids(blob: bytes) -> list:
    """The FormIDs of packed records."""
    ids, at = [], 0
    while at < len(blob):
        size, _flags, fid = struct.unpack_from('<III', blob, at + 4)
        ids.append(fid)
        at += 24 + size
    return ids


def test_a_signs_spell_is_copied_under_an_id_of_the_runtimes_plugin(signs):
    """One row names the copy; the spell no sign gives is left out."""
    records, rows = signs
    copies = [row for row in rows if row.startswith('signspell.')]
    assert _form_ids(records['SPEL']) == [int(copies[0].split('|')[1], 16)]
    assert len(copies) == 1 and copies[0].startswith('signspell.Game.esm@00000A01=LegacyRuntime.esp|01')


def test_the_copys_attribute_effect_is_listed_for_the_runtime(signs):
    """Fortify Endurance is TES3 effect 79 on attribute 5, on a record the plugin holds."""
    records, rows = signs
    listed = [row for row in rows if row.startswith('signeffect.')]
    assert listed and all(row.endswith('=79:5') for row in listed)
    assert {int(row.split('|')[1][:8], 16) for row in listed} <= set(_form_ids(records['MGEF']))


def test_a_copy_names_none_of_its_games_records(signs):
    """The source game's light and shader are not in LegacyRuntime.esp."""
    effects = signs[0]['MGEF']
    assert struct.pack('<I', 0x0103AB82) not in effects and struct.pack('<I', 0x010562C8) not in effects


def test_the_importers_formid_offset_is_put_back(signs):
    """Packaging in the importer's process leaves its FormID offset as it was."""
    assert signs and get_formid_index_offset() == 0
