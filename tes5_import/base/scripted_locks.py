"""Doors a script locks by name: the AI keeps walking through them, as it did in the source game.

Oblivion's AI ignored locks; FO3/FNV's ignored any lock short of Requires Key.
Skyrim's AI passes only a locked door it owns. A quest that locks a door its
NPCs still use (CG02's `CG02ReactorStairDoor.Lock 100`, with Dad leading the
player through it to the target range) strands them. Such a door carries the
same owner exemption as a keyless barrier door.

See: docs/commentary/tes5_import_actors.md#scripted-locks
"""

import re

from .master_export import records_of
from .obstacles import code_lines
from .text_reader import get_int, get_str

_LOCK_RE = re.compile(r'\b(\w+)[ \t]*(?:\.|->)[ \t]*lock\b(?:[ \t]+(\d+))?', re.IGNORECASE)

#: Script fields that hold source text: SCPT source, stage / topic / terminal result scripts.
_SCRIPT_KEY_RE = re.compile(r'(?:SCTX|ResultScript\w*|\.Script)$')

#: Placed door FormIDs (export hex, upper) that some script locks by EditorID; built by index_scripted_locks.
_LOCKED_DOORS = set()


def lock_levels(text: str) -> dict:
    """Lowercased reference name -> the highest level a script source locks it with (-1 for a bare `Lock`)."""
    out = {}
    for line in code_lines(text or ''):
        for m in _LOCK_RE.finditer(line):
            name, level = m.group(1).lower(), int(m.group(2) or -1)
            out[name] = max(out.get(name, -1), level)
    return out


def _script_texts(by_type: dict):
    """Every script source text the records hold.

    Whether a field holds script text depends on its name only, so it is decided once per distinct name.
    """
    is_script = {}
    for recs in by_type.values():
        for rec in recs:
            for key, text in rec.items():
                hit = is_script.get(key)
                if hit is None:
                    hit = is_script[key] = bool(_SCRIPT_KEY_RE.search(key))
                if hit:
                    yield text


def _script_levels(by_type: dict) -> dict:
    """Every name the plugin's script sources lock, with its highest lock level."""
    out = {}
    for text in _script_texts(by_type):
        for name, level in lock_levels(text).items():
            out[name] = max(out.get(name, -1), level)
    return out


def index_scripted_locks(by_type: dict, master_export: dict, key_level: int = 0) -> int:
    """Record every placed door of the plugin a script locks by name; returns the count.

    With `key_level`, a door locked at or above it (by the script, or authored there and locked bare) is left out:
    that source's AI did not pass a Requires Key lock either.
    """
    _LOCKED_DOORS.clear()
    levels = _script_levels(by_type)
    doors = {get_str(r, 'FormID') for r in by_type.get('DOOR', [])}
    doors.update(fid for fid, _ in records_of(master_export, 'DOOR'))
    for rec in by_type.get('REFR', []):
        level = levels.get(get_str(rec, 'EditorID').lower())
        if level is None or get_str(rec, 'NAME') not in doors:
            continue
        if key_level and (level if level >= 0 else get_int(rec, 'XLOC.Level', -1)) >= key_level:
            continue
        _LOCKED_DOORS.add(get_str(rec, 'FormID').upper())
    return len(_LOCKED_DOORS)


def is_scripted_lock_door(rec: dict) -> bool:
    """True when a script locks this placed door by name and the source's AI still walked through it."""
    return get_str(rec, 'FormID').upper() in _LOCKED_DOORS
