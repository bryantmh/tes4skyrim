"""Activators that take a mesh twin: a trigger only actors set off, a mesh only they bump into, and a trap volume
without a trap script.

See: docs/commentary/asset_convert_collision.md#actor-trigger-twin
See: docs/commentary/asset_convert_collision.md#idle-trap-twin
"""

import os
import re

from asset_convert.nif.trigger_volume import (has_trap_volume_nif, idle_trap_path, is_trigger_volume_nif,
                                              stops_the_living_nif, twin_path)
from asset_convert.sources import source_files

from .master_export import records_of
from .obstacles import code_lines
from .text_reader import get_str

#: A block a trigger volume fires, and its filter: the event, then the reference or `player`.
_BLOCK_RE = re.compile(r'^\s*begin\s+(ontrigger\w*|onhit\w*|onmagiceffecthit)\b[\s,]*"?(\w*)', re.IGNORECASE)

#: Events only an actor raises, whatever their filter.
_ACTOR_EVENTS = frozenset({'ontriggeractor', 'ontriggermob'})

#: Events whose filter says who raises them.
_FILTERED_EVENTS = frozenset({'ontrigger', 'ontriggerenter', 'ontriggerleave'})

#: The declaration that makes TES4's engine deal a trap's damage.
_TRAP_VARIABLE_RE = re.compile(r'^\s*(?:short|long|int|float)\s+ftrapdamage\b', re.IGNORECASE)

#: ACTI FormIDs (export hex, upper) -> the twin's model path; built by index_actor_triggers.
_ACTOR_TRIGGERS: dict = {}


def fires_for_actors_only(text: str, actor_refs: set) -> bool:
    """True when the script has trigger blocks and each one is raised by an actor alone."""
    blocks = [(m.group(1).lower(), m.group(2).lower())
              for m in map(_BLOCK_RE.match, code_lines(text or '')) if m]
    return bool(blocks) and all(event in _ACTOR_EVENTS
                                or event in _FILTERED_EVENTS and who in actor_refs
                                for event, who in blocks)


def is_trap_script(text: str) -> bool:
    """True when the script declares `fTrapDamage`."""
    return any(map(_TRAP_VARIABLE_RE.match, code_lines(text or '')))


def _mesh_is(test, model: str, roots: list) -> bool:
    """`test` of the bytes of `model` in the first mesh tree holding it."""
    for root in roots:
        path = os.path.join(root, *model.lower().replace('\\', '/').split('/'))
        if source_files.exists(path):
            return test(source_files.read_bytes(path))
    return False


def index_actor_triggers(by_type: dict, master_export, mesh_roots: list) -> int:
    """Record every ACTI of this plugin that takes a twin; returns the count."""
    _ACTOR_TRIGGERS.clear()
    own = [(get_str(r, 'FormID'), r) for r in by_type.get('SCPT', [])]
    scripts = {fid.upper(): get_str(r, 'SCTX') for fid, r in records_of(master_export, 'SCPT') + own}
    placed = records_of(master_export, 'ACHR', 'ACRE') + [(None, r) for s in ('ACHR', 'ACRE') for r in by_type.get(s, [])]
    actors = {get_str(r, 'EditorID').lower() for _fid, r in placed} - {''} | {'player', 'playerref'}
    actor_only = {fid for fid, text in scripts.items() if fires_for_actors_only(text, actors)}
    traps = {fid for fid, text in scripts.items() if is_trap_script(text)}
    known = {}

    def is_a(test, model: str) -> bool:
        """`_mesh_is`, answered once per test and mesh."""
        key = test, model.lower()
        if key not in known:
            known[key] = _mesh_is(test, model, mesh_roots)
        return known[key]

    for rec in by_type.get('ACTI', []):
        model, script = get_str(rec, 'Model.MODL'), get_str(rec, 'SCRI').upper()
        if model and (script in actor_only and is_a(is_trigger_volume_nif, model) or is_a(stops_the_living_nif, model)):
            _ACTOR_TRIGGERS[get_str(rec, 'FormID').upper()] = twin_path(model)
        elif model and script not in traps and is_a(has_trap_volume_nif, model):
            _ACTOR_TRIGGERS[get_str(rec, 'FormID').upper()] = idle_trap_path(model)
    return len(_ACTOR_TRIGGERS)


def trigger_model(rec: dict) -> str:
    """The model the converted ACTI names: its twin, or its own."""
    return _ACTOR_TRIGGERS.get(get_str(rec, 'FormID').upper()) or get_str(rec, 'Model.MODL')
