"""FO3/FNV head parts: the HDPT record (beards, brows, an eyepatch) and the ones an NPC wears.

See: docs/commentary/asset_convert_facegen.md#fallout-head-parts
"""

from ..tes4_reader import Record, get_all_subrecords, get_subrecord
from .common import emit_formid, emit_model, emit_string, emit_u8


def export_HEADPART(rec: Record) -> list:
    """An HDPT: its model, texture swaps, playable flag and the further parts it brings (HNAM)."""
    lines = []
    emit_string(lines, "EditorID", get_subrecord(rec, "EDID"))
    emit_string(lines, "FULL", get_subrecord(rec, "FULL"))
    emit_model(lines, "Model", rec)
    emit_u8(lines, "DATA.Flags", get_subrecord(rec, "DATA"))
    for i, sub in enumerate(get_all_subrecords(rec, "HNAM")):
        emit_formid(lines, f"ExtraPart[{i}]", sub)
    return lines


def emit_npc_head_parts(lines: list, rec: Record):
    """The HDPT records an NPC_ wears."""
    for i, sub in enumerate(get_all_subrecords(rec, "PNAM")):
        emit_formid(lines, f"HeadPart[{i}]", sub)
