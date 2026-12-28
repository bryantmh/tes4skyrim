"""Guns that throw junk, and guns that fire a lobbed round: what the sidecar and the added records say."""

import pytest

from tes5_import.actors.junk_gun_falloutnv import attach_junk_guns
from tes5_import.base.object_scripts import get_object_vmad
from tes5_import.record_types.equipment_falloutnv import gun_profile
from tes5_import.record_types.projectile_falloutnv import index_gun_projectiles, is_junk_gun

LAUNCHER = {'FormID': '00000A01', 'EditorID': 'RockIt', 'FULL': 'Rock-It Launcher', 'DNAM.FalloutAnimType': '8',
            'NAM0': '00000B01', 'DNAM.Projectile': '00000C01', 'DATA.ClipSize': '12'}
RIFLE = {**LAUNCHER, 'FormID': '00000A02', 'EditorID': 'Rifle', 'DNAM.FalloutAnimType': '5', 'NAM0': '00000B02'}
LOBBER = {**RIFLE, 'FormID': '00000A03', 'EditorID': 'MissLauncher', 'DNAM.Projectile': '00000C02'}


class _Writer:
    """Derives ids by site and keeps the records added."""

    def __init__(self):
        """Nothing added yet."""
        self.added = []
        self.masters = ['Skyrim.esm']

    def derive_formid(self, site, key):
        """A stable id for (site, key)."""
        return 0x800000 | (len(site) * 0x1000 + key & 0xFFFF)

    def add_record(self, sig, _data):
        """Notes the record's type."""
        self.added.append(sig)


@pytest.fixture
def plugin():
    """Three guns: one on a list of misc items, one on a list of rounds, one with a fused lobber."""
    lists = [{'FormID': '00000B01', 'LNAM[0]': '00000D01', 'LNAM[1]': '00000E01'},
             {'FormID': '00000B02', 'LNAM[0]': '00000E01'}]
    lob = {'FormID': '00000C02', 'DATA.Type': '2', 'DATA.Flags': '14', 'DATA.AltTriggerTimer': '3.0',
           'DATA.AltTriggerProximity': '0.0'}
    by_type = {'WEAP': [LAUNCHER, RIFLE, LOBBER], 'FLST': lists, 'AMMO': [{'FormID': '00000E01'}],
               'MISC': [{'FormID': '00000D01'}], 'PROJ': [{'FormID': '00000C01', 'DATA.Type': '1'}, lob]}
    index_gun_projectiles(by_type)
    yield by_type
    index_gun_projectiles({})


def test_a_gun_whose_ammo_list_starts_with_no_ammo_throws_junk(plugin):
    """It has a hopper, no magazine and one hidden round; a gun on a list of rounds keeps both."""
    writer = _Writer()
    assert [is_junk_gun(gun) for gun in plugin['WEAP']] == [True, False, False]
    junk, rifle = (gun_profile(gun, 'F.esm', writer) for gun in plugin['WEAP'][:2])
    assert (junk['hopper'], junk['clip_size'], len(junk['ammo'])) == (1, 0, 1)
    assert (rifle['hopper'], rifle['clip_size'], rifle['ammo'][0]['id']) == (0, 12, '000E01')
    assert attach_junk_guns(plugin, writer) == 1
    assert sorted(writer.added) == ['CONT', 'FLST']
    assert b'TES4_JunkGun' in get_object_vmad(0xA01)


def test_a_lobbed_round_flies_and_burns_its_fuse_from_any_gun(plugin):
    """Flight and fuse follow the projectile, not whether the weapon is thrown."""
    profile = gun_profile(plugin['WEAP'][2], 'F.esm', _Writer())
    assert (profile['thrown'], profile['flight'], profile['fuse']) == (0, 1, 3.0)
