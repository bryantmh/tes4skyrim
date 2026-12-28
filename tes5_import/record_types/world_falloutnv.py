"""FO3/FNV marker base objects that have no Oblivion counterpart.

FO3/FNV reuse the low FormID space Oblivion fills with real content -- 0x21 is
FNV's CollisionMarker and Oblivion's FlameNode3, 0x15 is MultiBoundMarker and
JailPants -- so these substitutions must never reach a TES4 plugin. The table
is selected per source, not merged into TES4_MARKER_FORMID_TO_SKYRIM.

See: docs/commentary/tes4_export_falloutnv.md#marker-base-objects
See: docs/commentary/tes4_export_falloutnv.md#child-worldspaces
"""

import struct

from core.plugin_masters import is_fallout_header

from ..base.writer import pack_subrecord
from .common import get_float, get_formid, get_int

_XMARKER = 0x0000003B
_XMARKER_HEADING = 0x00000034

#: FO3/FNV marker base FormID -> the Skyrim.esm invisible marker to stand in.
FALLOUT_MARKER_FORMID_TO_SKYRIM = {
    0x00000015: _XMARKER,          # MultiBoundMarker
    0x0000001F: _XMARKER,          # RoomMarker
    0x00000021: _XMARKER,          # CollisionMarker
    0x00000023: _XMARKER,          # AudioMarker
    0x00000032: _XMARKER_HEADING,  # COCMarkerHeading
    0x00000033: _XMARKER,          # RadiationMarker
}

#: Record types only FO3/FNV emit; their presence identifies the source game.
FALLOUT_ONLY_SIGS = ('NAVM', 'TERM', 'MSTT', 'IDLM', 'PWAT', 'CCRD', 'REPU')

#: True while converting an FO3/FNV source; set once per plugin at import start.
_IS_FALLOUT_SOURCE = []

#: Skyrim's lock level per TERM difficulty: Very Easy..Very Hard (GetLockLevel's bands), then 5 Requires Key.
_TERMINAL_LOCK_LEVELS = (1, 25, 50, 75, 100, 255)

#: TERM DNAM flag Unlocked.
_TERMINAL_UNLOCKED = 0x02

#: Locked menu TERM FormID (export text) -> the Skyrim lock level its placements start at; set per plugin.
_TERMINAL_LOCKS = {}


def register_terminal_locks(records) -> int:
    """Index every locked TERM with a menu, masters' included, by FormID; the count.

    See: docs/commentary/tes_runtime_terminals.md#lock-on-the-hud
    """
    _TERMINAL_LOCKS.clear()
    for rec in records:
        if get_int(rec, 'ItemCount') and not get_int(rec, 'DNAM.Flags') & _TERMINAL_UNLOCKED:
            difficulty = min(max(get_int(rec, 'DNAM.Difficulty'), 0), len(_TERMINAL_LOCK_LEVELS) - 1)
            _TERMINAL_LOCKS[rec['FormID'].upper()] = _TERMINAL_LOCK_LEVELS[difficulty]
    return len(_TERMINAL_LOCKS)


def terminal_lock_level(base_fid: str) -> int:
    """The Skyrim lock level a placement of this base starts locked at; -1 when it is no locked terminal."""
    return _TERMINAL_LOCKS.get((base_fid or '').upper(), -1)


def is_fallout_export(by_type: dict) -> bool:
    """True when these exported records came from FO3/FNV, by their plugin's header or a type only it has.

    See: docs/commentary/tes4_export_falloutnv.md#which-game
    """
    fallout = getattr(by_type, 'fallout', None)
    return fallout if fallout is not None else any(by_type.get(sig) for sig in FALLOUT_ONLY_SIGS)


def is_fallout_export_dir(folder) -> bool:
    """True when an export folder holds FO3/FNV records."""
    return is_fallout_header(str(folder))


def register_fallout_source(by_type: dict):
    """Detect and record whether this run's source plugin is FO3/FNV."""
    _IS_FALLOUT_SOURCE.clear()
    if is_fallout_export(by_type):
        _IS_FALLOUT_SOURCE.append(True)


def is_fallout_source() -> bool:
    """True when this run's source plugin is FO3/FNV."""
    return bool(_IS_FALLOUT_SOURCE)


def marker_substitute(name_raw: int):
    """The Skyrim invisible marker standing in for an FO3/FNV marker base."""
    if not _IS_FALLOUT_SOURCE:
        return None
    return FALLOUT_MARKER_FORMID_TO_SKYRIM.get(name_raw)


#: TES5 PNAM bits: land, LOD, map, water, climate, sky cell (bit 5 is FO3-only).
TES5_PARENT_USE_MASK = 0x5F

#: DATA bits TES4, FO3/FNV and TES5 all define: Small World, Can't Fast Travel.
_SHARED_WORLD_FLAGS = 0x03


def parent_use_flags(rec: dict):
    """PNAM for a child worldspace: the authored FO3/FNV bits, else None.

    See: docs/commentary/tes4_export_falloutnv.md#child-worldspaces
    """
    flags = get_int(rec, 'PNAM.Flags', None)
    return None if flags is None else flags & TES5_PARENT_USE_MASK


def patrol_data_subrecords(rec: dict) -> bytes:
    """A patrol point's Patrol Data: its idle time, with vanilla's empty script, idle and topic; b'' for other places.

    See: docs/commentary/tes5_import_package.md#fallout-linked-references
    """
    if 'XPRD.IdleTime' not in rec:
        return b''
    return (pack_subrecord('XPRD', struct.pack('<f', get_float(rec, 'XPRD.IdleTime'))) + pack_subrecord('XPPA', b'')
            + pack_subrecord('INAM', bytes(4)) + pack_subrecord('PDTO', bytes(8)))


def activate_parent_subrecords(rec: dict) -> bytes:
    """XAPD, then one XAPR per parent sorted by FormID; b'' for a reference with none.

    FO3/FNV and Skyrim share the layout: activating a parent also activates
    this reference after the delay (CG04's wall-panel switch opens its door).
    See: docs/commentary/tes4_export_falloutnv.md#activate-parents
    """
    parents, i = [], 0
    while rec.get(f'XAPR[{i}].Ref'):
        parents.append((get_formid(rec, f'XAPR[{i}].Ref'), float(rec.get(f'XAPR[{i}].Delay') or 0)))
        i += 1
    if not parents:
        return b''
    out = pack_subrecord('XAPD', struct.pack('<B', int(rec.get('XAPD.ParentActivateOnly') or 0)))
    return out + b''.join(pack_subrecord('XAPR', struct.pack('<If', fid, delay)) for fid, delay in sorted(parents))


def world_map_offset(rec: dict) -> tuple:
    """ONAM (scale, x, y, z): the authored FO3/FNV map offset, else identity."""
    return (get_float(rec, 'ONAM.Scale', 1.0),
            get_float(rec, 'ONAM.CellXOffset'),
            get_float(rec, 'ONAM.CellYOffset'), 0.0)


def tes5_world_flags(flags: int) -> int:
    """WRLD DATA flags rebased onto the TES5 bit layout."""
    return (flags & _SHARED_WORLD_FLAGS) | (0x08 if flags & 0x10 else 0)
