"""PERK: what the converter reads of a Fallout perk, whose effects tes5_import/actors/perks_falloutnv.py makes.

See: docs/plans/more_perks.md#trees
"""

import struct

from ..tes4_reader import Record, get_formid_str, get_subrecord
from .common import emit_string

#: Condition function GetIsID, and its condition's size.
_GET_IS_ID, _CONDITION = 72, 28


def export_PERK(rec: Record) -> list:
    """A perk's names, and the actors its entries leave out: those a GetIsID condition says the target is not."""
    lines = []
    emit_string(lines, "EditorID", get_subrecord(rec, "EDID"))
    emit_string(lines, "FULL", get_subrecord(rec, "FULL"))
    spared = []
    for sub in rec.subrecords:
        if sub.type == "CTDA" and len(sub.data) >= _CONDITION and sub.data[0] >> 5 == 1:
            function, actor = struct.unpack_from("<H2xI", sub.data, 8)
            if function == _GET_IS_ID:
                spared.append(actor)
    return lines + [f"Spared[{i}]={get_formid_str(actor)}" for i, actor in enumerate(spared)]
