"""A quest's own conditions, which its lines carry: Skyrim does not test them for a line.

See: docs/commentary/tes5_import_override.md#an-edited-quests-conditions
"""

import struct

from ..base.conditions import (CTDA_OR, CTDA_RUN_ON_TARGET, NON_ACTOR_SPEAKER_DROP, convert_ctda_list_with_strings,
                               is_speak_as_record)
from ..base.text_reader import get_formid
from ..base.writer import pack_string_subrecord, pack_subrecord


def quest_condition_pairs(quest: dict, script_vars: dict) -> list:
    """The quest record's converted conditions, as (CTDA, trailing subrecords)."""
    return [(ctda, pack_string_subrecord('CIS2', name) if name else b'')
            for ctda, name in convert_ctda_list_with_strings(quest, script_vars)]


def conditions_by_quest(quests, script_vars: dict) -> dict:
    """{raw quest FormID: its condition pairs} of the `quests` that have any; a later record of a quest wins."""
    found = {get_formid(rec, 'FormID'): quest_condition_pairs(rec, script_vars) for rec in quests}
    return {fid: pairs for fid, pairs in found.items() if fid and pairs}


def _names_an_actor(ctda: bytes) -> bool:
    """Whether the condition asks the speaker what only an actor answers."""
    func, run_on = struct.unpack_from('<H', ctda, 8)[0], struct.unpack_from('<I', ctda, 20)[0]
    return func in NON_ACTOR_SPEAKER_DROP and run_on == 0 and not ctda[0] & CTDA_RUN_ON_TARGET


def line_quest_pairs(line: dict, pairs: list) -> list:
    """The quest condition `pairs` that `line` carries: a speak-as line, whose speaker is no actor, drops those only an
    actor answers, and an OR left with nothing behind it ends."""
    if not is_speak_as_record(line):
        return pairs
    kept = [(ctda, extra) for ctda, extra in pairs if not _names_an_actor(ctda)]
    if kept and kept[-1][0][0] & CTDA_OR:
        last, extra = kept[-1]
        kept[-1] = (bytes([last[0] & ~CTDA_OR]) + last[1:], extra)
    return kept


def packed_pairs(pairs: list) -> bytes:
    """Condition pairs as subrecords."""
    return b''.join(pack_subrecord('CTDA', ctda) + extra for ctda, extra in pairs)
