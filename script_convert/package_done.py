"""Papyrus events for converted `begin OnPackageDone` blocks.

See: docs/commentary/script_convert.md#onpackagedone-repeats-while-the-package-stays
"""

from .blocks import block_filter_guard
from .tes4.nodes import Blank, Comment, If

#: TES4 PKDT.Type codes whose procedure completes again at once when re-picked at its goal: Escort, Travel.
RECOMPLETING_TYPES = (2, 6)

#: Seconds between two repeats; Oblivion repeated on every AI update.
REPEAT_SECONDS = 0.1


def repeats(conv, block) -> str:
    """The guard of a block that waits on a condition Oblivion re-tested while its finished package stayed picked.

    Only a body of condition tests can turn out differently on a repeat; else ''.

    See: docs/commentary/script_convert.md#onpackagedone-repeats-while-the-package-stays
    """
    xref = conv.xref
    if block.btype.lower() not in ('onpackagedone', 'onpackageend') or not xref:
        return ''
    fid = xref.edid_to_formid.get((block.filter or '').strip().lower(), '')
    if not fid or xref.pack_type.get(fid) not in RECOMPLETING_TYPES or fid in xref.once_per_day_packs:
        return ''
    stmts = [s for s in block.body if not isinstance(s, (Comment, Blank))]
    if not stmts or not all(isinstance(s, If) for s in stmts):
        return ''
    return block_filter_guard(conv, 'onpackagedone', block.filter) or ''


def package_done_events(opener: str, closer: str, body: list, guards: list, extends: str) -> list:
    """OnPackageEnd running the merged body, then again while the actor stays on a repeating package.

    One loop per script: an event for the package already repeating runs the body once, and a loop ends when
    another package takes it over (Skyrim can send OnPackageEnd for one package thousands of times).
    See: docs/commentary/script_convert.md#onpackagedone-repeats-while-the-package-stays
    """
    if not guards:
        return [opener] + body + [closer, '']
    actor = 'Self' if extends == 'Actor' else '(Self as Actor)'
    still = f'TES4_DoneLoop == akOldPackage && {actor}.GetCurrentPackage() == akOldPackage && !{actor}.IsDead()'
    return (['Package TES4_DoneLoop', '', opener, '  TES4_OnPackageDoneBody(akOldPackage)',
             f'  If TES4_DoneLoop != akOldPackage && ({" || ".join(guards)})',
             '    TES4_DoneLoop = akOldPackage',
             f'    While {still}',
             f'      Utility.Wait({REPEAT_SECONDS})',
             f'      If {still}',
             '        TES4_OnPackageDoneBody(akOldPackage)',
             '      EndIf',
             '    EndWhile',
             '    If TES4_DoneLoop == akOldPackage',
             '      TES4_DoneLoop = None',
             '    EndIf',
             '  EndIf', closer, '',
             'Function TES4_OnPackageDoneBody(Package akOldPackage)']
            + body + ['EndFunction', ''])
