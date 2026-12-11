"""FO3/FNV "Continue During Combat" packages: a combat override list on whoever runs them.

FO3/FNV PKDT General Flags bit 26 keeps an actor on its package through a fight. Skyrim's own mechanism is a
Combat Override Package List (ECOR, a FormList) on the actor or on its quest alias: in combat the engine runs the
first of those packages whose conditions hold, as vanilla's Civil War defenders hold their posts and fight. A
member is a copy of the flagged package whose PKDT Interrupt Override is Combat, as vanilla's members are.

See: docs/commentary/tes5_import_package.md#continue-during-combat
"""

import struct

from ..base.text_reader import get_formid, get_int, get_str
from ..record_types.common import pack_formid_subrecord, pack_record, pack_string_subrecord
from .actor_wiring import own_copy
from .own_copies import rewrite_subrecords, suffixed

#: FO3/FNV PKDT General Flags "Continue During Combat" (wbPackageFlags bit 26; TES4 and TES5 leave it unused).
CONTINUE_DURING_COMBAT = 1 << 26

#: derive_formid sites: a carrier's FormList, a package's combat copy.
_SITE, _PACK_SITE = 'CONTINUE_IN_COMBAT_FLST', 'CONTINUE_IN_COMBAT_PACK'

#: EditorID suffix of a combat copy.
_SUFFIX = 'Combat'

#: Skyrim PKDT: the Interrupt Override byte and its Combat value (xEdit wbPKDT; 186 of 193 vanilla ECOR members).
_OVERRIDE_AT, _OVERRIDE_COMBAT = 5, 4

#: Record header size, the FormID's place in it, and the flag of a compressed record.
_HEADER, _FORMID_AT, _COMPRESSED = 24, 12, 0x00040000

#: One run's writer, {package: combat copy}, own flagged packages, own-list flag, {carrier key: FLST FormID}.
_STATE = {'writer': None, 'copies': {}, 'own': frozenset(), 'with_own_lists': False, 'lists': {}}


def load_continue_in_combat(writer, packs, own_fids=frozenset(), master_index=None) -> int:
    """Plan the combat copy of each of `packs` (PACK records) that continues during combat; their count.

    A package of this plugin (`own_fids`) gets a copy FormID; a master's is found by EditorID in
    `master_index`, and stands for itself when the master's output has no copy.
    """
    copies = {}
    for rec in packs:
        if not get_int(rec, 'PKDT.Flags') & CONTINUE_DURING_COMBAT:
            continue
        fid = get_formid(rec, 'FormID')
        if fid in own_fids:
            copies[fid] = writer.derive_formid(_PACK_SITE, fid)
        else:
            found = master_index.find_by_edid(b'PACK', get_str(rec, 'EditorID') + _SUFFIX) if master_index else 0
            copies[fid] = found or fid
    _STATE.update(writer=writer, copies=copies, own=frozenset(own_fids) & set(copies), with_own_lists=False,
                  lists={})
    return len(copies)


def _combat_copy(pack_fid: int) -> int:
    """The combat copy of package `pack_fid` (a flagged package or the own-list copy of one), or 0."""
    if not _STATE['with_own_lists']:
        _STATE['with_own_lists'] = True
        for fid in _STATE['own']:
            if own_copy(fid):
                _STATE['copies'][own_copy(fid)] = _STATE['writer'].derive_formid(_PACK_SITE, (fid, 'OwnList'))
    return _STATE['copies'].get(pack_fid, 0)


def combat_pkdt(pkdt: bytes) -> bytes:
    """A Skyrim PKDT payload with Interrupt Override = Combat."""
    return pkdt[:_OVERRIDE_AT] + bytes([_OVERRIDE_COMBAT]) + pkdt[_OVERRIDE_AT + 1:]


def override_list(writer, key, members) -> int:
    """Write the combat override FormList of carrier `key` (authored) holding `members`; its FormID."""
    fid = writer.derive_formid(_SITE, key)
    subs = pack_string_subrecord('EDID', f'TES4ContinueInCombat{fid & 0xFFFFFF:06X}')
    subs += b''.join(pack_formid_subrecord('LNAM', f) for f in members)
    writer.add_record('FLST', pack_record('FLST', fid, 0, subs))
    return fid


def combat_copy_records(records) -> list:
    """The combat copy of each converted PACK record in `records` that continues during combat."""
    out = []
    for record in records:
        flags, fid = struct.unpack_from('<I', record, 8)[0], struct.unpack_from('<I', record, _FORMID_AT)[0]
        copy_fid = _combat_copy(fid) if _STATE['writer'] is not None else 0
        if not copy_fid or copy_fid == fid:
            continue
        if flags & _COMPRESSED:
            raise ValueError('compressed PACK cannot be copied')
        body = rewrite_subrecords(record[_HEADER:], {b'EDID': suffixed(_SUFFIX), b'PKDT': combat_pkdt})
        out.append(pack_record('PACK', copy_fid, flags, body))
    return out


def ecor_subrecord(key, pack_fids) -> bytes:
    """ECOR naming carrier `key`'s FormList of its combat copies, in package order; b'' for none.

    `key` is authored: (quest FormID, alias reference) for an alias, the actor's FormID for its own list.
    """
    if _STATE['writer'] is None:
        return b''
    members = [_combat_copy(f) for f in pack_fids if _combat_copy(f)]
    if not members:
        return b''
    lists = _STATE['lists']
    if key not in lists:
        lists[key] = override_list(_STATE['writer'], key, members)
    return pack_formid_subrecord('ECOR', lists[key])
