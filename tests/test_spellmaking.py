"""Spellmaking's importer side: which effects are offered, their copies, and the blank spells.

See: docs/commentary/tes_runtime_spellmaking.md
"""

import json
import re
import struct
from pathlib import Path

from tes5_import.base.tes5_reader import subrecords
from tes4_export.record_types.morrowind_magic import display_name
from tes5_import.base.owned_records import MGEF_FAMILY_KEYWORDS
from tes5_import.record_types import magic, spellmaking
from tools.release.spell_slots import FID_FIRST_SLOT, SLOTS, slot_records

#: Fire Damage and Fortify Skill as Oblivion.esm flags them, and an effect it keeps out of spellmaking.
_FIRE = {'EditorID': 'FIDG', 'FormID': '01000010', 'FULL': 'Fire Damage', 'DATA.BaseCost': '7.5',
         'DATA.Flags': str(magic.T4_SELF | magic.T4_TARGET | magic.T4_SPELLMAKING)}
_SKILL = {'EditorID': 'FOSK', 'FormID': '01000011', 'FULL': 'Fortify Skill',
          'DATA.Flags': str(magic.T4_SELF | magic.T4_SPELLMAKING | magic.T4_USE_SKILL | magic.T4_NO_AREA)}
_CLOSED = {'EditorID': 'STMA', 'FormID': '01000012', 'DATA.Flags': str(magic.T4_SELF)}


class _Writer:
    """The one thing the sidecar asks of the plugin writer."""

    masters = ('Skyrim.esm',)


def _sidecar(tmp_path, monkeypatch) -> dict:
    """The sidecar written for the three effects, each copy named by its slot."""
    monkeypatch.setattr(spellmaking, 'slot_mgef', lambda rec, _i, _code, *_a: 0x01000100 + int(rec['Effect[0].Area']))
    monkeypatch.setattr(spellmaking, 'family_keyword', lambda _writer: 0x01000999)
    for rec in (_FIRE, _SKILL, _CLOSED):
        monkeypatch.setitem(MGEF_FAMILY_KEYWORDS, int(rec['FormID'], 16), int(rec['FormID'], 16) + 0x100)
    assert spellmaking.write_spellmaking_sidecar([_FIRE, _SKILL, _CLOSED], _Writer(), str(tmp_path / 'Test.esm'),
                                                 False, False) == 1
    return json.loads(next(tmp_path.rglob('Test.spellmaking.json')).read_text(encoding='utf-8'))


def test_sidecar_offers_only_what_the_game_offers(tmp_path, monkeypatch):
    """Allowed effects get each allowed range, Target with its area burst; the rest and the Self halves are listed as closed."""
    doc = _sidecar(tmp_path, monkeypatch)
    fire, skill = (next(e for e in doc['effects'].values() if e['key'] == key) for key in ('FIDG', 'FOSK'))
    assert set(fire['stats'][0]['ranges']) == {'Self', 'Target'}
    assert [len(fire['stats'][0]['ranges'][name]) for name in ('Self', 'Target')] == [1, 2]
    assert len(skill['stats']) == 21 and not skill['area']
    assert len(doc['closed']) == 2


def test_every_skill_gets_a_copy():
    """A custom Fortify Skill can name any skill, not only those some authored spell used."""
    stats = spellmaking.spellmaking_stats([_FIRE, _SKILL, _CLOSED])
    assert {code for code, _stat in stats} == {'FOSK'} and len(stats) == 21


def test_blank_spells_match_the_runtime():
    """Two blank spells per made one, found by FormID, each with all 8 effect slots."""
    header = Path('tes_runtime/legacy/spellmaking.h').read_text(encoding='utf-8')
    numbers = dict(re.findall(r'constexpr \S+ (k\w+) = (\w+);', header))
    assert int(numbers['kFirstSlot'], 16) == FID_FIRST_SLOT & 0xFFFFFF
    assert 2 * int(numbers['kSlots']) == SLOTS
    first = slot_records()
    size = struct.unpack_from('<I', first, 4)[0]
    names = [bytes(sig) for sig, _data in subrecords(first[24:24 + size])]
    assert names.count(b'EFID') == int(numbers['kMaxParts'])


def test_morrowind_effects_carry_the_name_players_see():
    """The GMST names the effect; without one it keeps the canonical name."""
    assert display_name(14, {'seffectfiredamage': 'Fire Damage'}) == 'Fire Damage'
    assert display_name(14, {}) == 'FireDamage'
