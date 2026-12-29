"""Converted escorts restart when the escorted target comes back in range.

Skyrim's Escort procedure never recovers once the escorted player strays far
enough, and EvaluatePackage does not restart a package that wins again (Jayred
Ice-Veins, SE02). The converter's TES4EscortWhenNear root runs Escort only while
GetWithinDistance(target, radius) holds and Waits otherwise, so the escort
starts fresh each time the target returns.
See: docs/commentary/tes5_import_package.md#escort-restarts-when-the-target-returns
"""

import struct
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tes5_import.packages import escort_when_near as ewn
from tes5_import.packages.converter import T5_ALLOW_SWIMMING, PackContext, convert_PACK
from tes5_import.packages.templates import ESCORT


def _subs(record: bytes):
    """(signature, payload) pairs of a packed record."""
    body, out, off = record[24:], [], 0
    while off < len(body):
        size = struct.unpack_from('<H', body, off + 4)[0]
        out.append((body[off:off + 4], body[off + 6:off + 6 + size]))
        off += 6 + size
    return out


def _escort_rec():
    return {'Signature': 'PACK', 'FormID': '00000E9D', 'EditorID': 'X',
            'PKDT.Type': '2', 'PKDT.Flags': '0', 'PTDT.Type': '0',
            'PTDT.Target': '00000014', 'PLDT.Type': '3', 'PLDT.Radius': '512'}


def test_root_is_stacked_escort_gated_on_distance_then_wait():
    """Escort gated on GetWithinDistance(input 11, input 15), then an open-ended Wait."""
    subs = _subs(ewn.escort_root_record(0x01000800))
    names = [p.rstrip(b'\0') for s, p in subs if s == b'PNAM' and len(p) != 4]
    assert names == [b'Escort', b'Wait']
    gates = [struct.unpack_from('<B3xfHHII', p) for s, p in subs if s == b'CTDA']
    assert [(g[0], g[2], g[4], g[5]) for g in gates] == [(0x08, 0x027F, 11, 15)]
    fnams = [struct.unpack('<I', p)[0] for s, p in subs if s == b'FNAM']
    assert fnams == [1, 0]


def test_root_declares_the_instance_inputs():
    """The root declares 12 inputs, version 8, and XNAM 22."""
    subs = _subs(ewn.escort_root_record(0x01000800))
    pkcu = next(p for s, p in subs if s == b'PKCU')
    assert struct.unpack('<III', pkcu) == (12, 0, 8)
    assert next(p for s, p in subs if s == b'XNAM') == bytes([22])


def test_escort_points_at_the_installed_root():
    """A TES4 Escort instances the installed root with all 12 inputs."""
    ewn.set_escort_template_fid(0x01000800)
    try:
        pkcu = next(p for s, p in _subs(convert_PACK(_escort_rec(), PackContext()))
                    if s == b'PKCU')
        assert struct.unpack('<III', pkcu)[:2] == (12, 0x01000800)
    finally:
        ewn.set_escort_template_fid(0)


def test_no_installed_root_falls_back_to_vanilla_escort():
    ewn.set_escort_template_fid(0)
    assert ewn.escort_template() is ESCORT


def test_a_player_escort_travels_while_the_player_is_near():
    """Melvin (MQ06) stood facing the player whenever Escort's own search for the player's path failed."""
    subs = _subs(ewn.lead_root_record(0x01000801))
    assert [p.rstrip(bytes(1)) for s, p in subs if s == b'PNAM' and len(p) != 4] == [b'Travel', b'Wait']
    gates = [struct.unpack_from('<B3xfHHII', p) for s, p in subs if s == b'CTDA']
    assert [(g[2], g[4], g[5]) for g in gates] == [(0x027F, 11, 15)]


@pytest.mark.parametrize('target, root', [('00000014', 0x01000801), ('00000E9E', 0x01000800)], ids=['player', 'npc'])
def test_only_an_escort_of_the_player_uses_the_travel_root(target, root):
    """An escorted NPC follows only while Escort leads it."""
    ewn.set_escort_template_fid(0x01000800)
    ewn.set_lead_template_fid(0x01000801)
    try:
        subs = _subs(convert_PACK({**_escort_rec(), 'PTDT.Target': target}, PackContext()))
        assert struct.unpack('<III', next(p for s, p in subs if s == b'PKCU'))[1] == root
    finally:
        ewn.set_escort_template_fid(0)
        ewn.set_lead_template_fid(0)


@pytest.mark.parametrize('target, swims', [('00000014', True), ('00000E9E', False)], ids=['player', 'npc'])
def test_only_a_leader_of_the_player_may_cross_water(target, swims):
    """Without Allow Swimming the engine refuses every Water triangle, a ford's too."""
    subs = _subs(convert_PACK({**_escort_rec(), 'PTDT.Target': target}, PackContext()))
    flags = struct.unpack_from('<I', next(p for s, p in subs if s == b'PKDT'))[0]
    assert bool(flags & T5_ALLOW_SWIMMING) == swims


def test_a_hold_stops_both_roots_and_the_host_names_both():
    """A dead procedure behind a load door restarts through the hold, whichever root the escort uses."""
    from tes5_import.packages import ambush_near
    from tes5_import.packages.hosts import _listeners
    hold = 0x01000802
    ambush_near.set_ambush_template_fid(0x01000805)
    ewn.set_escort_template_fid(0x01000800)
    ewn.set_lead_template_fid(0x01000801)
    ewn.set_escort_hold_fid(hold)
    try:
        for record in (ewn.escort_root_record(0x01000800), ewn.lead_root_record(0x01000801)):
            assert struct.pack('<I', hold) in b''.join(data for sig, data in _subs(record) if sig in ('CTDA', b'CTDA'))
        props = _listeners(0x01000803, [0x01000804])
        assert (props['EscortRoot'], props['LeadRoot'], props['EscortHold']) == (0x01000800, 0x01000801, hold)
        assert props['FollowRoot'] == 0x01000805
    finally:
        ambush_near.set_ambush_template_fid(0)
        ewn.set_escort_template_fid(0)
        ewn.set_lead_template_fid(0)
        ewn.set_escort_hold_fid(0)
