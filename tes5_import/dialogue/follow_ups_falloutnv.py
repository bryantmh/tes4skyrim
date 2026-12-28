"""FO3/FNV Follow Up links (TCFU): the speaker goes on to the next line unasked.

A FO3/FNV INFO's Follow Up list names the INFOs its speaker continues with, the
first whose conditions pass. Skyrim links topics, not INFOs, so each such INFO
continues (Invisible Continue, one TCLT) into a hidden topic holding shared
copies of exactly its follow-ups, as vanilla continues a line. A quest
greeting that leads on is also offered from a Blocking topic, which the
quest's force greets by its speakers open, since a Hello line cannot continue.

See: docs/commentary/tes5_import_dialogue.md#fallout-follow-ups
"""

import struct

from ..base.conditions import read_getisid_fids
from ..base.writer import pack_group
from ..record_types.common import get_formid, get_int
from .arrest import info_records, shared_copy
from .converter import convert_DIAL, make_dlbr

#: Skyrim ENAM Say Once; a follow-up copy drops it, the chain decides when it runs.
_SAY_ONCE = 0x04

#: Converted source INFO FormID -> its hidden follow-up topic.
FOLLOW_UP_TOPICS: dict = {}

#: Follow-up topic -> (source INFO FormID text, [converted follow-up INFO FormIDs]).
_PLAN: dict = {}

#: Converted FormIDs some line follows up with, and those kept as (owning quest, packed INFO).
_TARGETS: set = set()
_CAPTURED: dict = {}

#: Quest -> the Blocking topic holding its leading greetings; quest -> the NPCs those lines name.
LEAD_TOPIC_BY_QUEST: dict = {}
LEAD_SPEAKERS_BY_QUEST: dict = {}

#: Quests whose greetings a lower quest's Blocking lead topic would silence, so they get one too.
_OUTRANKING: set = set()

#: Converted PACK FormID -> the NPC bases whose AI list runs it.
PACKAGE_SPEAKERS: dict = {}


def plan_follow_ups(by_type: dict, writer, skipped_topics: set, source_floor) -> int:
    """Give every INFO with a follow-up in a kept topic its topic id; returns how many.

    The id comes after `source_floor` of every follow-up.
    See: docs/commentary/tes5_import_dialogue.md#shared-lines-load-after-their-source
    """
    for table in (FOLLOW_UP_TOPICS, _PLAN, _TARGETS, _CAPTURED, LEAD_TOPIC_BY_QUEST,
                  LEAD_SPEAKERS_BY_QUEST, PACKAGE_SPEAKERS, _OUTRANKING):
        table.clear()
    infos = by_type.get('INFO', ())
    by_fid = {get_formid(r, 'FormID'): r for r in infos}
    for rec in infos:
        targets = [get_formid(rec, f'FollowUp[{i}]') for i in range(get_int(rec, 'FollowUpCount'))]
        targets = [fid for fid in targets
                   if fid in by_fid and get_formid(by_fid[fid], 'ParentDIAL') not in skipped_topics]
        if targets:
            topic = writer.derive_formid('FOLLOWUP_DIAL', rec['FormID'],
                                         max(source_floor(by_fid[fid]) for fid in targets))
            FOLLOW_UP_TOPICS[get_formid(rec, 'FormID')] = topic
            _PLAN[topic] = (rec['FormID'], targets)
            _TARGETS.update(targets)
    for npc in by_type.get('NPC_', ()):
        for i in range(get_int(npc, 'AIPackageCount')):
            PACKAGE_SPEAKERS.setdefault(get_formid(npc, f'AIPackage[{i}]'), set()).add(get_formid(npc, 'FormID'))
    _OUTRANKING.update(_outranking(by_type))
    return len(_PLAN)


def _greeting_topics(by_type: dict) -> set:
    """FormIDs of the plugin's GREETING topics."""
    return {get_formid(d, 'FormID') for d in by_type.get('DIAL', ()) if d.get('EditorID', '').upper() == 'GREETING'}


def leading_speakers(by_type: dict) -> set:
    """NPC bases a greeting that leads on by itself names (GetIsID).

    See: docs/commentary/tes5_import_dialogue.md#a-scripted-greeting-that-leads-on
    """
    greetings = _greeting_topics(by_type)
    return set().union(*(read_getisid_fids(rec) for rec in by_type.get('INFO', ())
                         if get_int(rec, 'FollowUpCount') and get_formid(rec, 'ParentDIAL') in greetings))


