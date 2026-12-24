"""New Vegas weapon mods become weapons of their own, with the engine's effects on them."""
import itertools

import pytest

from tes5_import.record_types.common import get_float, get_int
from tes5_import.record_types.weapon_mod_falloutnv import add_modded_weapons, mod_families, mod_rows


class Writer:
    """Hands out derived ids in order."""

    def __init__(self):
        """Ids start past the source records'."""
        self.ids, self.next = {}, itertools.count(0x900)

    def derive_formid(self, site, key):
        """The same id for the same key."""
        return self.ids.setdefault((site, key), 0) or self.ids.__setitem__((site, key), next(self.next)) or \
            self.ids[(site, key)]


def gun(**fields) -> dict:
    """A rifle with an extended magazine, a scope and a silencer."""
    return {'Signature': 'WEAP', 'FormID': '0007EA24', 'EditorID': 'Varmint', 'FULL': 'Varmint Rifle',
            'Model.MODL': 'plain.nif', 'WNAM': '00000100', 'DATA.ClipSize': '5', 'DATA.Damage': '18',
            'DNAM.Flags1': '4', 'DNAM.Flags2': str(0x2000), 'DNAM.Projectile': '0000426D', 'SNAM': '00000001',
            'WMS1': '00000002', 'WMI1': '000EEED8', 'WMI2': '000EEEDB', 'WMI3': '000EEED7',
            **{f'MWD{i}': f'mod{i}.nif' for i in range(1, 8)}, **{f'WNM{i}': f'0000020{i}' for i in range(1, 8)},
            'DNAM.ModEffect1': '2', 'DNAM.ModValueA1': '3.0', 'DNAM.ModEffect2': '14', 'DNAM.ModValueA2': '15.0',
            'DNAM.ModEffect3': '11', **fields}


@pytest.fixture
def modded():
    """{combination: its record} of the rifle, and every weapon."""
    by_type = {'WEAP': [gun()], 'PROJ': []}
    assert add_modded_weapons(Writer(), by_type) == 7
    return {get_int(rec, 'ModCombination'): rec for rec in by_type['WEAP']}, by_type['WEAP']


def test_every_combination_has_its_own_model_and_effects(modded):
    """Slots add up: 1 magazine, 2 scope, 4 silencer."""
    guns, _ = modded
    assert [guns[i]['Model.MODL'] for i in range(1, 8)] == [f'mod{i}.nif' for i in range(1, 8)]
    assert get_int(guns[1], 'DATA.ClipSize') == 8 and get_int(guns[2], 'DATA.ClipSize') == 5
    assert get_int(guns[2], 'DNAM.Flags2') == 0 and get_int(guns[1], 'DNAM.Flags2') == 0x2000
    assert guns[4]['SNAM'] == '00000002' and guns[3]['SNAM'] == '00000001'
    assert guns[7]['FULL'] == 'Varmint Rifle+'


def test_each_kit_leads_to_the_next_combination(modded):
    """Three kits over eight guns make twelve fittings, none of a kit already on."""
    _, weapons = modded
    rows = mod_rows(weapons, lambda fid: fid)
    family = next(iter(mod_families(weapons).values()))
    assert len(rows) == 12
    assert {'kit': 0xEEEDB, 'gun': family[5], 'modded': family[7]} in [
        {**row, 'kit': row['kit'] & 0xFFFFFF} for row in rows]


def test_shot_effects():
    """A split beam multiplies damage by 1.3; a faster projectile is a copy."""
    laser = gun(**{'DATA.Damage': '20', 'DNAM.ProjectileCount': '1', 'DNAM.MinSpread': '0.2', 'WMI3': '',
                   'DNAM.ModEffect1': '12', 'DNAM.ModValueA1': '2.0', 'DNAM.ModEffect2': '9', 'DNAM.ModValueA2': '2.0'})
    by_type = {'WEAP': [laser], 'PROJ': [{'FormID': '0000426D', 'EditorID': 'Beam', 'DATA.Speed': '100.0'}]}
    add_modded_weapons(Writer(), by_type)
    split, fast = by_type['WEAP'][1], by_type['WEAP'][2]
    assert get_int(split, 'DATA.Damage') == 26 and get_int(split, 'DNAM.ProjectileCount') == 3
    assert get_float(split, 'DNAM.MinSpread') == 0.0
    assert get_float(by_type['PROJ'][1], 'DATA.Speed') == 200.0
    assert fast['DNAM.Projectile'] == by_type['PROJ'][1]['FormID']


def test_a_gun_without_kits_is_left_alone():
    """No WMI, no variants."""
    by_type = {'WEAP': [gun(WMI1='', WMI2='', WMI3='')]}
    assert add_modded_weapons(Writer(), by_type) == 0 and len(by_type['WEAP']) == 1
