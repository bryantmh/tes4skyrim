"""Fallout's rooms, portals and multibounds convert to Skyrim's; its occlusion planes do not.

See: docs/commentary/tes4_export_falloutnv.md#room-data
"""
import struct

import pytest

from tes4_export.record_types.falloutnv import _emit_room_data
from tes4_export.tes4_reader import Record, Subrecord
from tes5_import.record_types import world_falloutnv
from tes5_import.record_types.world import convert_REFR

BOX = struct.pack('<7fI', 64, 1, 104, 0, 0, 0, .25, 3)
EXTENTS = struct.pack('<3f', 64, 32, 104)


@pytest.fixture
def fallout():
    """A Fallout source for the test, none after it."""
    world_falloutnv.register_fallout_source({'TERM': [1]})
    yield
    world_falloutnv._IS_FALLOUT_SOURCE.clear()


def _converted(base: int, *subs) -> dict:
    """{signature: [payloads]} of a placement of `base` with the source `subs`, exported and imported."""
    lines = []
    record = Record.__new__(Record)
    record.subrecords = [Subrecord(sig, data) for sig, data in subs]
    _emit_room_data(lines, record)
    rec = {'FormID': '00012345', 'NAME': f'{base:08X}', 'XPRM.Raw': BOX.hex(), **dict(line.split('=', 1) for line in lines)}
    data, found, pos = convert_REFR(rec), {}, 24
    while pos < len(data):
        size = struct.unpack_from('<H', data, pos + 4)[0]
        found.setdefault(data[pos:pos + 4].decode(), []).append(data[pos + 6:pos + 6 + size])
        pos += 6 + size
    return found


@pytest.mark.parametrize('base', [0x15, 0x1F, 0x20])
def test_the_culling_markers_keep_their_engine_form(fallout, base):
    """Skyrim.esm has them at the same ids, so the base takes no master index."""
    found = _converted(base)
    assert found['NAME'] == [struct.pack('<I', base)] and found['XPRM'] == [BOX]


def test_an_occlusion_plane_hides_nothing(fallout):
    """Skyrim's plane would hide everything behind it, Fallout's only multibounds."""
    assert _converted(0x17)['NAME'] == [struct.pack('<I', 0x3B)]


def test_oblivions_forms_at_those_ids_are_untouched():
    """The same low ids are real items in Oblivion and Nehrim."""
    assert world_falloutnv.marker_substitute(0x20) is None


def test_a_room_keeps_its_extents_and_linked_rooms(fallout):
    """XRMR is copied and each XLRM moves to the output's index space."""
    found = _converted(0x1F, ('XMBO', EXTENTS), ('XRMR', b'\x02\x00\x01\x00'),
                       ('XLRM', struct.pack('<I', 0x3A820)), ('XLRM', struct.pack('<I', 0x3A823)))
    assert found['XMBO'] == [EXTENTS] and found['XRMR'] == [b'\x02\x00\x01\x00']
    assert found['XLRM'] == [struct.pack('<I', world_falloutnv.get_formid({'x': f}, 'x')) for f in ('0003A820', '0003A823')]


def test_a_portal_keeps_its_rooms_and_an_empty_side(fallout):
    """An empty side, the cell outside any room, stays NULL and takes no master index."""
    found = _converted(0x20, ('XMBO', EXTENTS), ('XPOD', struct.pack('<2I', 0, 0x144527)))
    room = world_falloutnv.get_formid({'x': '00144527'}, 'x')
    assert found['XPOD'] == [struct.pack('<2I', 0, room)] and 'XMBO' not in found


def test_a_reference_keeps_the_room_it_is_assigned_to(fallout):
    """XMBR stands on ordinary placements."""
    found = _converted(0x5000, ('XMBR', struct.pack('<I', 0x3A820)))
    assert found['XMBR'] == [struct.pack('<I', world_falloutnv.get_formid({'x': '0003A820'}, 'x'))]
