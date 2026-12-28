"""STAT bases a script moves by name, written as MSTT so their collision moves with them.

The runtimes turn and slide script-moved objects with `TranslateTo`, which
carries collision only on a Moveable Static.
See: docs/commentary/asset_convert_collision.md#script-moved-stat-mstt
"""
import os
import re
from collections import Counter

from asset_convert.sources import source_files

from ..base.text_reader import unescape_value
from ..dialogue.morrowind_placements import export_records

#: `id->Rotate z 10` (TES3) or `RefId.SetAngle z 90` (TES4): group 1 is the moved id.
_MOVE_CALL = re.compile(r'(?i)("[^"]+"|[A-Za-z0-9_\'-]+)\s*(?:->|\.)\s*'
                        r'(?:rotate|rotateworld|move|moveworld|setpos|setangle)\b')

#: A move call without a reference: the script's own object.
_OWN_MOVE = re.compile(r'(?i)^\s*(?:self\s*\.\s*)?(?:rotate|setpos|setangle)\b')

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


def twin_path(path: str) -> str:
    """The path of the movable twin of a mesh whose base also stands unmoved elsewhere."""
    stem, ext = os.path.splitext(path)
    return stem + '_moved' + ext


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


def _is_moved(ref: dict, names: set) -> bool:
    """Whether a script moves this placement: one of `names` is its EditorID, or its export marks it."""
    return ref.get('EditorID', '').lower() in names or ref.get('ScriptMoved') == '1'


def moved_bases(names: set, stats: dict, refs) -> set:
    """The keys of `stats` (FormID -> STAT record) whose every placement in `refs` a script moves."""
    placed, moved = Counter(), Counter()
    for ref in refs:
        base = ref.get('NAME', '').upper()
        if base in stats:
            placed[base] += 1
            moved[base] += _is_moved(ref, names)
    for base, rec in stats.items():
        moved[base] += rec.get('EditorID', '').lower() in names
    return {base for base, count in placed.items() if moved[base] >= count}


def moved_among_others(names: set, stats: dict, refs, mesh_roots: list) -> dict:
    """Base FormID -> the FormIDs of its placements a script moves, for a base that also stands unmoved elsewhere.
    The mesh must hold a body, unless the export marks the placement moved.

    See: docs/commentary/asset_convert_collision.md#moved-twin
    """
    named, placed, marked = {}, Counter(), set()
    for ref in refs:
        base = ref.get('NAME', '').upper()
        if base in stats:
            placed[base] += 1
            if _is_moved(ref, names):
                named.setdefault(base, []).append(ref.get('FormID', '').upper())
            if ref.get('ScriptMoved') == '1':
                marked.add(base)
    return {base: fids for base, fids in named.items() if len(fids) < placed[base]
            and (base in marked or has_body(stats[base].get('Model.MODL', ''), mesh_roots))}


def self_moving_scripts(export_dir: str) -> set:
    """The FormIDs of the scripts that move the object they are on."""
    return {rec.get('FormID', '').upper()
            for rec in export_records(os.path.join(export_dir, 'SCPT.txt'), ('FormID', 'SCTX'))
            if any(_OWN_MOVE.match(line.split(';', 1)[0]) for line in unescape_value(rec.get('SCTX', '')).splitlines())}


def moved_activators(names: set, scripts: set, activators: dict, refs) -> set:
    """The keys of `activators` (FormID -> ACTI record) a script moves: their own, or one naming a placement."""
    moved = {base for base, rec in activators.items() if rec.get('SCRI', '').upper() in scripts}
    return moved | {ref.get('NAME', '').upper() for ref in refs
                    if ref.get('EditorID', '').lower() in names and ref.get('NAME', '').upper() in activators}


def has_body(model: str, mesh_roots: list) -> bool:
    """True when the source mesh holds a rigid body: a marker or a light beam has nothing to carry."""
    for root in mesh_roots:
        path = os.path.join(root, *model.lower().replace('\\', '/').split('/'))
        if source_files.exists(path):
            return b'bhkRigidBody' in source_files.read_bytes(path)
    return False


def twin_models(export_dir: str, mesh_roots: list) -> set:
    """The Model.MODL of every STAT and ACTI base that takes a movable twin (the mesh stage's view)."""
    names = moved_names(export_dir)
    stats, activators = ({rec.get('FormID', '').upper(): rec for rec in export_records(
        os.path.join(export_dir, f'{sig}.txt'), ('FormID', 'SCRI', 'Model.MODL'))} for sig in ('STAT', 'ACTI'))
    refs = list(export_records(os.path.join(export_dir, 'REFR.txt'), ('FormID', 'NAME', 'EditorID', 'ScriptMoved')))
    models = {activators[base].get('Model.MODL', '')
              for base in moved_activators(names, self_moving_scripts(export_dir), activators, refs)}
    models = {model for model in models if model and has_body(model, mesh_roots)}
    return models | {stats[base].get('Model.MODL', '')
                     for base in moved_among_others(names, stats, refs, mesh_roots)} - {''}


def moved_models(export_dir: str) -> set:
    """The Model.MODL of every base whose body a script moves, read straight from the export (the mesh stage's view):
    the STATs above, and the activators, talking ones too, whose every placement is marked `ScriptMoved=1`."""
    refs = list(export_records(os.path.join(export_dir, 'REFR.txt'), ('NAME', 'EditorID', 'ScriptMoved')))
    models = set()
    for signature, names in (('STAT', moved_names(export_dir)), ('ACTI', set()), ('TACT', set())):
        records = export_records(os.path.join(export_dir, f'{signature}.txt'), ('FormID', 'EditorID', 'Model.MODL'))
        bases = {rec.get('FormID', '').upper(): rec for rec in records}
        models |= {bases[base].get('Model.MODL', '') for base in moved_bases(names, bases, refs)}
    return models - {''}


def is_script_moved(form_id: str) -> bool:
    """Whether every placement of this STAT base is one a script moves."""
    return form_id.upper() in _MOVED_BASES
