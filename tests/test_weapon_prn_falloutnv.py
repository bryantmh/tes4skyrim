"""FO3/FNV guns holster on the hip or back; other FO3/FNV weapons hang on the `Weapon` bone.

See: docs/commentary/asset_convert_falloutnv.md#weapon-prn
"""

from asset_convert.character.wearable_plan import build_weapon_prns
from tes5_import.record_types.equipment_falloutnv import gun_profile


def _record(**fields) -> str:
    """One export record of `fields`."""
    return '---RECORD_BEGIN---\n%s\n---RECORD_END---\n' % '\n'.join('%s=%s' % kv for kv in fields.items())


def test_fallout_guns_holster_by_class_and_first_person_static_follows(tmp_path):
    """A pistol's world and WNAM models take the hip, a heavy gun the back, melee `Weapon`; Morrowind keeps WPDT."""
    (tmp_path / 'WEAP.txt').write_text(
        _record(**{'Model.MODL': 'Weapons\\\\1HandPistol\\\\AlienBlaster.NIF', 'DNAM.FalloutAnimType': '4',
                   'WNAM': '0006EB2C'})
        + _record(**{'Model.MODL': 'Weapons\\\\2HandHandle\\\\Minigun.NIF', 'DNAM.FalloutAnimType': '8'})
        + _record(**{'Model.MODL': 'Weapons\\\\1HandMelee\\\\Knife.NIF', 'DNAM.FalloutAnimType': '1'})
        + _record(**{'Model.MODL': 'w\\\\dagger.nif', 'MorrowindWeaponType': '0'}), encoding='utf-8')
    (tmp_path / 'STAT.txt').write_text(
        _record(**{'FormID': '0006EB2C', 'Model.MODL': 'Weapons\\\\1HandPistol\\\\1stAlienBlaster.NIF'}),
        encoding='utf-8')
    assert build_weapon_prns(tmp_path) == {'weapons/1handpistol/alienblaster.nif': 'WeaponMace',
                                           'weapons/1handpistol/1stalienblaster.nif': 'WeaponMace',
                                           'weapons/2handhandle/minigun.nif': 'WeaponBow',
                                           'weapons/1handmelee/knife.nif': 'Weapon',
                                           'w/dagger.nif': 'WeaponDagger'}


def test_gun_sidecar_holster_is_the_models_prn(tmp_path):
    """The guns sidecar's `holster` is the node the same gun's model Prn names, hip and back alike."""
    pistol = {'Model.MODL': 'Weapons\\\\1HandPistol\\\\10mmPistol.NIF', 'DNAM.FalloutAnimType': '3'}
    rifle = {'Model.MODL': 'Weapons\\\\2HandRifle\\\\VarmintRifle.NIF', 'DNAM.FalloutAnimType': '5'}
    (tmp_path / 'WEAP.txt').write_text(_record(**pistol) + _record(**rifle), encoding='utf-8')
    (tmp_path / 'STAT.txt').write_text('', encoding='utf-8')
    prns = build_weapon_prns(tmp_path)
    assert gun_profile(pistol)['holster'] == prns['weapons/1handpistol/10mmpistol.nif'] == 'WeaponMace'
    assert gun_profile(rifle)['holster'] == prns['weapons/2handrifle/varmintrifle.nif'] == 'WeaponBow'
