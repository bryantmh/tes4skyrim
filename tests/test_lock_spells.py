"""Open, Lock and Dispel keep their strength, and a touch spell that works a lock flies.

See: docs/commentary/tes5_import_magic.md#open-and-lock
"""

import struct

import pytest

from tes5_import.base.tes5_reader import subrecords
from tes5_import.record_types import magic, magic_variants
from tes5_import.record_types.equipment import convert_SPEL

ALL_RANGES = magic.T4_SELF | magic.T4_TOUCH | magic.T4_TARGET


class _Writer:
    """Keeps the magic effects written, by FormID."""

    masters = ('Skyrim.esm',)

    def __init__(self):
        """Nothing written yet."""
        self.effects, self.next = {}, 0x01000900

    def derive_formid(self, _site, _key, **_more) -> int:
        """The next free FormID."""
        self.next += 1
        return self.next

    def add_record(self, sig: str, data: bytes) -> None:
        """Files one packed magic effect's DATA."""
        if sig == 'MGEF':
            self.effects[struct.unpack_from('<I', data, 12)[0]] = dict(subrecords(data[24:]))[b'DATA']


@pytest.fixture
def writer(monkeypatch) -> _Writer:
    """A plugin with Open and Damage Health."""
    made = _Writer()
    monkeypatch.setattr(magic_variants, 'generated_formid', lambda w, *_a: w.derive_formid('', ''))
    magic.register_mgef_formids([{'EditorID': code, 'FormID': fid, 'FULL': code, 'DATA.Flags': str(ALL_RANGES)}
                                 for code, fid in (('OPEN', '00000801'), ('DGHE', '00000802'))])
    yield made
    magic.register_mgef_formids([])


def deliveries(writer: _Writer, *slots) -> tuple:
    """(the spell's delivery, each effect's) of a spell with these (code, range) slots."""
    rec = {'FormID': '00000900', 'EditorID': 'Spell', 'EffectCount': str(len(slots))}
    for i, (code, kind) in enumerate(slots):
        rec.update({f'Effect[{i}].EFID': code, f'Effect[{i}].Type': kind, f'Effect[{i}].Magnitude': '20'})
    parts = subrecords(convert_SPEL(rec, writer)[24:])
    spell = next(struct.unpack_from('<I', data, 20)[0] for sig, data in parts if sig == b'SPIT')
    effects = [struct.unpack('<I', data)[0] for sig, data in parts if sig == b'EFID']
    return spell, [struct.unpack_from('<I', writer.effects[fid], magic.O_CASTING_TYPE + 4)[0] for fid in effects]


@pytest.mark.parametrize('code', ['OPEN', 'LOCK', 'DSPL'])
def test_the_source_flags_decide_the_strength(code):
    """No Magnitude only where the source authors it."""
    kept = magic._convert_flags(ALL_RANGES, code, magic.EFFECT_ARCHETYPES[code][0], magic.AV_NONE)
    assert not kept & magic.F_NO_MAGNITUDE
    authored = magic._convert_flags(ALL_RANGES | magic.T4_NO_MAGNITUDE, code, magic.EFFECT_ARCHETYPES[code][0], magic.AV_NONE)
    assert authored & magic.F_NO_MAGNITUDE


def test_a_touch_open_spell_flies(writer):
    """Every touch effect of a spell that works a lock is Aimed, and the spell with them."""
    assert deliveries(writer, ('OPEN', 'Touch'), ('DGHE', 'Touch')) == (2, [2, 2])


def test_other_touch_spells_still_touch(writer):
    """A touch spell that works no lock keeps Target Actor."""
    assert deliveries(writer, ('DGHE', 'Touch')) == (3, [3])
