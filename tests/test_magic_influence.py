"""Influence effects name the actor value they move, Command keeps its level limit, and Self takes no area."""
import struct

import pytest

from tes5_import.record_types import magic
from tes5_import.record_types.equipment import slot_area
from tes5_import.record_types.magic_command import command_conditions, command_vmad, level_cap
from tes5_import.record_types.magic_morrowind import MW_EFFECT_ARCHETYPES
from tes5_import.record_types.magic_shield import shield_vmad
from tes5_import.record_types.magic_values import slot_magnitude

#: Archetype -> the actor value every vanilla effect of it names.
_VANILLA = {magic.A_CALM: 0, magic.A_FRENZY: 0, magic.A_DEMORALIZE: 1, magic.A_RALLY: 1, magic.A_TURN_UNDEAD: 1}


@pytest.mark.parametrize('table', [magic.EFFECT_ARCHETYPES, MW_EFFECT_ARCHETYPES])
def test_influence_effects_name_their_value(table):
    """An influence effect that names no actor value ruins its target's health."""
    rows = [pair[:2] for pair in table.values() if pair[0] in _VANILLA]
    assert len(rows) >= 5
    assert all(value == _VANILLA[archetype] for archetype, value in rows)


def test_command_limits_the_level():
    """A Command slot takes targets up to its magnitude; other effects get no such condition."""
    rec = {'Effect[0].EFID': 'COCR', 'Effect[0].Magnitude': '20', 'Effect[1].EFID': 'FIDG'}
    limit = level_cap(rec, 0)
    assert struct.unpack_from('<B3xfH', limit, 6) == (0xA0, 20.0, 80)
    assert not level_cap(rec, 1) and not command_vmad('FIDG') and not command_conditions('FIDG')
    assert b'VoiceCharmFactionScript' in command_vmad(119)


def test_an_effect_on_the_caster_has_no_area():
    """Skyrim gives a Self effect with an area to everyone but the caster."""
    rec = {'Effect[0].Type': 'Self', 'Effect[0].Area': '28401512', 'Effect[1].Type': 'Target', 'Effect[1].Area': '15'}
    assert slot_area(rec, 0, None) == 0
    assert slot_area(rec, 1, None) == 15


def test_reanimate_raises_a_humanoid_of_any_level():
    """Skyrim compares the corpse's level with the magnitude, which the source leaves at 0."""
    rec = {'Effect[0].EFID': 'REAN', 'Effect[0].Magnitude': '0', 'Effect[1].EFID': 'FIDG', 'Effect[1].Magnitude': '7'}
    assert (slot_magnitude(rec, 0), slot_magnitude(rec, 1)) == (0xFFFF, 7)
    assert not magic._convert_flags(magic.T4_NO_MAGNITUDE, 'REAN', magic.A_REANIMATE, magic.AV_NONE) & magic.F_NO_MAGNITUDE
    assert command_conditions('REAN')


@pytest.mark.parametrize('index, resist', [(4, 41), (5, 42), (6, 43)])
def test_an_elemental_shield_resists_its_element_and_strikes_back(index, resist):
    """Each shield raises its own resistance and carries the script that answers a melee hit."""
    assert MW_EFFECT_ARCHETYPES[index] == (magic.A_PEAK_VALUE_MODIFIER, resist)
    assert b'TES4_ElementalShieldEffect' in shield_vmad(index) and not shield_vmad(3)
