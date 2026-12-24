"""The Self effects of an item that reaches someone else become a spell cast on the caster.

See: docs/commentary/tes5_import_magic.md#self-half
"""

import struct

import pytest

from tes5_import.base.tes5_reader import subrecords
from tes5_import.record_types import magic, magic_variants
from tes5_import.record_types.equipment import convert_ALCH, convert_ENCH, convert_SGST, convert_SPEL
from tes5_import.record_types.split_summon import with_slots


class _Writer:
    """Keeps what is written, by signature."""

    masters = ('Skyrim.esm',)

    def __init__(self):
        """Nothing written yet."""
        self.records, self.next = {}, 0x01000900

    def derive_formid(self, _site, _key, **_more) -> int:
        """The next free FormID."""
        self.next += 1
        return self.next

    def add_record(self, sig: str, data: bytes) -> None:
        """Files one packed record."""
        self.records.setdefault(sig, []).append(data)


@pytest.fixture
def writer(monkeypatch) -> _Writer:
    """A plugin with Restore Health and Damage Health."""
    made = _Writer()
    monkeypatch.setattr(magic_variants, 'generated_formid', lambda w, *_a: w.derive_formid('', ''))
    magic.register_mgef_formids([
        {'EditorID': code, 'FormID': fid, 'FULL': name, 'DATA.Flags': str(magic.T4_SELF | magic.T4_TOUCH)}
        for code, fid, name in (('REHE', '00000801', 'Restore Health'), ('DGHE', '00000802', 'Damage Health'))])
    yield made
    magic.register_mgef_formids([])


def item(*ranges, **more) -> dict:
    """A record with Restore Health on each Self range and Damage Health on every other."""
    rec = {'FormID': '00000900', 'EditorID': 'Kiss', 'EffectCount': str(len(ranges)), **more}
    for i, kind in enumerate(ranges):
        rec.update({f'Effect[{i}].EFID': 'REHE' if kind == 'Self' else 'DGHE', f'Effect[{i}].Type': kind,
                    f'Effect[{i}].Magnitude': '5', f'Effect[{i}].Duration': '1'})
    return rec


def effects(record: bytes) -> list:
    """The magnitude of each effect a packed record carries."""
    return [struct.unpack_from('<f', data)[0] for sig, data in subrecords(record[24:]) if sig == b'EFIT']


def test_a_mixed_spell_casts_its_self_half(writer):
    """Vampire's Kiss: the victim's damage and one script effect; the healing is a spell of its own."""
    assert effects(convert_SPEL(item('Touch', 'Self', Signature='SPEL'), writer)) == [5.0, 0.0]
    assert [effects(half) for half in writer.records['SPEL']] == [[5.0]]
    assert any(b'Restore Health on Self' in mgef and b'TES4_SelfHalfEffect' in mgef for mgef in writer.records['MGEF'])


def test_a_strike_gives_a_self_effect_to_the_wielder(writer):
    """A weapon's enchantment strikes, even when all of its effects are Self."""
    rec = item('Self', Signature='ENCH', **{'ENIT.Type': '2'})
    assert effects(convert_ENCH(rec, writer)) == [0.0] and len(writer.records['SPEL']) == 1


@pytest.mark.parametrize('convert, rec', [
    (convert_SPEL, item('Self', 'Self', Signature='SPEL')), (convert_SPEL, item('Touch', 'Touch', Signature='SPEL')),
    (convert_ENCH, item('Self', Signature='ENCH', **{'ENIT.Type': '3'})), (convert_ALCH, item('Self', Signature='ALCH')),
    (convert_SGST, item('Touch', 'Self', Signature='SGST')),
])
def test_other_items_keep_their_effects(writer, convert, rec):
    """One range, worn, drunk, or a sigil stone: nothing is split."""
    assert set(effects(convert(rec, writer))) == {5.0} and 'SPEL' not in writer.records


def test_a_renumbered_effect_keeps_its_script():
    """The script a script effect names moves with it."""
    rec = {'EditorID': 'X', 'EffectCount': '2', 'Effect[1].EFID': 'SEFF', 'ScriptEffect[1].FormID': '0000ABCD'}
    assert with_slots(rec, [1], '')['ScriptEffect[0].FormID'] == '0000ABCD'
