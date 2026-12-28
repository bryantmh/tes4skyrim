"""Rest travel: an off-screen traveler reaches its package location while the player sleeps or waits.

TES4's low process teleports a traveler that is outside its package radius while the player sleeps or rests;
Skyrim's low process (an actor not loaded since the game loaded) never moves one. Each persistent placed actor
whose base lists a Travel package goes on a FormList, every package converted from such a Travel (with its
own-list and keep copies) on another, and a start-game quest runs TES4_RestTravel, which moves the listed
actors that are off-screen on one of those packages each time the Sleep/Wait Menu closes.

See: docs/commentary/tes5_import_package.md#a-traveler-arrives-while-the-player-rests
"""

import struct

from script_convert.pipeline import build_vmad_quest_fragments
from .actor_wiring import authored_packages, own_copy
from ..base.master_export import values_of
from ..base.text_reader import get_formid, get_int
from ..base.writer import pack_formid_subrecord, pack_record, pack_string_subrecord, pack_subrecord

#: TES4 PKDT.Type of a Travel package (Oblivion, Fallout 3 and New Vegas alike).
_TRAVEL = 6
#: Placed-reference record flag Persistent.
_PERSISTENT = 0x400
#: The quest, its script and the EditorIDs of its two FormLists.
QUEST, SCRIPT = 'TES4RestTravel', 'TES4_RestTravel'
TRAVELERS, TRAVEL_PACKAGES = 'TES4RestTravelers', 'TES4RestTravelPackages'
#: derive_formid site of the quest and of the two lists.
_SITE = 'REST_TRAVEL'


def add_rest_travel(writer, by_type: dict, ctx, keeps: dict) -> int:
    """Write the two lists and the quest when any listed actor has a Travel; the traveler count.

    `keeps` maps a package FormID to its keep copy's.
    """
    packs = by_type.get('PACK', []) + values_of(getattr(ctx, 'master_export', None), 'PACK')
    travel = {get_formid(r, 'FormID') for r in packs if get_int(r, 'PKDT.Type', -1) == _TRAVEL}
    travelers = traveling_refs(by_type, ctx, travel)
    if not travelers:
        return 0
    copies = sorted({f for t in travel for f in (t, own_copy(t), keeps.get(t, 0)) if f})
    lists = {edid: _formlist(writer, edid, fids) for edid, fids in
             ((TRAVELERS, travelers), (TRAVEL_PACKAGES, copies))}
    _quest(writer, {'Travelers': lists[TRAVELERS], 'TravelPackages': lists[TRAVEL_PACKAGES]})
    print(f"  Rest travel: {len(travelers)} actors, {len(copies)} packages")
    return len(travelers)


def traveling_refs(by_type: dict, ctx, travel: set) -> list:
    """Sorted FormIDs of this plugin's persistent placed actors whose base lists a package in `travel`."""
    bases = by_type.get('NPC_', []) + by_type.get('CREA', [])
    bases += values_of(getattr(ctx, 'master_export', None), 'NPC_', 'CREA')
    traveling = {get_formid(r, 'FormID') for r in bases if travel.intersection(authored_packages(r))}
    refs = by_type.get('ACHR', []) + by_type.get('ACRE', [])
    return sorted(get_formid(r, 'FormID') for r in refs
                  if get_int(r, 'RecordFlags') & _PERSISTENT and get_formid(r, 'NAME') in traveling)


def _formlist(writer, edid: str, fids: list) -> int:
    """Write FormList `edid` holding `fids`; its FormID."""
    fid = writer.derive_formid(_SITE, edid)
    subs = pack_string_subrecord('EDID', edid) + b''.join(pack_formid_subrecord('LNAM', f) for f in fids)
    writer.add_record('FLST', pack_record('FLST', fid, 0, subs))
    return fid


def _quest(writer, props: dict) -> None:
    """Write the start-game quest running TES4_RestTravel with `props`."""
    quest = writer.derive_formid(_SITE, QUEST)
    subs = pack_string_subrecord('EDID', QUEST)
    subs += pack_subrecord('VMAD', build_vmad_quest_fragments(
        QUEST, [], None, attached_script=(SCRIPT, props), quest_fid=quest))
    subs += pack_string_subrecord('FULL', 'TES4 Rest Travel')
    subs += pack_subrecord('DNAM', struct.pack('<HBBII', 0x0011, 0, 0, 0, 0))
    subs += pack_subrecord('NEXT', b'')
    subs += pack_subrecord('ANAM', struct.pack('<I', 0))
    writer.add_record('QUST', pack_record('QUST', quest, 0, subs))