def _outranking(by_type: dict) -> set:
    """Quests with a greeting by a speaker of a lead quest's greetings and a higher priority than that quest.

    See: docs/commentary/tes5_import_dialogue.md#a-lead-topic-never-outranks-a-higher-quest
    """
    greetings = _greeting_topics(by_type)
    speakers, leads = {}, set()
    for rec in by_type.get('INFO', ()):
        if get_formid(rec, 'ParentDIAL') in greetings:
            quest = get_formid(rec, 'QSTI.Quest')
            speakers.setdefault(quest, set()).update(read_getisid_fids(rec))
            if get_formid(rec, 'FormID') in FOLLOW_UP_TOPICS:
                leads.add(quest)
    priority = {get_formid(q, 'FormID'): get_int(q, 'DATA.Priority') for q in by_type.get('QUST', ())}
    return {quest for quest, named in speakers.items() for lead in leads
            if named & speakers[lead] and priority.get(quest, 0) > priority.get(lead, 0)}


def capture_follow_up(info_fid: int, owner_qfid: int, packed: bytes) -> None:
    """Keep a converted INFO that some line follows up with."""
    if info_fid in _TARGETS:
        _CAPTURED[info_fid] = (owner_qfid, packed)


def _topic(topic: int, branch: int, edid: str, quest: int, copies: bytes, blocking: bool) -> tuple:
    """(DIAL bytes, DLBR bytes) of one hidden CUST topic holding `copies`, on a branch of its own."""
    count = sum(1 for _ in info_records(copies))
    content = convert_DIAL({'EditorID': edid}, info_count=count, dlbr_fid=branch, quest_fid=quest,
                           category=0, subtype=0, snam=b'CUST', edid_override=edid, formid_override=topic)
    dlbr = make_dlbr(branch, f'{edid}_Branch', quest, topic, top_level=False, blocking=blocking)
    return content + pack_group(7, struct.pack('<I', topic), copies), dlbr


def build_follow_up_topics(writer) -> tuple:
    """(DIAL bytes, DLBR bytes) of every follow-up topic: shared copies of its source's follow-ups, in order."""
    content, branches = b'', b''
    for topic, (source, targets) in _PLAN.items():
        found = [_CAPTURED[fid] for fid in targets if fid in _CAPTURED]
        if not found:
            continue
        copies = b''.join(shared_copy(body, fid, writer.derive_formid('FOLLOWUP_INFO', (source, fid)), flags,
                                      _SAY_ONCE)
                          for _quest, packed in found for fid, flags, body in info_records(packed))
        dial, dlbr = _topic(topic, writer.derive_formid('FOLLOWUP_DLBR', source), f'TES4FollowUp_{source}',
                            found[0][0], copies, False)
        content, branches = content + dial, branches + dlbr
    _CAPTURED.clear()
    return content, branches


def lead_topic(writer, owner_qfid: int, edid: str, infos: list, children: bytes, offset: int, above: int) -> tuple:
    """(DIAL, DLBR) bytes of a Blocking copy of a quest greeting that leads on or outranks one, or (b'', b'').

    Every line is copied in order, so the first passing one still wins. The topic's id comes after `above`, the
    greeting's own: See: docs/commentary/tes5_import_dialogue.md#shared-lines-load-after-their-source
    """
    lead = {get_formid(r, 'FormID'): r for r in infos if get_formid(r, 'FormID') in FOLLOW_UP_TOPICS}
    if not lead and owner_qfid not in _OUTRANKING:
        return b'', b''
    source = {get_formid(r, 'FormID'): r['FormID'] for r in infos}
    copies = b''.join(shared_copy(body, fid, writer.derive_formid('GREETING_LEAD_INFO', source[fid]), flags)
                      for fid, flags, body in info_records(children) if fid in source)
    topic = writer.derive_formid('GREETING_LEAD_DIAL', owner_qfid, above)
    LEAD_TOPIC_BY_QUEST[owner_qfid] = topic
    for rec in lead.values():
        LEAD_SPEAKERS_BY_QUEST.setdefault(owner_qfid, set()).update(read_getisid_fids(rec, offset=offset))
    return _topic(topic, writer.derive_formid('GREETING_LEAD_DLBR', owner_qfid), f'{edid}_Lead', owner_qfid,
                  copies, True)


def lead_topic_for(pack_fid: int, quest: int) -> int:
    """The quest's lead topic when the package's speaker says a leading greeting, else 0."""
    speakers = LEAD_SPEAKERS_BY_QUEST.get(quest, set())
    return LEAD_TOPIC_BY_QUEST.get(quest, 0) if speakers & PACKAGE_SPEAKERS.get(pack_fid, set()) else 0
