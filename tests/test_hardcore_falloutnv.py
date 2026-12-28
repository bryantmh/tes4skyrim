"""New Vegas effects that only Hardcore mode runs are left out; ShowBarterMenu opens the one barter menu.

See: docs/commentary/tes5_import_conditions.md#hardcore-only-effects
See: docs/commentary/script_convert.md#show-barter-menu
"""
import struct

import pytest

from script_convert.converter import ScriptConverter
from tes5_import.base import conditions_falloutnv
from tes5_import.base.conditions_falloutnv import hardcore_only

_IS_HARDCORE, _HAS_PERK = 586, 449


def _effect(*tests) -> dict:
    """An effect's conditions: (type byte, comparand, function) each."""
    return {f'Effect[0].Condition[{i}].Raw': (struct.pack('<B3xfHH', kind, value, func, 0) + b'\0' * 16).hex()
            for i, (kind, value, func) in enumerate(tests)}


@pytest.mark.parametrize('tests, left_out', [
    ([(0x00, 1.0, _IS_HARDCORE), (0x00, 0.0, _HAS_PERK)], True),
    ([(0x00, 0.0, _HAS_PERK), (0x00, 0.0, _IS_HARDCORE)], False),
    ([(0x20, 1.0, _IS_HARDCORE)], False),
    ([(0x01, 1.0, _IS_HARDCORE), (0x00, 1.0, _HAS_PERK)], False),
    ([(0x00, 1.0, _HAS_PERK), (0x00, 1.0, _IS_HARDCORE)], True),
    ([], False)])
def test_an_effect_is_left_out_when_only_hardcore_mode_runs_it(monkeypatch, tests, left_out):
    """A stimpak's `IsHardcore == 1` half goes and its `== 0` half stays; an OR with another test stays."""
    monkeypatch.setattr(conditions_falloutnv, 'is_fallout_source', lambda: True)
    assert hardcore_only(_effect(*tests), 'Effect[0].') is left_out


@pytest.mark.parametrize('kind, value, compare',
                         [(0x00, 1.0, 0x80), (0x01, 1.0, 0x81), (0x00, 0.0, 0x60), (0x20, 1.0, 0x60)])
def test_a_line_only_hardcore_mode_speaks_is_never_spoken(monkeypatch, kind, value, compare):
    """Dead Money's Elijah gives his hardcore-only warnings on `IsHardcore == 1`: a percent below 0, never true."""
    monkeypatch.setattr(conditions_falloutnv, 'is_fallout_source', lambda: True)
    raw = conditions_falloutnv.fallout_ctda(struct.pack('<B3xfHH', kind, value, _IS_HARDCORE, 0) + b'\0' * 16)
    assert len(raw) == 28 and struct.unpack_from('<B3xfH', raw) == (compare, 0.0, 77)


@pytest.mark.parametrize('line', ['ShowBarterMenu', 'ShowBarterMenu 30', 'SHOWBARTERMENU VFreeformMcCarran.iMedicalDiscount'])
def test_a_vendors_line_opens_the_barter_menu_at_the_shared_prices(line):
    """The discount never reaches the call."""
    out = ScriptConverter(None).convert_fragment(line, extends='TopicInfo')
    assert '(akSpeakerRef as Actor).ShowBarterMenu()' in out[-1] and '30' not in out[-1] and 'Discount' not in out[-1]
