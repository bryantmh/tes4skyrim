"""Persistent outdoor refs that stand where they are placed for the whole game, and so cut the navmesh.

TES4 parents every persistent outdoor ref to its worldspace's persistent cell, never to the grid cell it
stands in.  Those a script hides for good, shows later, moves or animates are left out: the mesh is baked once.

See: docs/commentary/tes5_import_navmesh.md#persistent-refs-cut-nothing
"""

import re
from collections import defaultdict

from .equivalents import TES4_MARKER_FORMID_TO_SKYRIM
from .master_export import values_of
from .obstacles import code_lines, toggles_own_paths
from .text_reader import get_formid, get_int, get_str

#: RecordFlags bit of a ref that starts disabled.
_STARTS_DISABLED = 0x800

#: XESP.Flags bit: the ref is enabled while its parent is disabled.
_OPPOSITE = 1

_VERB_RE = re.compile(
    r'(?:"?(\w+)"?[ \t]*(?:\.|->)[ \t]*)?\b(disable|enable|moveto|movetomarker|setpos|setangle|playgroup)\b',
    re.IGNORECASE)

_MOVES = frozenset({'moveto', 'movetomarker', 'setpos', 'setangle', 'playgroup'})

_REF_SIGS = ('REFR', 'ACHR', 'ACRE')


def _records(by_type, master_export, *sigs):
    """The masters' records of `sigs`, then this plugin's, so a dict built in order keeps the override."""
    return values_of(master_export, *sigs) + [r for sig in sigs for r in by_type.get(sig, [])]


def _script_texts(by_type, master_export):
    """Every script source and result script."""
    for rec in _records(by_type, master_export, 'SCPT', 'QUST', 'INFO'):
        for key, text in rec.items():
            if key == 'SCTX' or key.endswith('ResultScript'):
                yield text


def _named_verbs(by_type, master_export):
    """{ref EditorID, lower: verbs scripts call on it by name}."""
    out = defaultdict(set)
    for text in _script_texts(by_type, master_export):
        for line in code_lines(text):
            for m in _VERB_RE.finditer(line):
                if m.group(1):
                    out[m.group(1).lower()].add(m.group(2).lower())
    return out


def _moving_scripts(by_type, master_export):
    """FormIDs of the SCPTs that move or animate their own object, or open and close its paths."""
    out = set()
    for rec in _records(by_type, master_export, 'SCPT'):
        text = get_str(rec, 'SCTX')
        own = {m.group(2).lower() for line in code_lines(text) for m in _VERB_RE.finditer(line) if not m.group(1)}
        if own & _MOVES or toggles_own_paths(text):
            out.add(get_formid(rec, 'FormID'))
    return out


class StandingRefs:
    """Answers whether a ref is there, unmoved, from the start of the game to its end."""

    def __init__(self, by_type, master_export):
        """Index the script verbs, the moving bases and every ref by FormID."""
        self.verbs = _named_verbs(by_type, master_export)
        scripts = _moving_scripts(by_type, master_export)
        self.moving = {get_formid(r, 'FormID') for r in _records(by_type, master_export, 'ACTI', 'CONT', 'FURN')
                       if get_formid(r, 'SCRI') in scripts}
        self.refs = {get_formid(r, 'FormID'): r for r in _records(by_type, master_export, *_REF_SIGS)}

    def _shown(self, rec, seen=()):
        """(enabled at the start, enabled once its scripts are done), its enable parent's state included."""
        start = not get_int(rec, 'RecordFlags') & _STARTS_DISABLED
        verbs = self.verbs.get(get_str(rec, 'EditorID').lower(), set()) & {'enable', 'disable'}
        end = start if len(verbs) != 1 else verbs == {'enable'}
        fid = get_formid(rec, 'FormID')
        parent = self.refs.get(get_formid(rec, 'XESP.Reference'))
        if parent is None or fid in seen:
            return start, end
        up = self._shown(parent, (*seen, fid))
        if get_int(rec, 'XESP.Flags') & _OPPOSITE:
            up = (not up[0], not up[1])
        return start and up[0], end and up[1]

    def __call__(self, rec):
        """True when `rec` stands where it is placed for the whole game and is no invisible marker."""
        return (int(get_str(rec, 'NAME', '0'), 16) not in TES4_MARKER_FORMID_TO_SKYRIM
                and get_formid(rec, 'NAME') not in self.moving
                and not self.verbs.get(get_str(rec, 'EditorID').lower(), set()) & _MOVES
                and all(self._shown(rec)))

