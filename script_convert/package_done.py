"""Papyrus events for converted `begin OnPackageDone` blocks.

See: docs/commentary/script_convert.md#onpackagedone-repeats-while-the-package-stays
"""

import re

from .blocks import block_filter_guard
from .tes4.nodes import Blank, Comment, If

#: TES4 PKDT.Type codes whose procedure completes again at once when re-picked at its goal: Escort, Travel.
RECOMPLETING_TYPES = (2, 6)

#: Seconds between two repeats; Oblivion repeated on every AI update.
REPEAT_SECONDS = 0.1

#: EditorID of the import's FormList of kept packages: each original, then its keep copy.
KEPT_PACKAGES = 'TES4KeptPackages'

#: TES4 blocks of the completion event.
END_BLOCKS = ('onpackagedone', 'onpackageend')

#: A converted MoveTo of the script's own actor; group 1 is its indent.
_OWN_MOVE = re.compile(r'^(\s*)TES4Polyfill\.MoveTo\(Self(?: as Actor)?(?=,)')


def repeats(conv, block) -> str:
    """The guard of a block that waits on a condition Oblivion re-tested while its finished package stayed picked.

    Only a body of condition tests can turn out differently on a repeat; else ''.

    See: docs/commentary/script_convert.md#onpackagedone-repeats-while-the-package-stays
    """
    xref = conv.xref
    if block.btype.lower() not in END_BLOCKS or not xref:
        return ''
    fid = xref.edid_to_formid.get((block.filter or '').strip().lower(), '')
    if not fid or xref.pack_type.get(fid) not in RECOMPLETING_TYPES or fid in xref.once_per_day_packs:
        return ''
    stmts = [s for s in block.body if not isinstance(s, (Comment, Blank))]
    if not stmts or not all(isinstance(s, If) for s in stmts):
        return ''
    return block_filter_guard(conv, 'onpackagedone', block.filter) or ''


def move_off_package(block, body: list, extends: str) -> list:
    """`body` with each move of the script's own actor made one the finished package cannot undo.

    See: docs/commentary/script_convert.md#an-end-block-drops-its-package-before-it-moves-the-actor
    """
    if block.btype.lower() not in END_BLOCKS:
        return body
    actor = 'Self' if extends == 'Actor' else 'Self as Actor'
    return [_OWN_MOVE.sub(rf'\g<1>TES4Polyfill.MoveOffPackage({actor}', line) for line in body]


def original_of_copy(conv, tree) -> list:
    """Lines that make a finished keep copy count as its original, when an end block names a package; else [].

    See: docs/commentary/script_convert.md#a-keep-copy-ends-as-its-original
    """
    if not any(b.btype.lower() in END_BLOCKS and (b.filter or '').strip() for b in (tree.blocks if tree else ())):
        return []
    conv.sc.property_refs[KEPT_PACKAGES] = 'FormList'
    return [f'  Int TES4_kept = {KEPT_PACKAGES}.Find(akOldPackage)',
            '  If TES4_kept > 0 && TES4_kept % 2 == 1',
            f'    akOldPackage = {KEPT_PACKAGES}.GetAt(TES4_kept - 1) as Package',
            '  EndIf']


def package_done_events(header: tuple, body: list, guards: list, extends: str, original: list) -> list:
    """OnPackageEnd running the merged body, then again while the actor stays on a repeating package.

    `original` is `original_of_copy`. One loop per script: an event for the package already repeating runs the
    body once, and a loop ends when another package takes it over (Skyrim can send OnPackageEnd for one package
    thousands of times).
    See: docs/commentary/script_convert.md#onpackagedone-repeats-while-the-package-stays
    """
    opener, closer = header
    if not guards:
        return [opener] + original + body + [closer, '']
    actor = 'Self' if extends == 'Actor' else '(Self as Actor)'
    still = f'TES4_DoneLoop == TES4_ran && {actor}.GetCurrentPackage() == TES4_ran && !{actor}.IsDead()'
    return (['Package TES4_DoneLoop', '', opener, '  Package TES4_ran = akOldPackage'] + original
            + ['  TES4_OnPackageDoneBody(akOldPackage)',
               f'  If TES4_DoneLoop != TES4_ran && ({" || ".join(guards)})',
               '    TES4_DoneLoop = TES4_ran',
               f'    While {still}',
               f'      Utility.Wait({REPEAT_SECONDS})',
               f'      If {still}',
               '        TES4_OnPackageDoneBody(akOldPackage)',
               '      EndIf',
               '    EndWhile',
               '    If TES4_DoneLoop == TES4_ran',
               '      TES4_DoneLoop = None',
               '    EndIf',
               '  EndIf', closer, '',
               'Function TES4_OnPackageDoneBody(Package akOldPackage)']
            + body + ['EndFunction', ''])
