"""Movable twins: of the STAT bases a script moves only some placements of, and of the activators a script moves.

A base with unmoved placements stays a STAT; the placements a script names stand on a Moveable Static of their own,
whose mesh has a keyframed body, so their collision goes with them. A moved activator names that mesh itself.
See: docs/commentary/asset_convert_collision.md#moved-twin
"""

from ..base.actor_triggers import trigger_model
from ..base.text_reader import get_str
from ..base.writer import pack_record, pack_string_subrecord, pack_uint8_subrecord
from .common import common_header_subs, prefix_path
from .script_moved import has_body, moved_activators, moved_among_others, moved_names, self_moving_scripts, twin_path

#: Placement FormID (upper-case hex) -> the twin record's output FormID.
_TWIN_OF: dict = {}

#: FormIDs (upper-case hex) of the activators that name the twin mesh.
_MOVED_ACTIVATORS: set = set()


def _twin_record(rec: dict, fid: int) -> bytes:
    """The Moveable Static standing in for one STAT base."""
    subs = common_header_subs({**rec, 'EditorID': get_str(rec, 'EditorID') + 'Moved'}, need_full=False,
                              obnd_sig='STAT')
    subs += pack_string_subrecord('MODL', prefix_path(twin_path(get_str(rec, 'Model.MODL'))))
    return pack_record('MSTT', fid, 0, subs + pack_uint8_subrecord('DATA', 0))


def register_moved_twins(by_type: dict, export_dir: str, writer, mesh_roots: list) -> int:
    """Write the twins, index the placements that stand on them and the moved activators; returns how many of both."""
    _TWIN_OF.clear()
    _MOVED_ACTIVATORS.clear()
    names, refs = moved_names(export_dir), by_type.get('REFR', [])
    stats = {rec.get('FormID', '').upper(): rec for rec in by_type.get('STAT', [])}
    for base, placements in moved_among_others(names, stats, refs).items():
        if not has_body(get_str(stats[base], 'Model.MODL'), mesh_roots):
            continue
        twin = writer.derive_formid('MSTT_MOVED', base)
        writer.add_record('MSTT', _twin_record(stats[base], twin))
        _TWIN_OF.update(dict.fromkeys(placements, twin))
    activators = {rec.get('FormID', '').upper(): rec for rec in by_type.get('ACTI', [])}
    _MOVED_ACTIVATORS.update(fid for fid in moved_activators(names, self_moving_scripts(export_dir), activators, refs)
                             if has_body(get_str(activators[fid], 'Model.MODL'), mesh_roots))
    return len(_TWIN_OF) + len(_MOVED_ACTIVATORS)


def moved_twin(rec: dict) -> int:
    """The twin a placement stands on, or 0."""
    return _TWIN_OF.get(rec.get('FormID', '').upper(), 0)


def activator_model(rec: dict) -> str:
    """The model a converted ACTI names: a moved one's keyframed twin, else a trigger's twin or its own."""
    if rec.get('FormID', '').upper() in _MOVED_ACTIVATORS:
        return twin_path(get_str(rec, 'Model.MODL'))
    return trigger_model(rec)
