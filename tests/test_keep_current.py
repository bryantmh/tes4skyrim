"""Keep copies: an actor none of whose packages holds goes on with the one it runs.

See: docs/commentary/tes5_import_package.md#an-actor-keeps-its-package
"""
import struct

from tes5_import.packages.actor_wiring import PKID_CREATURE_MASTER
from tes5_import.packages.converter import ANY_TIME_PSDT, T5_ONCE_PER_DAY
from tes5_import.packages.keep_current import can_stop_holding, keep_body, kept_ranks, subrecords, with_keeps
from tes5_import.packages import moved_at_end as moved_at_end_module
from tes5_import.packages.moved_at_end import destinations_of_moved, moved_at_end

_FOLLOW, _FOLLOW_KEEP, _AMBUSH_KEEP = 0x011BCA09, 0x01FF0002, 0x01FF0003
#: The kept faction and the copy's rank in it.
_KEPT = (0x01FF0004, 7)


def _sub(sig: bytes, body: bytes) -> bytes:
    """One subrecord."""
    return struct.pack('<4sH', sig, len(body)) + body


def _record(sig: bytes, body: bytes) -> bytes:
    """An uncompressed record around `body`."""
    return sig + struct.pack('<III', len(body), 0, 0x01000ABC) + b'\0' * 8 + body


def _pkids(blob: bytes) -> list:
    """The PKID FormIDs of record `blob`, in order."""
    return [struct.unpack('<I', b)[0] for s, b in subrecords(blob[24:]) if s == b'PKID']


def test_only_a_package_that_can_stop_holding_is_kept():
    """Conditions or a schedule can end a package; an unconditional any-time package never does."""
    assert can_stop_holding({'ConditionCount': '1', 'PSDT.Time': '-1'})
    assert can_stop_holding({'PSDT.Time': '8'})
    assert not can_stop_holding({'PSDT.Time': '-1'})


def test_a_package_ending_in_a_move_of_its_own_actor_is_found():
    """A bare move or one of the actor's own reference counts; another actor's move or a start block does not."""
    text = ('begin OnPackageEnd DoneOne\r\n\tMoveto ChamberTwo\r\nend\r\n'
            'begin OnPackageDone ToJail\r\n\tMyvrynaRef.MoveTo Prison\r\nend\r\n'
            'begin OnPackageDone Greets\r\n\tTaranorRef.MoveTo Away\r\n\t;MoveTo Home\r\nend\r\n'
            'begin OnPackageStart Begins\r\n\tMoveTo Home\r\nend\r\n')
    assert moved_at_end(text, {'myvrynaref'}) == {'doneone', 'tojail'}


def test_keeps_end_an_npc_list_and_precede_a_creatures_master():
    """Every authored package outranks the keeps; a creature's always-valid master stays last."""
    pid = lambda f: _sub(b'PKID', struct.pack('<I', f))
    npc = _record(b'NPC_', _sub(b'AIDT', b'\0' * 20) + pid(_FOLLOW) + _sub(b'CNAM', b'\0' * 4))
    out = with_keeps(npc, [_FOLLOW_KEEP, _AMBUSH_KEEP])
    assert _pkids(out) == [_FOLLOW, _FOLLOW_KEEP, _AMBUSH_KEEP]
    assert struct.unpack_from('<I', out, 4)[0] == len(out) - 24
    assert [s for s, _ in subrecords(out[24:])][-1] == b'CNAM'
    crea = _record(b'CREA', _sub(b'AIDT', b'\0' * 20) + pid(_FOLLOW) + pid(PKID_CREATURE_MASTER))
    assert _pkids(with_keeps(crea, [_FOLLOW_KEEP])) == [_FOLLOW, _FOLLOW_KEEP, PKID_CREATURE_MASTER]
    bare = _record(b'NPC_', _sub(b'AIDT', b'\0' * 20) + _sub(b'CNAM', b'\0' * 4))
    assert [s for s, _ in subrecords(with_keeps(bare, [_FOLLOW_KEEP])[24:])] == [b'AIDT', b'PKID', b'CNAM']
    assert with_keeps(npc, []) is npc


