"""Repairs sold by Skyrim's own smiths, in LegacyRuntime.esp: a quest, its topic and the lines that answer it.

The topic is a copy of vanilla's "What have you got for sale?" (OfferServicesTopic) for the members of
JobBlacksmithFaction, answered in vanilla's own voiced lines (DNAM). It is listed only while the global LegacyRuntime
keeps is 1: weapon condition on, and Skyrim's own weapons with it.

See: docs/commentary/tes_runtime_condition.md#skyrims-own-weapons
"""

import struct

from script_convert.pipeline import build_vmad_info_fragment
from tes5_import.base.conditions import build_ctda
from tes5_import.base.writer import (pack_formid_subrecord, pack_group, pack_record, pack_string_subrecord,
                                     pack_subrecord, pack_uint32_subrecord)
from tes5_import.dialogue.converter import convert_DIAL, make_dlbr
from tools.release.make_game_select_esp import SGE_FLAGS, build_glob, gate_ctda, quest_dnam

SMITH_SCRIPT = 'LegacyRuntimeSmith'

#: The global condition_rules.cpp sets (kSmithGlobal), and the quest, branch, topic and first line.
FID_GLOBAL, FID_QUEST, FID_BRANCH, FID_TOPIC, FID_FIRST_LINE = (0x0100080B, 0x0100080C, 0x0100080D, 0x0100080E,
                                                                0x0100080F)

_JOB_MERCHANT, _JOB_BLACKSMITH = 0x00051596, 0x0005091D

#: Eorlund Gray-Mane, who answers in his own line.
_EORLUND = 0x00013B9D
_EORLUND_LINE = 0x000BB8C8

#: The three lines any vanilla smith answers with, picked at random as vanilla does.
_SMITH_LINES = (0x0008069E, 0x000A9636, 0x000A9637)

_GET_IN_FACTION, _GET_IS_ID, _GET_OFFERS_SERVICES_NOW = 71, 72, 255
_ENAM_RANDOM = 2


def _is(function: int, param: int = 0) -> bytes:
    """`function(param) == 1` on the speaker."""
    return pack_subrecord('CTDA', build_ctda(function, param1=param))


def _line(fid: int, voiced: int, flags: int, gates: bytes) -> bytes:
    """An INFO said in the vanilla line `voiced`, whose end opens the repair window."""
    subs = pack_subrecord('VMAD', build_vmad_info_fragment('%08X' % fid, None, SMITH_SCRIPT))
    subs += pack_subrecord('ENAM', struct.pack('<HH', flags, 0)) + pack_subrecord('CNAM', b'\0')
    subs += pack_formid_subrecord('DNAM', voiced)
    subs += gates + _is(_GET_IN_FACTION, _JOB_MERCHANT) + _is(_GET_IN_FACTION, _JOB_BLACKSMITH)
    return pack_record('INFO', fid, 0, subs + _is(_GET_OFFERS_SERVICES_NOW) + gate_ctda(FID_GLOBAL, 1.0))


def _quest() -> bytes:
    """The running quest that owns the topic."""
    subs = pack_string_subrecord('EDID', 'LegacyRuntimeSmiths') + pack_string_subrecord('FULL', 'Smiths')
    subs += quest_dnam(SGE_FLAGS) + pack_subrecord('NEXT', b'') + pack_uint32_subrecord('ANAM', 0)
    return pack_record('QUST', FID_QUEST, 0, subs)


def _topic() -> bytes:
    """The topic, and Eorlund's line before the others."""
    lines = [_line(FID_FIRST_LINE, _EORLUND_LINE, 0, _is(_GET_IS_ID, _EORLUND))]
    lines += [_line(FID_FIRST_LINE + 1 + i, voiced, _ENAM_RANDOM, b'') for i, voiced in enumerate(_SMITH_LINES)]
    dial = convert_DIAL({'RecordFlags': '0', 'FULL': 'I need something repaired.'}, info_count=len(lines),
                        dlbr_fid=FID_BRANCH, quest_fid=FID_QUEST, category=0, subtype=0, snam=b'CUST',
                        edid_override='LegacyRuntimeSmithsTopic', formid_override=FID_TOPIC)
    return dial + pack_group(7, struct.pack('<I', FID_TOPIC), b''.join(lines))


def smith_records() -> dict:
    """{record type: its records' bytes} for LegacyRuntime.esp."""
    return {'GLOB': build_glob(FID_GLOBAL, 'LegacyRuntime_SmithRepairs'), 'DIAL': _topic(), 'QUST': _quest(),
            'DLBR': make_dlbr(FID_BRANCH, 'LegacyRuntimeSmithsBranch', FID_QUEST, FID_TOPIC, True)}


def last_formid() -> int:
    """The highest FormID used here."""
    return FID_FIRST_LINE + len(_SMITH_LINES)
