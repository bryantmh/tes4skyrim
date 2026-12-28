"""Weapon condition's importer half: which weapons wear, what mends them, and who sells repairs.

See: docs/commentary/tes_runtime_condition.md#what-repairs-what
"""

import json
from types import SimpleNamespace

import pytest

from tes5_import.base.object_scripts import script_id
from tes5_import.record_types import magic_falloutnv, repair_service
from tes5_import.record_types.magic import A_SCRIPT, get_archetype
from tes5_import.record_types.weapon_condition import (ELECTRONICS, HAMMER, METAL, SPARE, ammo_rows, armor_rows,
                                                       write_condition_sidecar)

_WEAR_SETTING = {'Signature': 'GMST', 'FormID': '00000900', 'EditorID': 'fDamageToWeaponValue', 'DATA.Value': '0.3'}


def _weapon(**fields) -> dict:
    """A WEAP export record with 100 health."""
    return {'Signature': 'WEAP', 'FormID': '00000800', 'DATA.Health': '100', **fields}


def _sidecar(tmp_path, by_type, tes3=False, fallout=False) -> dict:
    """The condition sidecar `by_type` writes."""
    out = tmp_path / 'Test.esm' / 'Test.esm'
    assert write_condition_sidecar(by_type, SimpleNamespace(masters=[]), str(out), tes3, fallout) == 1
    path = next(out.parent.rglob('Test.condition.json'))
    return json.loads(path.read_text(encoding='utf-8'))


def _row(tmp_path, record, extra=None, **game) -> dict:
    """The one weapon's row."""
    rows = _sidecar(tmp_path, {'WEAP': [record], **(extra or {})}, **game)['weapons']
    return next(iter(rows.values()))


@pytest.mark.parametrize('anim, flags, means', [
    ('0', '0', HAMMER | SPARE | METAL), ('1', '0', HAMMER), ('2', '2', SPARE | METAL),
    ('3', '0', SPARE | METAL), ('4', '0', SPARE | METAL | ELECTRONICS)])
def test_fallout_tools_follow_the_kind_of_weapon(tmp_path, anim, flags, means):
    """Plain blades take a hammer, a powered blade and guns take parts, energy guns electronics too."""
    record = _weapon(**{'DNAM.FalloutAnimType': anim, 'DNAM.Flags1': flags})
    assert _row(tmp_path, record, fallout=True)['means'] == means


def test_new_vegas_wear_is_its_setting_a_shot(tmp_path):
    """New Vegas's own GMST sets what each shot wears, whatever the damage."""
    record = _weapon(**{'DNAM.FalloutAnimType': '3', 'DATA.Damage': '40'})
    data = _sidecar(tmp_path, {'WEAP': [record], 'GMST': [_WEAR_SETTING]}, fallout=True)
    assert data['rules'] == 'falloutnv'
    assert next(iter(data['weapons'].values()))['use'] == pytest.approx(0.3)


def test_fallout3_wear_grows_with_damage(tmp_path):
    """Without that setting a gun wears by a share of its damage."""
    record = _weapon(**{'DNAM.FalloutAnimType': '3', 'DATA.Damage': '40'})
    assert _row(tmp_path, record, fallout=True)['use'] == pytest.approx(0.03 * 40)


@pytest.mark.parametrize('record, tes3', [
    (_weapon(**{'DNAM.FalloutAnimType': '10'}), None), (_weapon(MorrowindWeaponType='11'), True),
    (_weapon(**{'DATA.Type': '4'}), False)])
def test_thrown_weapons_and_staves_never_wear(tmp_path, record, tes3):
    """They stay listed at health 0, so no other rule wears them."""
    assert _row(tmp_path, record, tes3=bool(tes3), fallout=tes3 is None) == {'health': 0}


def test_a_morrowind_crossbow_takes_a_hammer_or_a_spare(tmp_path):
    """The one Elder Scrolls weapon with a mechanism takes both."""
    row = _row(tmp_path, _weapon(MorrowindWeaponType='10'), tes3=True)
    assert row['means'] == HAMMER | SPARE and row['crossbow']


def test_a_morrowind_hammer_keeps_its_quality_and_uses(tmp_path):
    """Only a REPA record is a hammer, with its own quality and uses."""
    hammer = {'Signature': 'MISC', 'FormID': '00000801', 'MorrowindTool': 'REPA', 'MorrowindQuality': '1.3',
              'MorrowindUses': '10'}
    pick = {'Signature': 'MISC', 'FormID': '00000802', 'MorrowindTool': 'LOCK'}
    tools = _sidecar(tmp_path, {'MISC': [hammer, pick]}, tes3=True)['tools']
    assert [(t['quality'], t['uses']) for t in tools.values()] == [(pytest.approx(1.3), 10)]


def test_only_service_bit_17_sells_repairs():
    """A smith who only buys weapons is no repairer."""
    assert repair_service.offers_repair({'AIDT.Services': str(0x20001)})
    assert not repair_service.offers_repair({'AIDT.Services': '1'})


def test_a_fallout_effect_runs_its_associated_script(monkeypatch):
    """Archetype 1 names the script on the effect; any other archetype's associated item is no script."""
    scripted = {'DATA.Archetype': '1', 'DATA.AssocItem': '0016C42C'}
    assert script_id(scripted) == '0016C42C'
    assert script_id({**scripted, 'DATA.Archetype': '0'}) == ''
    monkeypatch.setattr(magic_falloutnv, 'is_fallout_source', lambda: True)
    assert get_archetype('RepairKitEffect', scripted) == A_SCRIPT


def test_armor_wears_in_every_game_and_names_what_mends_it():
    """A hammer mends Elder Scrolls armor, another like it Fallout's, or any of its Repair List."""
    plain, listed = ({'FormID': '01000001', 'DATA.Health': '300'},
                     {'FormID': '01000002', 'DATA.Health': '100', 'REPL': '01000009', 'DNAM.DT': '12.0'})
    assert armor_rows([plain], 'morrowind', str) == {str(0x01000001): {'health': 300, 'means': HAMMER}}
    assert armor_rows([listed], 'falloutnv', str) == {
        str(0x01000002): {'health': 100, 'means': SPARE, 'repair_list': str(0x01000009), 'threshold': 12.0}}


def test_a_round_names_the_case_it_may_leave():
    """What a round leaves behind keeps its authored chance, on a round with no other effect too."""
    rounds = [{'FormID': '00000812', 'DAT2.ConsumedAmmo': '00000900', 'DAT2.ConsumedPercent': '25.0'},
              {'FormID': '00000813', 'DAT2.ConsumedAmmo': '00000000', 'DAT2.ConsumedPercent': '0.0'}]
    assert ammo_rows(rounds, [], lambda fid: f'{fid & 0xFFFFFF:X}') == {'812': {'case': ['900', 25.0]}}


def test_ammunition_multiplies_before_it_adds():
    """Each AMEF of a round lands under what it changes; plain rounds and unknown types leave no row."""
    effects = [{'FormID': f'0000080{i}', 'DATA.Type': str(kind), 'DATA.Operation': str(op), 'DATA.Value': str(value)}
               for i, (kind, op, value) in enumerate([(0, 1, 0.95), (2, 2, 15.0), (2, 1, 3.0), (1, 0, 9.0)])]
    piercing = {'FormID': '00000810', 'RCIL.Count': '4', **{f'RCIL[{i}]': f'0000080{i}' for i in range(4)}}
    rows = ammo_rows([piercing, {'FormID': '00000811', 'RCIL.Count': '0'}], effects, str)
    assert rows == {str(0x810): {'damage': [0.95, 0.0], 'threshold': [3.0, -15.0]}}
