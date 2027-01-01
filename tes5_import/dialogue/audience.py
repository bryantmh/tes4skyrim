"""Who a line that names no speaker is given to, where Skyrim would otherwise offer it to everyone.

Oblivion scopes a loose line through AddTopic and its quest's conditions; Skyrim shows a topic to
whoever passes the line's own conditions, so a loose line takes the speakers its topic names.

See: docs/commentary/tes5_import_dialogue.md#a-loose-lines-speakers
"""

import struct

from ..base.conditions import (FUNC_GET_IN_FACTION, FUNC_GET_IS_ID, has_audience_condition, is_speak_as_record,
                               read_getisid_fids)
from ..record_types.common import get_formid
from .voice_gate import recorded_vtyps


def topic_voice_types(child_infos: list, npc_to_vtyp: dict, offset: int) -> set:
    """Voice types of all NPCs named (via GetIsID) anywhere in a topic."""
    named = set().union(*(read_getisid_fids(rec, offset=offset) for rec in child_infos))
    return {npc_to_vtyp[npc] for npc in named if npc_to_vtyp.get(npc)}


def topic_audience(child_infos, conversation: bool, service_kind, orig_quest_fid: int, offset: int,
                   quest_npc_fids: dict, npc_to_vtyp: dict, said: bool = False) -> dict:
    """The NPCs and voice types a conversation topic's loose lines reach, and its quests' NPCs.

    A service topic inherits neither: its lines serve every vendor or trainer, and the service-faction gate is its
    filter. A topic only scripts say (`said`) gives its loose lines to nobody: the script names who speaks them.
    See: docs/commentary/tes5_import_dialogue.md#a-said-topic-keeps-its-speaker
    """
    npcs = set()
    if conversation and not said:
        npcs = set().union(*(read_getisid_fids(rec, offset=offset) for rec in child_infos))
        npcs = npcs or quest_npc_fids.get(orig_quest_fid, set())
    return dict(topic_npc_fids=npcs, quest_npc_fids=quest_npc_fids,
                topic_vtyps=set() if service_kind else topic_voice_types(child_infos, npc_to_vtyp, offset))


def scopes_audience(pairs: list) -> bool:
    """Whether a quest's condition pairs already name WHO its lines reach."""
    return any(struct.unpack_from('<H', ctda, 8)[0] in (FUNC_GET_IN_FACTION, FUNC_GET_IS_ID) for ctda, _extra in pairs)


def loose_line_speakers(info_rec: dict, ctx: dict) -> set:
    """The NPCs a conversation line is limited to because nothing else says who speaks it; empty for no limit.

    Neither the line nor its quest may name an audience. When the line is recorded in no voice of the topic's NPCs,
    its quest's NPCs who have such a voice take their place.
    See: docs/commentary/tes5_import_dialogue.md#a-loose-lines-speakers
    """
    npcs = ctx['topic_npc_fids']
    if ctx['is_bark'] or not npcs or is_speak_as_record(info_rec) or has_audience_condition(info_rec):
        return set()
    quest = get_formid(info_rec, 'QSTI.Quest') or ctx['orig_quest_fid']
    if scopes_audience(ctx['quest_dialog_ctdas'].get(quest, [])):
        return set()
    recorded, voices = recorded_vtyps(info_rec), ctx['npc_to_vtyp']
    if not recorded or any(voices.get(npc, 0) in recorded or npc not in voices for npc in npcs):
        return npcs
    return {npc for npc in ctx['quest_npc_fids'].get(quest, ()) if voices.get(npc) in recorded}
