"""Value effects move Skyrim's actor value the way the source effect works, and never pile up on a recast."""
import struct

import pytest

from tes5_import.record_types import magic
from tes5_import.record_types.magic_morrowind import MW_EFFECT_ARCHETYPES
from tes5_import.record_types.magic_shield import shield_vmad
from tes5_import.record_types.magic_values import fixed_amount, slot_magnitude


def _data(code, flags=magic.T4_RECOVER):
    """The MGEF DATA built for one effect."""
    return magic.mgef_parts({'EditorID': code, 'FormID': '00000800', 'DATA.Flags': str(flags), 'DATA.BaseCost': '60'})[2]


@pytest.mark.parametrize('code, authored, lowers', [
    ('FTHR', magic.T4_DETRIMENTAL, False), ('BRDN', 0, True), ('SLNC', 0, True), ('STMA', 0, True),
    ('WKFI', magic.T4_DETRIMENTAL, True), ('RSFI', 0, False)])
def test_an_effect_moves_its_value_the_right_way(code, authored, lowers):
    """Oblivion's Feather lowers encumbrance; Skyrim's value is what the actor can carry."""
    flags = struct.unpack_from('<I', _data(code, magic.T4_RECOVER | authored), magic.O_FLAGS)[0]
    assert bool(flags & magic.F_DETRIMENTAL) is lowers


@pytest.mark.parametrize('index, tes3_flags, lowers', [(47, 0x17d0, False), (135, 0x40, True), (136, 0x1048, True)])
def test_a_morrowind_effect_moves_its_value_the_right_way(index, tes3_flags, lowers):
    """Blind raises Blindness; Sun Damage and Stunted Magicka lower theirs."""
    flags = magic.effect_flags({'EditorID': 'x', 'MorrowindEffectIndex': str(index), 'DATA.Flags': str(tes3_flags)})
    assert bool(flags & magic.T4_DETRIMENTAL) is lowers


@pytest.mark.parametrize('code', ['SLNC', 'STMA', 'REAN'])
def test_an_effect_that_takes_everything_costs_what_it_did(code):
    """Skyrim's cost is the base cost times magnitude to the power of 1.1."""
    amount = slot_magnitude({'Effect[0].EFID': code, 'Effect[0].Magnitude': '0'}, 0)
    base = struct.unpack_from('<f', _data(code), magic.O_BASE_COST)[0]
    assert base * amount ** 1.1 == pytest.approx(60, rel=1e-4)


def test_only_an_effect_that_takes_everything_has_a_fixed_amount():
    """A custom spell writes this amount for an effect that takes none."""
    assert fixed_amount('SLNC') == fixed_amount(46) == 0xFFFF and fixed_amount('INVI') == 0


def test_a_lasting_value_effect_does_not_pile_up():
    """Only the peak kind keeps one copy; a script raises the second value of Oblivion's elemental shields."""
    for code in ('FTHR', 'BRDN', 'SHLD', 'FISH', 'FRSH', 'LISH'):
        assert magic.EFFECT_ARCHETYPES[code][0] == magic.A_PEAK_VALUE_MODIFIER
    assert all(MW_EFFECT_ARCHETYPES[i][0] == magic.A_PEAK_VALUE_MODIFIER for i in range(3, 9))
    assert b'TES4_SecondValueEffect' in shield_vmad('LISH') and b'ElectricResist' in shield_vmad('LISH')


def test_vampirism_is_only_a_marker():
    """The effect names the state; it moved health."""
    assert struct.unpack_from('<I', _data('VAMP'), magic.O_ARCHETYPE)[0] == magic.A_SCRIPT
