"""FO3/FNV head parts: the HDPT record (beards, brows, an eyepatch) and the ones an NPC wears.

See: docs/commentary/asset_convert_facegen.md#fallout-head-parts
"""

import struct

from ..tes4_reader import Record, get_all_subrecords, get_formid_str, get_subrecord
from .common import emit_formid, emit_model, emit_string, emit_u8


def _emit_texture_swaps(lines: list, rec: Record):
    """MODS: each swapped shape's name, texture set and index in the model."""
    mods = get_subrecord(rec, "MODS")
    if not mods:
        return
    at = 4
    for i in range(struct.unpack_from('<I', mods.data, 0)[0]):
        size = struct.unpack_from('<I', mods.data, at)[0]
        name = mods.data[at + 4:at + 4 + size].decode('latin-1')
        texture, index = struct.unpack_from('<II', mods.data, at + 4 + size)
        at += 12 + size
        lines.append(f"MODS[{i}].Shape={name}")
        lines.append(f"MODS[{i}].TextureSet={get_formid_str(texture)}")
        lines.append(f"MODS[{i}].Index={index}")


def export_HEADPART(rec: Record) -> list:
    """An HDPT: its model, texture swaps, playable flag and the further parts it brings (HNAM)."""
    lines = []
    emit_string(lines, "EditorID", get_subrecord(rec, "EDID"))
    emit_string(lines, "FULL", get_subrecord(rec, "FULL"))
    emit_model(lines, "Model", rec)
    _emit_texture_swaps(lines, rec)
    emit_u8(lines, "DATA.Flags", get_subrecord(rec, "DATA"))
    for i, sub in enumerate(get_all_subrecords(rec, "HNAM")):
        emit_formid(lines, f"ExtraPart[{i}]", sub)
    return lines


def emit_npc_head_parts(lines: list, rec: Record):
    """The HDPT records an NPC_ wears."""
    for i, sub in enumerate(get_all_subrecords(rec, "PNAM")):
        emit_formid(lines, f"HeadPart[{i}]", sub)
