"""The windows in which a greeting offers its choices, the one its own result opens included.

See: docs/commentary/tes5_import_quest.md#a-greeting-that-moves-its-own-quest-on
"""

import re
import struct

from ..base.text_reader import info_result_script
from ..record_types.common import get_formid
from .quest import CTDA_OPS, quest_state_ctdas

_GET_STAGE = 58
_SET_STAGE = re.compile(r'\bsetstage[\s,]+"?(\w+)"?[\s,]+(\d+)', re.IGNORECASE)


def quest_ids(quests: list) -> dict:
    """{EditorID in lowercase: low 24 bits of the FormID} of the QUST records."""
    return {r.get('EditorID', '').lower(): get_formid(r, 'FormID') & 0xFFFFFF for r in quests}


def _stages_set(rec: dict, quests: dict) -> dict:
    """{quest's low 24 bits: the last stage} `rec`'s result sets."""
    return {quests[m[1].lower()]: int(m[2]) for m in _SET_STAGE.finditer(info_result_script(rec))
            if m[1].lower() in quests}


def _moved(pair: tuple, stages: dict) -> tuple:
    """A (CTDA, cis2) pair, as `GetStage == N` when the result's own stage N makes it fail."""
    ctda, cis2 = pair
    stage = stages.get(struct.unpack_from('<I', ctda, 12)[0] & 0xFFFFFF)
    if struct.unpack_from('<H', ctda, 8)[0] != _GET_STAGE or stage is None:
        return pair
    if CTDA_OPS[ctda[0] & 0xE0](stage, struct.unpack_from('<f', ctda, 4)[0]):
        return pair
    return bytes([ctda[0] & 0x1F]) + ctda[1:4] + struct.pack('<f', stage) + ctda[8:], cis2


def revealer_gates(rec: dict, offset: int, script_vars: dict, quests: dict, place: bool = False) -> list:
    """The gates a choice of greeting `rec` inherits: its timing conditions and, when its own
    result's stage would end that window, the same conditions at that stage.

    See: docs/commentary/tes5_import_quest.md#a-greeting-that-moves-its-own-quest-on
    """
    gate = quest_state_ctdas(rec, offset, script_vars, place=place)
    stages = _stages_set(rec, quests)
    after = list(dict.fromkeys(_moved(pair, stages) for pair in gate))
    return [gate] if after == gate else [gate, after]
