"""FO3/FNV combat styles: weapon restrictions and the authored default style."""

import struct

import pytest

from tes5_import.actors.combat_style import convert_CSTY, create_combat_styles


class _Writer:
    """A plugin writer that must not be asked for anything: Fallout authors its default style."""

    def derive_formid(self, _site, _key):
        """Never called."""
        raise AssertionError('a Fallout plugin derives no style')


def _style(fid: str, restriction: int, **fields) -> dict:
    """A style with the given WeaponRestrictions."""
    return {'FormID': fid, 'EditorID': 'S' + fid, 'CSTD.AttackChance': '80',
            'CSSD.WeaponRestrictions': str(restriction), **fields}


def _equipment(rec: dict) -> dict:
    """The CSGD equipment multipliers of the converted style."""
    data = convert_CSTY(rec)
    values = struct.unpack_from('<10f', data, data.index(b'CSGD') + 6)
    return dict(zip(('melee', 'magic', 'ranged', 'shout', 'unarmed', 'staff'), values[3:9]))


@pytest.fixture
def styles():
    """The converter with a default style (local id 3D) and one of each restriction."""
    records = [_style('0000003D', 0), _style('00000A01', 1), _style('00000A02', 2)]
    assert create_combat_styles(_Writer(), {'CSTY': records}, None) == 0x3D
    yield records
    create_combat_styles(_Writer(), {}, None, wanted=False)


def test_a_restricted_weapon_is_worth_a_ten_thousandth(styles):
    """Melee Only all but rules out guns, Ranged Only melee weapons and fists; no restriction leaves all alike."""
    free, melee, ranged = map(_equipment, styles)
    assert set(free.values()) == {1.0}
    assert melee['ranged'] == pytest.approx(1e-4) and melee['melee'] == melee['unarmed'] == 1.0
    assert ranged['melee'] == ranged['unarmed'] == pytest.approx(1e-4) and ranged['ranged'] == 1.0
