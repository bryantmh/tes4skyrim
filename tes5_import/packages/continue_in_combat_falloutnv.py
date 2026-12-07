"""FO3/FNV "Continue During Combat" packages: a combat override list on whoever runs them.

FO3/FNV PKDT General Flags bit 26 keeps an actor on its package through a fight. Skyrim's own mechanism is a
Combat Override Package List (ECOR, a FormList) on the actor or on its quest alias: in combat the engine runs the
first of those packages whose conditions hold, as vanilla's Civil War defenders hold their posts and fight.

See: docs/commentary/tes5_import_package.md#continue-during-combat
"""

from ..base.text_reader import get_formid, get_int
from ..record_types.common import pack_formid_subrecord, pack_record, pack_string_subrecord
from .actor_wiring import own_copy

#: FO3/FNV PKDT General Flags "Continue During Combat" (wbPackageFlags bit 26; TES4 and TES5 leave it unused).
CONTINUE_DURING_COMBAT = 1 << 26

#: derive_formid site of a carrier's FormList.
_SITE = 'CONTINUE_IN_COMBAT_FLST'

#: writer, flagged PACK FormIDs (own-list copies added on first use), {carrier key: FLST FormID}; one run's.
_STATE = {'writer': None, 'flagged': frozenset(), 'with_copies': None, 'lists': {}}


def load_continue_in_combat(writer, packs) -> int:
    """Remember the writer and which of `packs` (PACK records) continue during combat; their count."""
    flagged = frozenset(get_formid(r, 'FormID') for r in packs
                        if get_int(r, 'PKDT.Flags') & CONTINUE_DURING_COMBAT)
    _STATE.update(writer=writer, flagged=flagged, with_copies=None, lists={})
    return len(flagged)


def _continues(pack_fid: int) -> bool:
    """True for a flagged package or the own-list copy of one (copies are planned after the load)."""
    if _STATE['with_copies'] is None:
        _STATE['with_copies'] = _STATE['flagged'] | {own_copy(f) for f in _STATE['flagged']} - {0}
    return pack_fid in _STATE['with_copies']


def ecor_subrecord(key, pack_fids) -> bytes:
    """ECOR naming carrier `key`'s FormList of its packages that continue during combat, in order; b'' for none.

    `key` is authored: (quest FormID, alias reference) for an alias, the actor's FormID for its own list.
    """
    members = [f for f in pack_fids if _continues(f)]
    if not members or _STATE['writer'] is None:
        return b''
    lists = _STATE['lists']
    if key not in lists:
        writer = _STATE['writer']
        lists[key] = writer.derive_formid(_SITE, key)
        subs = pack_string_subrecord('EDID', f'TES4ContinueInCombat{lists[key] & 0xFFFFFF:06X}')
        subs += b''.join(pack_formid_subrecord('LNAM', f) for f in members)
        writer.add_record('FLST', pack_record('FLST', lists[key], 0, subs))
    return pack_formid_subrecord('ECOR', lists[key])
