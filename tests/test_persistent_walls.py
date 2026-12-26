"""Which persistent outdoor refs cut the navmesh, and into which cells' jobs they go.

See: docs/commentary/tes5_import_navmesh.md#persistent-refs-cut-nothing
"""

from collections import defaultdict

import pytest

from tes5_import.base.persistent_walls import StandingRefs
from tes5_import.navmesh import pool as navm_pool

WORLD = 0x809


def house(edid='', flags=0x400, **extra):
    """An Ostian house (001DFBD1) as the export writes it."""
    return dict({'FormID': '001DFBD1', 'EditorID': edid, 'NAME': '000521D4', 'RecordFlags': str(flags),
                 'PosX': '-43424.0', 'PosY': '-98409.0'}, **extra)


def stands(ref, script='', others=()):
    """Whether `ref` cuts in a plugin whose one quest script is `script`."""
    by_type = {'QUST': [{'FormID': '00000900', 'Stage[0].Log[0].ResultScript': script}],
               'REFR': [ref, *others]}
    return StandingRefs(by_type, None)(ref)


@pytest.mark.parametrize('script, cuts', [
    ('', True),
    ('"House".Disable\r\nelse\r\n"House".Enable', True),
    ('House.Disable', False),
    ('House.MoveTo Marker', False),
    ('House.PlayGroup Forward 1', False),
    ('; House.Disable', True),
])
def test_what_scripts_do_to_a_ref_decides_whether_it_cuts(script, cuts):
    """A house hidden and shown again stands; one hidden for good, moved or animated does not."""
    assert stands(house('House'), script) is cuts


def test_a_ref_that_starts_disabled_does_not_cut():
    """Nehrim's MQ01BootIdleRef is not there until a script shows it."""
    assert not stands(house('Boat', 0x400 | 0x800), 'Boat.Enable')


def test_the_enable_parent_decides_for_its_children():
    """A child goes with its parent, and an opposite child stands while the parent is hidden."""
    hidden = {'FormID': '00000A01', 'EditorID': 'Parent', 'RecordFlags': str(0xC00)}
    child = {'XESP.Reference': '00000A01'}
    assert not stands(house(**child), others=[hidden])
    assert stands(house(**child, **{'XESP.Flags': '1'}), others=[hidden])


def test_an_invisible_marker_never_cuts():
    """The TempleMarker has collision in its mesh but is written as an XMarker."""
    assert not stands(house(NAME='00000006'))


def test_a_persistent_ref_reaches_its_own_square_and_its_neighbours():
    """The persistent cell files the house, so its own grid square must get it too."""
    cell = {'FormID': '00000F9F', 'ParentWRLD': '00000809', 'RecordFlags': str(0x400)}
    overhang = defaultdict(list)
    navm_pool._add_persistent(overhang, {'CELL': [cell]}, None, {0xF9F: [house()]}, {0x521D4: 700.0})
    assert set(overhang) == {(WORLD, -11, -25), (WORLD, -11, -24)}
