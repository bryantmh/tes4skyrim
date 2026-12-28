"""FO3/FNV WEAP fields past the shot itself: repair, wear, reload and jam times, casings and weapon mods.

See: docs/commentary/tes4_export_falloutnv.md#weapon-condition-and-mods
"""

import struct

from ..tes4_reader import Record, get_all_subrecords, get_subrecord
from .common import emit_float, emit_formid, emit_string

#: Weapon mods a WEAP can carry, and the models it names: one per combination of them.
_MOD_SLOTS = 3
_MOD_COMBINATIONS = 7

#: FNV's DNAM: the three mods' effects, their first values and their second values.
_MOD_EFFECTS = 140
_MOD_VALUES_A = 152
_MOD_VALUES_B = 184
_FNV_DNAM_SIZE = 204


def _emit_condition(lines: list, rec: Record, dnam):
    """Flags 2 at 56, Override Damage to Weapon Mult 84, Reload Time 92, Jam Time 96; the Repair List."""
    if dnam and len(dnam.data) >= 60:
        lines.append(f"DNAM.Flags2={struct.unpack_from('<I', dnam.data, 56)[0]}")
    if dnam and len(dnam.data) >= 100:
        emit_float(lines, "DNAM.DamageToWeaponMult", dnam, 84)
        emit_float(lines, "DNAM.ReloadTime", dnam, 92)
        emit_float(lines, "DNAM.JamTime", dnam, 96)
    emit_formid(lines, "REPL", get_subrecord(rec, "REPL"))


def _emit_npc_use(lines: list, dnam):
    """What an NPC with the gun goes by: ranges at 44 and 48, Sight Usage 124, delay between single shots 128 and 132."""
    if not dnam:
        return
    for key, at in (("MinRange", 44), ("MaxRange", 48), ("SightUsage", 124), ("FireDelayMin", 128),
                    ("FireDelayMax", 132)):
        if len(dnam.data) >= at + 4:
            emit_float(lines, f"DNAM.{key}", dnam, at)


def _emit_mods(lines: list, rec: Record, dnam):
    """Each mod's item, effect and values, and the models worn with each combination of mods."""
    for slot in range(1, _MOD_SLOTS + 1):
        emit_formid(lines, f"WMI{slot}", get_subrecord(rec, f"WMI{slot}"))
    for combination in range(1, _MOD_COMBINATIONS + 1):
        emit_string(lines, f"MWD{combination}", get_subrecord(rec, f"MWD{combination}"))
        emit_formid(lines, f"WNM{combination}", get_subrecord(rec, f"WNM{combination}"))
    for sig in ("WMS1", "WMS2"):
        emit_formid(lines, sig, get_subrecord(rec, sig))
    if not dnam or len(dnam.data) < _FNV_DNAM_SIZE:
        return
    for i in range(_MOD_SLOTS):
        lines.append(f"DNAM.ModEffect{i + 1}={struct.unpack_from('<I', dnam.data, _MOD_EFFECTS + 4 * i)[0]}")
        emit_float(lines, f"DNAM.ModValueA{i + 1}", dnam, _MOD_VALUES_A + 4 * i)
        emit_float(lines, f"DNAM.ModValueB{i + 1}", dnam, _MOD_VALUES_B + 4 * i)


def emit_weapon_upkeep(lines: list, rec: Record):
    """The WEAP fields weapon condition, casings and weapon mods read."""
    dnam = get_subrecord(rec, "DNAM")
    _emit_condition(lines, rec, dnam)
    _emit_npc_use(lines, dnam)
    emit_string(lines, "MOD2", get_subrecord(rec, "MOD2"))
    _emit_mods(lines, rec, dnam)


def emit_ammo_effects(lines: list, rec: Record):
    """The AMEF records an AMMO applies to every shot, in order."""
    effects = get_all_subrecords(rec, "RCIL")
    lines.append(f"RCIL.Count={len(effects)}")
    for i, sub in enumerate(effects):
        emit_formid(lines, f"RCIL[{i}]", sub)


def export_AMMO_EFFECT(rec: Record) -> list:
    """An ammo effect: its type (4 is weapon condition), operation (0 add, 1 multiply, 2 subtract) and value."""
    lines = []
    emit_string(lines, "EditorID", get_subrecord(rec, "EDID"))
    emit_string(lines, "FULL", get_subrecord(rec, "FULL"))
    data = get_subrecord(rec, "DATA")
    if data and len(data.data) >= 12:
        lines.append(f"DATA.Type={struct.unpack_from('<I', data.data, 0)[0]}")
        lines.append(f"DATA.Operation={struct.unpack_from('<I', data.data, 4)[0]}")
        emit_float(lines, "DATA.Value", data, 8)
    return lines
