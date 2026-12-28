"""Packages whose actor a script moves: from the package's own end block, or from any script.

See: docs/commentary/tes5_import_package.md#a-travel-that-ends-in-a-move-is-not-kept
"""

import re

from .actor_wiring import authored_packages, default_package_list, stand_still_list
from ..base.obstacles import code_lines
from ..base.text_reader import get_formid, get_int, get_str

#: One `begin OnPackageEnd|OnPackageDone <package>` block: the package's EditorID and the body.
_END_BLOCK = re.compile(r'^[ \t]*begin[ \t]+onpackage(?:end|done)[ \t]+(\w+)(.*?)^[ \t]*end\b', re.I | re.M | re.S)
#: A command that places its receiver elsewhere; the receiver is empty for the script's own actor.
_MOVE = re.compile(r'(?:\b(\w+)[ \t]*\.[ \t]*)?\b(?:moveto|positioncell|positionworld)\b', re.I)
#: Record types whose text holds script lines, and the end of the keys that hold them.
_SCRIPTED, _SCRIPT_KEYS = ('SCPT', 'QUST', 'INFO', 'PACK'), ('SCTX', 'ResultScript')
#: The key `mark_moved_creatures` sets on a CREA record.
MOVED_CREATURE = 'MovedByScript'
#: PLDT.Type near a reference.
_NEAR_REFERENCE = 0


def _end_blocks(text: str) -> list:
    """[(lowercased package EditorID, body)] of each end block in script `text`."""
    return [(package.lower(), body) for package, body in _END_BLOCK.findall('\n'.join(code_lines(text)))]


def end_block_packages(by_type: dict) -> set:
    """Lowercased EditorIDs of every package a script's end block names."""
    return {package for rec in by_type.get('SCPT', []) for package, _body in _end_blocks(get_str(rec, 'SCTX'))}


def moved_at_end(text: str, own_refs: set) -> set:
    """The packages at whose end `text` moves its own actor, placed as `own_refs` (all lowercase)."""
    return {package for package, body in _end_blocks(text)
            if any(not receiver or receiver.lower() in own_refs for receiver in _MOVE.findall(body))}


def packages_ending_in_a_move(by_type: dict) -> set:
    """Lowercased EditorIDs of every package whose end block, in its actor's script, moves that actor."""
    texts = {rec.get('FormID', ''): get_str(rec, 'SCTX') for rec in by_type.get('SCPT', [])}
    placed = {}
    for sig in ('ACHR', 'ACRE'):
        for ref in by_type.get(sig, []):
            placed.setdefault(ref.get('NAME', ''), set()).add(get_str(ref, 'EditorID').lower())
    out = set()
    for sig in ('NPC_', 'CREA'):
        for actor in by_type.get(sig, []):
            text = texts.get(actor.get('SCRI', ''))
            if text:
                out |= moved_at_end(text, placed.get(actor.get('FormID', ''), set()) - {''})
    return out


def moved_refs(by_type: dict) -> set:
    """Lowercased EditorIDs of every reference a script line moves by name."""
    moved = set()
    for sig in _SCRIPTED:
        for rec in by_type.get(sig, []):
            for key in rec:
                if key.endswith(_SCRIPT_KEYS):
                    moved.update(ref.lower() for ref in _MOVE.findall('\n'.join(code_lines(get_str(rec, key)))))
    return moved - {''}


def mark_moved_creatures(by_type: dict) -> None:
    """Tag every creature that has no package and is moved by name in a script: it stays where it is put.

    See: docs/commentary/tes5_import_package.md#a-moved-creature-stays
    """
    moved = moved_refs(by_type)
    bases = {ref.get('NAME', '') for ref in by_type.get('ACRE', []) if get_str(ref, 'EditorID').lower() in moved}
    for creature in by_type.get('CREA', []):
        if creature.get('FormID', '') in bases and not authored_packages(creature):
            creature[MOVED_CREATURE] = '1'


def destinations_of_moved(by_type: dict) -> dict:
    """{package: the reference it goes to} for the actors a script moves by name.

    Only an actor that falls back to standing still counts: near its destination it lets go of its keep copy. A
    package an end block names is left out: the block runs only when the walk finishes.
    See: docs/commentary/tes5_import_package.md#a-moved-traveler-lets-go-on-arrival
    """
    moved = moved_refs(by_type)
    bases = {ref.get('NAME', '') for ref in by_type.get('ACHR', []) if get_str(ref, 'EditorID').lower() in moved}
    listed = [authored_packages(npc) for npc in by_type.get('NPC_', []) if npc.get('FormID', '') in bases]
    standing = {f for packs in listed if default_package_list(packs, 0) == stand_still_list() for f in packs}
    awaited = end_block_packages(by_type)
    return {get_formid(rec, 'FormID'): get_formid(rec, 'PLDT.Location') for rec in by_type.get('PACK', [])
            if get_formid(rec, 'FormID') in standing and get_int(rec, 'PLDT.Type', -1) == _NEAR_REFERENCE
            and get_str(rec, 'EditorID').lower() not in awaited}