def test_keep_body_runs_any_time_gated_on_the_current_package():
    """Source gates and fragments go; it holds while one runs, or none does and the actor has its rank."""
    pkdt = struct.pack('<I', T5_ONCE_PER_DAY | 0x4) + b'\0' * 8
    data = (_sub(b'EDID', b'Kim\0') + _sub(b'VMAD', b'x') + _sub(b'PKDT', pkdt) + _sub(b'PSDT', b'\1' * 12)
            + _sub(b'CTDA', b'\0' * 32) + _sub(b'CIS2', b'v\0') + _sub(b'PKCU', b'\0' * 12))
    subs = subrecords(keep_body(data, [_FOLLOW, _FOLLOW_KEEP], _KEPT))
    assert [s for s, _ in subs] == [b'EDID', b'VMAD', b'PKDT', b'PSDT'] + [b'CTDA'] * 6 + [b'PKCU']
    assert subs[0][1] == b'KimKeep\0' and struct.unpack_from('<I', subs[2][1])[0] == 0x4
    assert b'TES4_KeptPackage' in subs[1][1] and subs[3][1] == ANY_TIME_PSDT
    gates = [struct.unpack_from('<B3xfH2xI', body) for _, body in subs[4:10]]
    runs = [(161, _FOLLOW), (161, _FOLLOW_KEEP)]
    assert [(g[2], g[3]) for g in gates] == runs + [(73, _KEPT[0])] + runs + [(110, 0)]
    assert [g[0] & 0x01 for g in gates] == [1, 1, 0, 1, 1, 0]
    assert (gates[2][1], gates[5][1]) == (_KEPT[1], 0.0)


def test_packages_of_one_actor_have_ranks_of_their_own():
    """A package two actors list has one rank that is free on both lists."""
    lists = (('00000300', '00000400'), ('00000400', '00000500', '00000600'))
    npcs = [{'FormID': f'0000010{i}', 'AIPackageCount': str(len(packs)),
             **{f'AIPackage[{n}]': fid for n, fid in enumerate(packs)}} for i, packs in enumerate(lists)]
    ranks = {fid & 0xFFFFFF: rank for fid, rank in kept_ranks({'NPC_': npcs}).items()}
    assert ranks[0x300] != ranks[0x400] and len({ranks[f] for f in (0x400, 0x500, 0x600)}) == 3
    assert min(ranks.values()) >= 1


def test_a_kept_travel_stops_holding_at_its_destination():
    """With a destination the copy also needs the actor more than 128 units from it."""
    data = _sub(b'PSDT', ANY_TIME_PSDT)
    gates = [body for sig, body in subrecords(keep_body(data, [_FOLLOW, _FOLLOW_KEEP], _KEPT, 0x01D3EEC)) if sig == b'CTDA']
    assert len(gates) == 7
    kind, value, func, _, ref = struct.unpack_from('<B3xfHHI', gates[6])
    assert (kind, value, func, ref) == (0x40, 128.0, 1, 0x01D3EEC)


def test_only_a_standing_actor_a_script_moves_has_destinations(monkeypatch):
    """Blei's quest result moves him; Porim, whom nothing moves, keeps his Travel as it is."""
    monkeypatch.setattr(moved_at_end_module, 'default_package_list', lambda packs, other: 7)
    monkeypatch.setattr(moved_at_end_module, 'stand_still_list', lambda: 7)
    travel = {'PKDT.Type': '6', 'PLDT.Type': '0', 'PLDT.Location': '00000900'}
    by_type = {'QUST': [{'Stage[0].Log[0].ResultScript': 'BleiRef.MoveTo Marker'}],
               'ACHR': [{'EditorID': 'BleiRef', 'NAME': '00000100'}, {'EditorID': 'PorimRef', 'NAME': '00000200'}],
               'NPC_': [{'FormID': '00000100', 'AIPackageCount': '1', 'AIPackage[0]': '00000300'},
                        {'FormID': '00000200', 'AIPackageCount': '1', 'AIPackage[0]': '00000400'}],
               'PACK': [{'FormID': '00000300', **travel}, {'FormID': '00000400', **travel}]}
    assert [f & 0xFFFFFF for f in destinations_of_moved(by_type)] == [0x300]
    by_type['PACK'][0]['EditorID'] = 'BleiToShip'
    by_type['SCPT'] = [{'SCTX': 'begin OnPackageEnd BleiToShip\\r\\nset x to 1\\r\\nend'}]
    assert destinations_of_moved(by_type) == {}
