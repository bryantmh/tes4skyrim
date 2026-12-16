"""STAT bases a script moves by name, written as MSTT so their collision moves with them.

The runtimes turn and slide script-moved objects with `TranslateTo`, which
carries collision only on a Moveable Static.
See: docs/commentary/asset_convert_collision.md#script-moved-stat-mstt
"""
import os
import re
from collections import Counter

from ..base.text_reader import unescape_value
from ..dialogue.morrowind_placements import export_records

#: `id->Rotate z 10` (TES3) or `RefId.SetAngle z 90` (TES4): group 1 is the moved id.
_MOVE_CALL = re.compile(r'(?i)("[^"]+"|[A-Za-z0-9_\'-]+)\s*(?:->|\.)\s*'
                        r'(?:rotate|rotateworld|move|moveworld|setpos|setangle)\b')

#: (export file, script text field) pairs scanned for move calls.
_SCRIPT_TEXT = (('SCPT.txt', 'SCTX'), ('MWIN.txt', 'ResultScript'))

#: Base FormIDs (upper-case hex) every placement of which a script moves.
_MOVED_BASES: set = set()


def moved_names(export_dir: str) -> set:
    """Lower-case ids the export's scripts move with Rotate, Move, SetPos or SetAngle, comments dropped."""
    names = set()
    for name, field in _SCRIPT_TEXT:
        for rec in export_records(os.path.join(export_dir, name), (field,)):
            for line in unescape_value(rec.get(field, '')).splitlines():
                code = line.split(';', 1)[0]
                names.update(who.strip('"').lower() for who in _MOVE_CALL.findall(code))
    return names


def register_script_moved_statics(by_type: dict, export_dir: str) -> int:
    """Index the STAT bases whose every placement a script moves by name; returns the count.

    CLEARS first. A placement counts when its own EditorID is named or its
    export marks it `ScriptMoved=1` (Redguard's carriers, moved by translated
    Papyrus); a named base EditorID counts once, for the one placement a TES3
    script reaches.
    """
    _MOVED_BASES.clear()
    stats = {rec.get('FormID', '').upper(): rec for rec in by_type.get('STAT', [])}
    _MOVED_BASES.update(moved_bases(moved_names(export_dir), stats, by_type.get('REFR', [])))
    return len(_MOVED_BASES)


def moved_bases(names: set, stats: dict, refs) -> set:
    """The keys of `stats` (FormID -> STAT record) whose every placement in `refs` a script moves."""
    placed, moved = Counter(), Counter()
    for ref in refs:
        base = ref.get('NAME', '').upper()
        if base in stats:
            placed[base] += 1
            moved[base] += ref.get('EditorID', '').lower() in names or ref.get('ScriptMoved') == '1'
    for base, rec in stats.items():
        moved[base] += rec.get('EditorID', '').lower() in names
    return {base for base, count in placed.items() if moved[base] >= count}


def moved_models(export_dir: str) -> set:
    """The Model.MODL of every STAT base a script moves, read straight from the export (the mesh stage's view)."""
    stats = {rec.get('FormID', '').upper(): rec
             for rec in export_records(os.path.join(export_dir, 'STAT.txt'), ('FormID', 'EditorID', 'Model.MODL'))}
    refs = export_records(os.path.join(export_dir, 'REFR.txt'), ('NAME', 'EditorID', 'ScriptMoved'))
    return {stats[base].get('Model.MODL', '') for base in moved_bases(moved_names(export_dir), stats, refs)} - {''}


def is_script_moved(form_id: str) -> bool:
    """Whether every placement of this STAT base is one a script moves."""
    return form_id.upper() in _MOVED_BASES
