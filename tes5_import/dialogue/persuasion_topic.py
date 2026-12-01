"""The "Persuasion" topic: Morrowind's persuasion for a TES4 source's actors, from Skyrim's dialogue.

One top-level topic on every actor in TES4DispositionFaction; its silent line's
fragment (TES4_Persuade) sends TES4Persuade from the speaker, and MorrowindRuntime
opens its persuasion window over the Dialogue Menu.

See: docs/commentary/morrowind_runtime.md#persuasion-in-skyrims-dialogue
"""

import struct

from script_convert.pipeline import build_vmad_info_fragment
from ..actors.attribute_tables import PERSUASION_GMSTS
from ..actors.disposition import disposition_faction, tes3_rule
from ..base.writer import pack_group, pack_record, pack_string_subrecord, pack_subrecord
from ..packages.custom_roots import in_faction_gate
from .converter import convert_DIAL, make_dlbr, make_generic_quest

#: The quest owning the topic; a dependent reuses its master's.
PERSUASION_QUEST = 'TES4Persuasion'

#: The static fragment script of the topic's line.
PERSUADE_SCRIPT = 'TES4_Persuade'

#: Player topic category / subtype / SNAM (classify_topic's Custom topic).
_CATEGORY, _SUBTYPE, _SNAM = 0, 0, b'CUST'


def _title() -> str:
    """The persuasion window's title, the topic's text."""
    return dict(row.split('=', 1) for row in PERSUASION_GMSTS)['sPersuasionMenuTitle'].split(',', 1)[1]


def _line(fid: int, faction: int) -> bytes:
    """The silent line (one space: Skyrim lists no topic whose text is empty) any actor in `faction` answers; it persuades."""
    subs = pack_subrecord('VMAD', build_vmad_info_fragment('%08X' % fid, None, PERSUADE_SCRIPT))
    subs += pack_subrecord('ENAM', struct.pack('<HH', 0, 0))
    subs += pack_subrecord('CNAM', struct.pack('<B', 0))
    subs += pack_subrecord('TRDT', struct.pack('<IiI B3x I B3x', 0, 50, 0, 1, 0, 1))
    subs += pack_string_subrecord('NAM1', ' ') + pack_string_subrecord('NAM2', '') + pack_string_subrecord('NAM3', '')
    return pack_record('INFO', fid, 0, subs + in_faction_gate(faction, 1.0))


def persuasion_topic(writer, master_index=None) -> set:
    """Writes the topic for a TES4 source's actors; the start-game quest FormIDs.

    Written once, by the first plugin with TES4 actors; a dependent finds its master's.
    """
    faction = disposition_faction()
    if not faction or tes3_rule() or (master_index is not None
                                      and master_index.find_by_edid(b'QUST', PERSUASION_QUEST)):
        return set()
    quest = make_generic_quest(writer, PERSUASION_QUEST, 'TES4 Persuasion')
    dial_fid = writer.derive_formid('PERSUADE_DIAL', PERSUASION_QUEST)
    dlbr_fid = writer.derive_formid('PERSUADE_DLBR', PERSUASION_QUEST)
    writer.add_record('DLBR', make_dlbr(dlbr_fid, PERSUASION_QUEST + 'Branch', quest, dial_fid, True))
    dial = convert_DIAL({'RecordFlags': '0', 'FULL': _title()}, info_count=1, dlbr_fid=dlbr_fid,
                        quest_fid=quest, category=_CATEGORY, subtype=_SUBTYPE, snam=_SNAM,
                        edid_override=PERSUASION_QUEST + 'Topic', formid_override=dial_fid)
    info = _line(writer.derive_formid('PERSUADE_INFO', PERSUASION_QUEST), faction)
    writer.add_raw_group('DIAL', dial + pack_group(7, struct.pack('<I', dial_fid), info))
    return {quest}
