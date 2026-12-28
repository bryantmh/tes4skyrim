"""A scripted `evp` on an actor that may run a package Skyrim holds against it.

See: docs/commentary/tes5_import_package.md#an-evp-ends-a-continue-if-pc-near-hold
"""
import re

from script_convert.symbols import owned_formlist

#: PKDT.Flags bits, the same in both games, that hold an actor to its package: Must Complete, Continue If PC Near.
HOLDS = 0x204
#: The Must Complete bit, the only hold a Fallout evp ends.
MUST_COMPLETE = 0x4
#: EditorID of the import's FormList of the packages an evp ends.
HELD_PACKAGES = 'TES4HeldPackages'
#: EditorID of the Fallout FormList of those that still hold while the player shares the actor's cell.
NEAR_HELD_PACKAGES = 'TES4NearHeldPackages'
#: A converted evp on the script's own actor or a named one; group `actor` is the expression.
_EVP = re.compile(r'^(?P<pad>\s*)(?P<actor>\((?P<cast>\w+) as Actor\)|(?P<name>\w+))\.EvaluatePackage\(\)(?P<note>\s*(;.*)?)$')


def _owners(conv, name: str) -> list:
    """FormIDs of the actors `name` can be: `Self` is every actor carrying the script."""
    if name.lower() == 'self':
        return conv.xref.script_owner_actors(conv.sc.edid)
    return [conv.xref.actor_formid(name)]


def _can_be_held(conv, name: str) -> bool:
    """Whether an actor `name` stands for lists a package with a flag this game's evp ends."""
    ends = MUST_COMPLETE if conv.fallout_source else HOLDS
    flags = conv.xref.holding_packs
    return any(flags.get(pack, 0) & ends for actor in _owners(conv, name) for pack in conv.xref.actor_packages.get(actor, ()))


def end_holds(conv, lines: list) -> list:
    """`lines` with each evp on an actor that can be held made `PickAgain`."""
    if not conv.xref:
        return lines
    names = (HELD_PACKAGES, NEAR_HELD_PACKAGES) if conv.fallout_source else (HELD_PACKAGES,)
    pick = 'PickAgainUnlessNear' if conv.fallout_source else 'PickAgain'
    out = list(lines)
    for i, line in enumerate(lines):
        evp = _EVP.match(line)
        if evp and _can_be_held(conv, evp['cast'] or evp['name']):
            actor = evp['actor'].strip('()')
            lists = ', '.join(owned_formlist(conv, name) for name in names)
            out[i] = f"{evp['pad']}TES4Polyfill.{pick}({actor}, {lists}){evp['note']}"
    return out
