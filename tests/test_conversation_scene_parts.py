"""Scene parts of a converted Fallout conversation: the player-place wait and the scene fragment VMAD.

See: docs/commentary/tes5_import_dialogue.md#conversation-waits-for-the-player
"""
import struct

from script_convert.pipeline import build_vmad_scene_fragment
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
