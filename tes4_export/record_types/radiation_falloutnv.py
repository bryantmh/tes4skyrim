"""FO3/FNV radiation fields: the sickness stages (RADS), what a magic effect changes, and placed radiation.

A RADS names the rad level its stage starts at and the spell the player carries in it. An MGEF's archetype
and actor value say whether it moves Rad Level (54) or Rad Resistance (20). A reference's XRAD is the rads
per second it gives off at its centre, falling to nothing at its XRDS radius. A water's actor effect (WATR
XNAM) is what irradiates whoever wades or swims in it, and an activator can be water (ACTI WNAM).

See: docs/commentary/tes_runtime_radiation.md#authored-data
"""

import struct

from ..tes4_reader import Record, get_formid_str, get_subrecord
from .common import emit_formid, emit_string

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


def emit_radio(lines: list, rec: Record) -> None:
    """A radio station's XRDO: how far, and from which reference, it is heard.

    See: docs/commentary/tes5_import_radio_falloutnv.md#range
    """
    xrdo = get_subrecord(rec, "XRDO")
    if xrdo and len(xrdo.data) >= 16:
        radius, kind, static, place = struct.unpack_from('<fIfI', xrdo.data, 0)
        lines += [f"XRDO.Radius={radius}", f"XRDO.Range={kind}", f"XRDO.Static={static}",
                  f"XRDO.Position={get_formid_str(place)}"]


def emit_water_deltas(lines: list, rec: Record) -> None:
    """A water's actor effect (XNAM), the SPEL that irradiates or harms whoever is in it."""
    emit_formid(lines, "XNAM.ActorEffect", get_subrecord(rec, "XNAM"))


def emit_activator_deltas(lines: list, rec: Record) -> None:
    """An activator's water type (WNAM), of which it is a volume, and the radio station (RNAM) it plays."""
    emit_formid(lines, "WNAM.WaterType", get_subrecord(rec, "WNAM"))
    emit_formid(lines, "RNAM.RadioStation", get_subrecord(rec, "RNAM"))
