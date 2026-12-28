"""Scripted `<actor>.Cast <touch spell> <target>` sites, scanned once so the importer's pool and the script converter agree.

See: docs/commentary/script_convert.md#a-scripted-touch-cast-walks-to-its-target
"""
import re
from collections import defaultdict

from ..base.text_reader import get_int, get_str
from ..dialogue.say_topics import alias_pools, collect_script_texts, script_lines

_CALL_RE = re.compile(r'^\s*(?:"?(\w+)"?\s*\.\s*)?cast\b[\s,]+"?(\w+)"?[\s,]+"?(\w+)', re.IGNORECASE)

#: A script's own variable declaration.
_VARIABLE_RE = re.compile(r'^\s*(?:ref|reference|short|long|int|float)\s+(\w+)', re.IGNORECASE)


def touch_cast_key(caster: str, spell: str, target: str) -> str:
    """`caster|spell|target`, lowercased; the caster is empty when a script's own object casts."""
    return '|'.join((part or '').strip(' \t,"').lower() for part in (caster, spell, target))


def _is_touch(spell: dict) -> bool:
    """True when the spell has effects and every one of them is Touch."""
    kinds = {get_str(spell, f'Effect[{i}].Type') for i in range(get_int(spell, 'EffectCount', 0) or 0)}
    return kinds == {'Touch'}


def _sites(by_type: dict):
    """(call match, its script's own names, an actor's script?) of every scripted Cast with a spell and a target."""
    on_actors = {get_str(r, 'SCRI').upper() for sig in ('NPC_', 'CREA') for r in by_type.get(sig, [])}
    bodies = [(get_str(r, 'SCTX') or '', get_str(r, 'FormID').upper() in on_actors) for r in by_type.get('SCPT', [])]
    results = collect_script_texts({sig: by_type.get(sig, []) for sig in ('INFO', 'QUST')})
    for text, on_actor in bodies + [(t, False) for t in results]:
        lines = list(script_lines([text]))
        declared = {m.group(1).lower() for m in map(_VARIABLE_RE.match, lines) if m}
        yield from ((m, declared, on_actor) for m in map(_CALL_RE.match, lines) if m)


def build_touch_cast_slots(by_type: dict, spells: list, actors: list) -> dict:
    """{touch_cast_key: (first alias id, slot count)} of the calls an actor makes at a named reference.

    `spells` are the SPEL and `actors` the ACHR/ACRE records in reach, masters' first.
    """
    touch = {get_str(r, 'EditorID').lower(): _is_touch(r) for r in spells if get_str(r, 'EditorID')}
    casters = {get_str(r, 'EditorID').lower() for r in actors if get_str(r, 'EditorID')}
    counts = defaultdict(int)
    for m, declared, on_actor in _sites(by_type):
        caster, spell, target = ((part or '').lower() for part in m.groups())
        by_actor = caster in casters if caster else on_actor
        if by_actor and touch.get(spell) and target not in declared:
            counts[touch_cast_key(caster, spell, target)] += 1
    return alias_pools(counts)
