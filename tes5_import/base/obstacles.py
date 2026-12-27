"""Bases a script removes at runtime: navmesh obstacles, not walls.

A base whose own script calls `Disable` on itself and never `Enable` only ever
goes away during play (TES3's `ColonyMineBoulder2` boulders, which clear a mine
passage for quest CO_10). A navmesh baked with it as a wall stays cut after it
leaves. Skyrim's own answer is the base record's Obstacle flag: the engine cuts
the navmesh under the object while it is enabled. So the navmesh is generated
as if the object were gone and the base carries the flag. A base its script
also enables is built up during play and stays baked as standing.

See: docs/commentary/tes5_import_navmesh.md#scripted-blockers-are-obstacles
"""

import re

from .master_export import records_of
from .text_reader import get_int, get_str

#: Record flag bit 25, "Obstacle" on ACTI/CONT/FURN/MSTT/DOOR (xEdit wbDefinitionsTES5).
OBSTACLE_FLAG = 1 << 25

#: Export key on a base whose scripts are not SCPTs (Redguard): 1 when they only remove its own objects.
REMOVES_ITSELF = 'RemovesItself'

#: Export key on a DOOR drawn on a solid wall, with nobody's way through it (Redguard): 1.
LEADS_NOWHERE = 'LeadsNowhere'

#: The base types whose Skyrim record carries the Obstacle flag and whose source record carries a script.
OBSTACLE_SIGS = frozenset({'ACTI', 'CONT', 'FURN'})

_TOGGLE_RE = re.compile(r'(?:("[^"]*"|\w+)[ \t]*(?:\.|->)[ \t]*)?\b(disable|enable)\b', re.IGNORECASE)

_PATH_POINTS_RE = re.compile(r'(?:(\w+)[ \t]*\.[ \t]*)?\b(?:disable|enable)linkedpathpoints\b', re.IGNORECASE)

#: SCPT FormIDs (export hex, upper) whose script only removes its own object; built by index_obstacles.
_REMOVING_SCRIPTS = set()

#: SCPT FormIDs (export hex, upper) whose script opens and closes its own object's paths; built by index_obstacles.
_PATH_SCRIPTS = set()

#: Base FormIDs (export hex, upper) that toggle their paths and carry people; set by path_floors.
_FLOOR_BASES = set()


def code_lines(text: str):
    """The script source's lines, escaped or real breaks, with `;` comments cut off."""
    text = text.replace('\\r', '').replace('\\t', ' ').replace('\\n', '\n')
    for line in text.splitlines():
        yield line.split(';', 1)[0]


def removes_itself(text: str) -> bool:
    """True when the script disables its own object and never enables it."""
    verbs = {m.group(2).lower() for line in code_lines(text or '')
             for m in _TOGGLE_RE.finditer(line) if not m.group(1)}
    return verbs == {'disable'}


def toggles_own_paths(text: str) -> bool:
    """True when the script enables or disables its own object's linked path points."""
    return any(not m.group(1) for line in code_lines(text or '') for m in _PATH_POINTS_RE.finditer(line))


def index_obstacles(by_type: dict, master_export: dict) -> int:
    """Record every SCPT that removes its own object or toggles its paths, masters' too; returns the count."""
    _REMOVING_SCRIPTS.clear()
    _PATH_SCRIPTS.clear()
    _FLOOR_BASES.clear()
    scpts = [(get_str(r, 'FormID'), r) for r in by_type.get('SCPT', [])]
    scpts += records_of(master_export, 'SCPT')
    _REMOVING_SCRIPTS.update(fid.upper() for fid, r in scpts
                             if fid and removes_itself(get_str(r, 'SCTX')))
    _PATH_SCRIPTS.update(fid.upper() for fid, r in scpts
                         if fid and toggles_own_paths(get_str(r, 'SCTX')))
    return len(_REMOVING_SCRIPTS | _PATH_SCRIPTS)


def is_obstacle(rec: dict, sig: str) -> bool:
    """True when the base's script only removes its object (its SCPT, or the export's `RemovesItself`).

    See: docs/commentary/tes5_import_navmesh.md#scripted-blockers-are-obstacles
    """
    return sig in OBSTACLE_SIGS and bool(get_int(rec, REMOVES_ITSELF)
                                         or get_str(rec, 'SCRI').upper() in _REMOVING_SCRIPTS)


def _toggles_paths(rec: dict, sig: str) -> bool:
    """True when the base's own script opens and closes its paths."""
    return sig in OBSTACLE_SIGS and get_str(rec, 'SCRI').upper() in _PATH_SCRIPTS


def path_toggling(by_type: dict) -> list:
    """This plugin's bases whose own script opens and closes their paths."""
    return [r for sig in sorted(OBSTACLE_SIGS) for r in by_type.get(sig, []) if _toggles_paths(r, sig)]


def set_floor_bases(bases: set) -> None:
    """Take the path-toggling `bases` (FormIDs, export hex, upper) people walk on out of the obstacles.

    See: docs/commentary/tes5_import_navmesh.md#a-path-toggle-that-is-a-floor
    """
    _FLOOR_BASES.clear()
    _FLOOR_BASES.update(bases)


def has_obstacle_flag(rec: dict, sig: str) -> bool:
    """True when the base cuts the navmesh at runtime: it removes itself, or toggles its paths and is no floor.

    See: docs/commentary/tes5_import_navmesh.md#path-point-toggles-are-obstacles
    """
    return is_obstacle(rec, sig) or (_toggles_paths(rec, sig)
                                     and get_str(rec, 'FormID').upper() not in _FLOOR_BASES)
