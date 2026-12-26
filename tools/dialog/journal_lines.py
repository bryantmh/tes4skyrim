"""What a converted plugin's TES3 dialogue does to its journals: which lines a page opens, and what they write.

Library for `tools/generators/quest_target_kit.py`; reads the staged sidecars, each once.
See: docs/commentary/tes_runtime_quest_markers.md#authoring
"""

import operator
import os
import re
from pathlib import Path

from asset_convert.lod.sibling_lod import converted_plugin_files
from core.plugin_masters import get_masters_from_binary, masters_first
from tes5_import.dialogue.morrowind_sidecar import DIALOGUE_FILES, sidecar_dir
from tools.dialog.morrowind_quest_trace import records, unescape

#: TES3 condition comparisons, by their Comparison code.
_COMPARE = (operator.eq, operator.ne, operator.gt, operator.ge, operator.lt, operator.le)
#: A condition on a journal's index.
_JOURNAL_VARTYPE = 'J'
#: `Journal Q N` / `SetJournalIndex Q N` in a result script line, the id quoted or bare.
_WRITE = re.compile(r'\b(?:journal|setjournalindex)\b[, \t]+(?:"([^"]+)"|([\w\-]+))[, \t]+(\d+)',
                    re.IGNORECASE)


# ---------------------------------------------------------------------------
#  The load chain
# ---------------------------------------------------------------------------

class Plugin:
    """One converted plugin with TES3 dialogue: its name, sidecar folder and INFOs."""

    def __init__(self, name: str, side: str):
        """Read the sidecar's INFOs."""
        self.name, self.side = name, side
        self.infos = {rec.get('FormID'): rec for rec in records(os.path.join(side, DIALOGUE_FILES[1]))}


def load_chain(out_root: Path, plugin: str) -> list:
    """`plugin` and every plugin with TES3 dialogue it inherits, transitively, as `Plugin`, masters first."""
    sides, masters, todo = {}, {}, [plugin]
    files = converted_plugin_files(out_root)
    while todo:
        name = todo.pop()
        if name in sides or name not in files:
            continue
        side = sidecar_dir(str(files[name]), name)
        if os.path.isfile(os.path.join(side, DIALOGUE_FILES[1])):
            sides[name] = side
            masters[name] = get_masters_from_binary(str(files[name]))
            todo += masters[name]
    return [Plugin(name, sides[name]) for name in masters_first(list(sides), masters.get)]


# ---------------------------------------------------------------------------
#  One line
# ---------------------------------------------------------------------------

def journal_gates(rec: dict) -> dict:
    """`{lower journal id: [(comparison code, value)]}` from an INFO's journal conditions."""
    gates = {}
    for i in range(int(rec.get('ConditionCount', '0') or 0)):
        field = lambda key: rec.get(f'Condition[{i}].{key}', '')
        if field('VarType') == _JOURNAL_VARTYPE and field('Variable'):
            gates.setdefault(field('Variable').lower(), []).append(
                (int(field('Comparison') or 0), float(field('Value') or 0)))
    return gates


def journal_writes(script: str) -> dict:
    """`{lower journal id: {index}}` a result script writes, comments skipped."""
    out = {}
    for line in unescape(script or '').splitlines():
        for quoted, bare, index in _WRITE.findall(line.split(';', 1)[0]):
            out.setdefault((quoted or bare).lower(), set()).add(int(index))
    return out


def holds(tests: list, value: int) -> bool:
    """Whether every journal test passes with the journal at `value`."""
    return all(_COMPARE[op](value, limit) for op, limit in tests)
