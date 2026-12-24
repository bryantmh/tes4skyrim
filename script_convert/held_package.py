"""A scripted `evp` on an actor that may run a Continue If PC Near package.

See: docs/commentary/tes5_import_package.md#an-evp-ends-a-continue-if-pc-near-hold
"""
import re

from script_convert.symbols import owned_formlist

#: PKDT.Flags bit of TES4's Continue If PC Near.
CONTINUE_IF_PC_NEAR = 0x200
#: EditorID of the import's FormList of the packages written with that flag.
HELD_PACKAGES = 'TES4HeldPackages'
#: A converted evp on the script's own actor or a named one; group `actor` is the expression.
_EVP = re.compile(r'^(?P<pad>\s*)(?P<actor>\((?P<cast>\w+) as Actor\)|(?P<name>\w+))\.EvaluatePackage\(\)\s*$')


def _owners(conv, name: str) -> list:
    """FormIDs of the actors `name` can be: `Self` is every actor carrying the script."""
    if name.lower() == 'self':
        return conv.xref.script_owner_actors(conv.sc.edid)
    return [conv.xref.actor_formid(name)]


def _can_be_held(conv, name: str) -> bool:
    """Whether an actor `name` stands for lists a Continue If PC Near package."""
    held = conv.xref.near_packs
    return any(pack in held for actor in _owners(conv, name) for pack in conv.xref.actor_packages.get(actor, ()))


def end_holds(conv, lines: list) -> list:
    """`lines` with each evp on an actor that can be held made `PickAgain`; Fallout's evp keeps the hold."""
    if conv.fallout_source or not conv.xref:
        return lines
    out = list(lines)
    for i, line in enumerate(lines):
        evp = _EVP.match(line)
        if evp and _can_be_held(conv, evp['cast'] or evp['name']):
            actor = evp['actor'].strip('()')
            out[i] = f"{evp['pad']}TES4Polyfill.PickAgain({actor}, {owned_formlist(conv, HELD_PACKAGES)})"
    return out
