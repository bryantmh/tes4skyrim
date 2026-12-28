"""Sun Damage spares the worldspaces whose weathers carry none, through a list as Skyrim's own sun spells do.

See: docs/commentary/tes5_import_magic.md#sunless-worlds
"""

import struct
from types import SimpleNamespace

import pytest

from tes5_import.record_types import sunless_worlds
from tes5_import.record_types.magic import SUN_CONDITIONS, mgef_tail

#: Update.esm's `VampireSunDamage01`: GetInWorldspace(its list of sunless worlds, 01000969) == 0.
GAME_WORLD_TEST = bytes.fromhex('00000000000000003601000069090001000000000000000000000000ffffffff')
WEATHERS = [{'FormID': '00000A01', 'DATA.SunDamage': '0'}, {'FormID': '00000A02', 'DATA.SunDamage': '25'}]


def _climate(fid: str, *weathers: str) -> dict:
    """An exported climate listing `weathers`."""
    return {'FormID': fid, 'WeatherCount': str(len(weathers)),
            **{f'Weather[{i}].FormID': w for i, w in enumerate(weathers)}}


CLIMATES = [_climate('00000B01', '00000A01'), _climate('00000B02', '00000A01', '00000A02'), _climate('00000B03'),
            _climate('00000B04', '00000A01', '00000AFF')]
#: Two dark worlds, one with a sunny weather, and three that cannot be judged.
WORLDS = [{'FormID': f'00000C0{n}', 'CNAM.Climate': climate} for n, climate in
          ((2, '00000B01'), (1, '00000b01'), (3, '00000B02'), (4, ''), (5, '00000B03'), (6, '00000B04'))]


def _world_test(fid: int) -> bytes:
    """The game's own worldspace condition, as a subrecord, with `fid` as the list."""
    return b'CTDA' + struct.pack('<H', 32) + GAME_WORLD_TEST[:12] + struct.pack('<I', fid) + GAME_WORLD_TEST[16:]


@pytest.fixture
def settle():
    """Settle `worlds` against `masters`' lists; (count, records written). Leaves no list behind."""
    def run(worlds, masters=()):
        """The count and the records of one settling."""
        written = []
        writer = SimpleNamespace(derive_formid=lambda site, key: 0x800,
                                 add_record=lambda sig, data: written.append((sig, data)))
        index = SimpleNamespace(find_all_by_edid=lambda sig, edid: list(masters))
        by_type = {'WRLD': worlds, 'CLMT': CLIMATES, 'WTHR': WEATHERS}
        return sunless_worlds.settle_sunless_worlds(by_type, writer, index), written
    yield run
    run([])


def test_only_worlds_without_any_sun_damage_are_listed(settle):
    """One sunny weather, no climate, no weather or an unknown one keeps a world off the list."""
    count, ((signature, record),) = settle(WORLDS)
    assert count == 2 and signature == 'FLST'
    assert record.endswith(b''.join(b'LNAM' + struct.pack('<HI', 4, fid) for fid in (0xC01, 0xC02)))


def test_sun_damage_tests_every_list_as_the_game_does(settle):
    """The masters' lists and the plugin's own come before the daylight window; other effects test nothing."""
    settle(WORLDS, masters=(0x01000900,))
    assert mgef_tail({'EditorID': 'SUDG'}).endswith(_world_test(0x01000900) + _world_test(0x800) + SUN_CONDITIONS)
    assert _world_test(0x800) not in mgef_tail({'EditorID': 'FIDG'})


def test_a_plugin_without_a_sunless_world_writes_no_list(settle):
    """Nehrim and Morrowind: no record and no condition."""
    assert settle(WORLDS[2:]) == (0, [])
    assert sunless_worlds.sunless_conditions() == b''
