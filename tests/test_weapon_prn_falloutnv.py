"""FO3/FNV weapon models hang on the `Weapon` bone even when the mesh names no Prn.

See: docs/commentary/asset_convert_falloutnv.md#weapon-prn
"""

from asset_convert.character.wearable_plan import build_weapon_prns


def _record(**fields) -> str:
    """One export record of `fields`."""
    return '---RECORD_BEGIN---\n%s\n---RECORD_END---\n' % '\n'.join('%s=%s' % kv for kv in fields.items())


def test_every_fallout_weapon_model_and_first_person_static_hangs_on_weapon(tmp_path):
    """The world model and the WNAM static's model both get `Weapon`; a Morrowind weapon keeps its WPDT sheath."""
    (tmp_path / 'WEAP.txt').write_text(
        _record(**{'Model.MODL': 'Weapons\\\\1HandPistol\\\\AlienBlaster.NIF', 'DNAM.FalloutAnimType': '4',
                   'WNAM': '0006EB2C'})
        + _record(**{'Model.MODL': 'w\\\\dagger.nif', 'MorrowindWeaponType': '0'}), encoding='utf-8')
    (tmp_path / 'STAT.txt').write_text(
        _record(**{'FormID': '0006EB2C', 'Model.MODL': 'Weapons\\\\1HandPistol\\\\1stAlienBlaster.NIF'}),
        encoding='utf-8')
    assert build_weapon_prns(tmp_path) == {'weapons/1handpistol/alienblaster.nif': 'Weapon',
                                           'weapons/1handpistol/1stalienblaster.nif': 'Weapon',
                                           'w/dagger.nif': 'WeaponDagger'}
