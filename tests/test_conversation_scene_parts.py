"""Scene parts of a converted Fallout conversation: the player-place wait and the scene fragment VMAD.

See: docs/commentary/tes5_import_dialogue.md#conversation-waits-for-the-player
"""
import struct
from types import SimpleNamespace

from script_convert.pipeline import build_vmad_scene_fragment
from tes5_import.dialogue import conversation_scenes_falloutnv as scenes_falloutnv
from tes5_import.dialogue.scenes import player_near


def test_player_near_runs_on_the_player():
    """`GetDistance(place) <= radius` run on Reference = the player (0x14), parameter 3 unused."""
    sub = player_near(0x0100BB21A, 500)
    assert sub[:4] == b'CTDA'
    op, value, func, _pad, place, _p2, run_on, ref, p3 = struct.unpack_from('<B3xfHHIIIIi', sub, 6)
    assert (op, value, func, place, run_on, ref, p3) == (0xA0, 500.0, 1, 0x0100BB21A, 2, 0x14, -1)


def test_scene_vmad_names_on_begin_and_on_end():
    """Bind version 2, flags OnBegin|OnEnd, both fragments, then a zero phase-fragment count.

    See: docs/commentary/tes5_import_dialogue.md#conversation-package-scripts
    """
    vmad = build_vmad_scene_fragment('TES4_SF__0005FD14', {'TES4Speaker': 0x01019FC5})
    assert vmad.endswith(b'Fragment_1' + struct.pack('<H', 0))
    name = b'TES4_SF__0005FD14'
    tail = vmad[vmad.index(struct.pack('<bB', 2, 3) + struct.pack('<H', len(name)) + name):]
    assert tail.count(name) == 3 and b'Fragment_0' in tail


def test_a_line_said_at_two_steps_is_two_records(monkeypatch):
    """The first copy keeps the id it always had; the repeat is keyed on its step as well."""
    monkeypatch.setattr(scenes_falloutnv, 'info_records', lambda _body: [(0x60924, 0, b'')])
    monkeypatch.setattr(scenes_falloutnv, '_line_body', lambda *_args: b'')
    monkeypatch.setattr(scenes_falloutnv, 'shared_copy', lambda _body, _source, fid, _flags: fid)
    writer = SimpleNamespace(derive_formid=lambda site, key: (site, key))
    said, line, conv = set(), {'FormID': '00060924'}, SimpleNamespace(pack='0001FA20')
    copies = [scenes_falloutnv._copies(writer, conv, 0, [line], step, said)[0] for step in ('A', 'B')]
    assert copies == [('CONV_LINE', '0001FA20|00060924'), ('CONV_LINE', '0001FA20|00060924|B')]
