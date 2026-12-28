"""FO3/FNV magic effects take the archetype and actor value their MGEF authors.

See: docs/commentary/tes5_import_magic.md#fallout-values
"""

import struct

import pytest

from tes5_import.record_types import magic, magic_falloutnv, world_falloutnv
from tes5_import.record_types.magic import (A_PARALYSIS, A_PEAK_VALUE_MODIFIER, A_SCRIPT, A_SLOW_TIME, A_VALUE_MODIFIER,
                                            AV_NONE, O_ACTOR_VALUE, O_ARCHETYPE, O_RESIST_VALUE)

HEALTH, STAMINA, DAMAGE_RESIST, SNEAK, POISON_RESIST, LEFT_LEG = 24, 26, 39, 15, 40, 50


@pytest.fixture
def fallout(monkeypatch):
    """This run converts a Fallout game."""
    for module in (magic, magic_falloutnv):
        monkeypatch.setattr(module, 'is_fallout_source', lambda: True)


def effect(value: int, archetype: int = 0, flags: int = 0x12, **more) -> dict:
    """One exported MGEF."""
    return {'FormID': '00000801', 'EditorID': 'Fx', 'DATA.Archetype': str(archetype), 'DATA.ActorValue': str(value),
            'DATA.Flags': str(flags), **more}


def written(rec: dict) -> tuple:
    """(archetype, actor value) in the MGEF's packed DATA."""
    data = magic.mgef_parts(rec)[2]
    return struct.unpack_from('<I', data, O_ARCHETYPE)[0], struct.unpack_from('<i', data, O_ACTOR_VALUE)[0]


@pytest.mark.parametrize('rec, want', [
    (effect(16, flags=0x10), (A_VALUE_MODIFIER, HEALTH)),
    (effect(16, archetype=34, flags=0x70), (A_VALUE_MODIFIER, HEALTH)),
    (effect(18), (A_PEAK_VALUE_MODIFIER, DAMAGE_RESIST)),
    (effect(42), (A_PEAK_VALUE_MODIFIER, SNEAK)),
    (effect(5), (A_SCRIPT, AV_NONE)),
    (effect(41), (A_SCRIPT, AV_NONE)),
    (effect(12), (A_PEAK_VALUE_MODIFIER, STAMINA)),
    (effect(22, flags=0x75), (A_VALUE_MODIFIER, STAMINA)),
    (effect(51), (A_SLOW_TIME, AV_NONE)),
    (effect(76), (A_SCRIPT, AV_NONE)),
    (effect(29, flags=0x14), (A_VALUE_MODIFIER, LEFT_LEG)),
    (effect(-1, archetype=35, flags=0x10), (A_SCRIPT, AV_NONE)),
    (effect(47, archetype=24), (A_PARALYSIS, 53)),
    (effect(-1, archetype=1), (A_SCRIPT, AV_NONE)),
])
def test_effect_moves_the_value_it_authors(fallout, rec, want):
    """Each kind of authored value, and a script, lands on its own archetype and value."""
    assert written(rec) == want


def test_resist_is_a_percentage_value(fallout):
    """Poison resists; Damage Resistance is an armor rating in Skyrim and never does."""
    for authored, want in ((19, POISON_RESIST), (18, AV_NONE)):
        data = magic.mgef_parts(effect(16, **{'DATA.ResistValue': str(authored)}))[2]
        assert struct.unpack_from('<i', data, O_RESIST_VALUE)[0] == want


def test_magnitudes_take_skyrims_scale(fallout, monkeypatch):
    """A SPECIAL point is ten attribute points, and 25% Damage Resistance the rating that stops 25%."""
    monkeypatch.setitem(magic.code_to_fid, 'Fx', 0x801)
    for value, scale in ((5, 10), (18, 1 / 0.12), (16, 1)):
        monkeypatch.setitem(magic._mgef_sources, 0x801, effect(value))
        assert magic_falloutnv.magnitude_scale('Fx') == scale


def test_special_effects_name_the_runtime_effect(fallout):
    """Fortify, Drain, Restore and Damage by the Recover and Detrimental flags; other values are not listed."""
    for flags, kind in ((0x12, 79), (0x16, 17), (0x10, 74), (0x14, 22)):
        assert magic_falloutnv.special_effects([effect(5, flags=flags), effect(18)]) == {'Fx': f'{kind}:0'}


def test_a_value_effect_without_a_value_is_a_script_effect():
    """The engine would move Health for it: Morrowind's Disintegrate Armor."""
    assert not world_falloutnv.is_fallout_source()
    data = magic.build_data({'MorrowindEffectIndex': '38'}, '', A_VALUE_MODIFIER, AV_NONE, 0)
    assert struct.unpack_from('<I', data, O_ARCHETYPE)[0] == A_SCRIPT


def test_values_skyrim_lacks_are_read_by_the_runtime(fallout):
    """Damage Threshold and Ignore Crippled Limbs are listed under the runtime's own indices."""
    assert magic_falloutnv.special_effects([effect(76), effect(12)]) == {'Fx': '1001'}
    assert magic_falloutnv.special_effects([effect(72), effect(12)]) == {'Fx': '1002'}


def test_limb_medicine_heals_limbs(fallout, monkeypatch):
    """A Stimpak and limb medicine carry the limb script and last long enough for it to read their magnitude."""
    monkeypatch.setitem(magic.code_to_fid, 'Fx', 0x801)
    for archetype, value, heals in ((34, 16, True), (35, -1, True), (0, 16, False)):
        rec = effect(value, archetype=archetype)
        monkeypatch.setitem(magic._mgef_sources, 0x801, rec)
        assert (b'TES4_LimbEffect' in magic.mgef_parts(rec)[1]) == heals
        assert magic_falloutnv.effect_duration('Fx', 0, 1) == int(heals)
        assert magic_falloutnv.effect_duration('Fx', 60, 1) == 60
