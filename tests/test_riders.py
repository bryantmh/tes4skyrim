"""Horse owners' package roots (docs/commentary/tes5_import_package.md#a-travel-never-mounts)."""

import struct

import pytest

from tes5_import.packages import ambush_near, riders
from tes5_import.packages.converter import Inputs
from tes5_import.packages.templates import TRAVEL

RIDER, HORSE, PACK = 0x01000010, 0x01000020, 0x01000030


@pytest.fixture
def roots():
    """The three roots installed, one rider with one package; everything taken back after the test."""
    for i, edid in enumerate((riders.TRAVEL_ON_FOOT_EDID, riders.TRAVEL_RIDING_EDID, riders.FOLLOW_RIDING_EDID)):
        riders.set_rider_root(edid, 0x01000A00 + i)
    riders.index_riders([{'FormID': '%08X' % RIDER, 'XHRS.Horse': '%08X' % HORSE}], {PACK & 0xFFFFFF: {RIDER}})
    yield
    riders.index_riders([], {})
    for edid in (riders.TRAVEL_ON_FOOT_EDID, riders.TRAVEL_RIDING_EDID, riders.FOLLOW_RIDING_EDID):
        riders.set_rider_root(edid, 0)


def _subs(record):
    """(signature, payload) of each subrecord of a packed record."""
    out, at = [], 24
    while at < len(record):
        size = struct.unpack_from('<H', record, at + 4)[0]
        out.append((record[at:at + 4], record[at + 6:at + 6 + size]))
        at += 6 + size
    return out


@pytest.mark.parametrize('build, functions, then', [
    (riders.travel_on_foot_root, [555, 327], [b'Wander', b'Travel']),
    (riders.travel_riding_root, [555, 327, 1, 46, 289, 714], [b'Wander', b'Travel']),
    (ambush_near.follow_riding_root, [555, 327, 1, 46, 289, 714, 639, 639], [b'Wander', b'Follow', b'Travel']),
])
def test_a_rider_settles_its_horse_before_the_travel(build, functions, then):
    """The Wander comes first, gated on being loaded and on riding against what the package says."""
    subs = _subs(build(0x01000A00))
    assert [struct.unpack_from('<H', d, 8)[0] for s, d in subs if s == b'CTDA'] == functions
    assert [d[:-1] for s, d in subs if s == b'PNAM' and d[:-1] in (b'Wander', b'Follow', b'Travel')] == then
    named = {d[0] for s, d in subs if s == b'PKC2'} - {0xFF}
    assert named <= {d[0] for s, d in subs if s == b'UNAM'}


@pytest.mark.parametrize('ride, edid', [(0, riders.TRAVEL_ON_FOOT_EDID), (1, riders.TRAVEL_RIDING_EDID)])
def test_a_riders_travel_uses_the_riders_root(roots, ride, edid):
    """A horse owner's Travel changes its root and keeps its inputs; anyone else's stays vanilla's."""
    inputs = Inputs(TRAVEL)
    inputs.set('ride_horse', ride)
    inputs.set('location', (0, 0x01000099, 0))
    assert riders.for_rider(inputs, PACK + 1).t is TRAVEL
    changed = riders.for_rider(inputs, PACK)
    assert changed.t.edid == edid and changed.values[0] == (0, 0x01000099, 0)
    assert changed.values[changed.t.index_list.index(riders.AROUND_UNAM)] == (12, 0, 512)
    assert ('horse' in changed.t.slots) == bool(ride)
    assert not ride or changed.values[changed.t.slot('horse')] == (0, HORSE, 0)
    assert changed.emit()


def test_a_package_of_riders_with_several_horses_does_not_mount(roots):
    """One package cannot name two horses: the riding Travel stays vanilla's, the walking one still gets off first."""
    riders.index_riders([{'FormID': '%08X' % (RIDER + i), 'XHRS.Horse': '%08X' % (HORSE + i)} for i in (0, 1)],
                        {PACK & 0xFFFFFF: {RIDER, RIDER + 1}})
    inputs = Inputs(TRAVEL)
    inputs.set('ride_horse', 1)
    assert riders.for_rider(inputs, PACK).t is TRAVEL
    inputs.set('ride_horse', 0)
    assert riders.for_rider(inputs, PACK).t.edid == riders.TRAVEL_ON_FOOT_EDID
