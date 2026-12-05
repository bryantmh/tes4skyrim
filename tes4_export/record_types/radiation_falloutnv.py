"""FO3/FNV radiation fields: the sickness stages (RADS), what a magic effect changes, and placed radiation.

A RADS names the rad level its stage starts at and the spell the player carries in it. An MGEF's archetype
and actor value say whether it moves Rad Level (54) or Rad Resistance (20). A reference's XRAD is the rads
per second it gives off at its centre, falling to nothing at its XRDS radius.

See: docs/commentary/tes_runtime_radiation.md#authored-data
"""

import struct

from ..tes4_reader import Record, get_formid_str, get_subrecord
from .common import emit_string

#: FNV MGEF DATA: archetype and actor value sit after the 64 bytes TES4 shares (wbDefinitionsFNV).
_MGEF_ARCHETYPE_OFFSET = 64


def export_RADIATION_STAGE(rec: Record) -> list:
    """A RADS: its EditorID, the rad level the stage starts at and its actor effect (a SPEL)."""
    lines = []
    emit_string(lines, "EditorID", get_subrecord(rec, "EDID"))
    data = get_subrecord(rec, "DATA")
    if data and len(data.data) >= 8:
        threshold, spell = struct.unpack_from("<II", data.data, 0)
        lines += [f"DATA.Threshold={threshold}", f"DATA.ActorEffect={get_formid_str(spell)}"]
    return lines


def emit_mgef_deltas(lines: list, rec: Record) -> None:
    """An MGEF's FO3/FNV archetype and actor value, which TES4's layout does not carry."""
    data = get_subrecord(rec, "DATA")
    if data and len(data.data) >= _MGEF_ARCHETYPE_OFFSET + 8:
        archetype, actor_value = struct.unpack_from("<Ii", data.data, _MGEF_ARCHETYPE_OFFSET)
        lines += [f"DATA.Archetype={archetype}", f"DATA.ActorValue={actor_value}"]


def emit_radiation(lines: list, rec: Record) -> None:
    """A reference's XRAD: the rads per second it gives off at its centre."""
    xrad = get_subrecord(rec, "XRAD")
    if xrad and len(xrad.data) >= 4:
        lines.append(f"XRAD.Radiation={struct.unpack_from('<f', xrad.data, 0)[0]}")
