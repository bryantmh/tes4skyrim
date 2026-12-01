"""FO3/FNV quest-objective conditions, mirrored in globals Skyrim can test.

Skyrim's objective tests are script-only, so each objective state a FO3/FNV
condition tests gets a global (`TES4ObjDone_<quest>_<n>`, `TES4ObjShown_<quest>_<n>`).
The condition reads the global; every converted SetObjectiveCompleted /
SetObjectiveDisplayed of that objective also sets it. Only this plugin's own
quests are mirrored. The same `objective_mirrors` feeds both stages.

See: docs/commentary/tes5_import_conditions.md#fallout-objective-conditions
"""

import struct

from .owned_records import emit_global

#: FO3/FNV condition function -> the objective state it reads.
OBJECTIVE_FUNCS = {420: 'Done', 421: 'Shown'}

#: TES5 GetGlobalValue.
_GET_GLOBAL_VALUE = 74

#: FO3/FNV's 28-byte CTDA; a TES4 one is shorter.
_FALLOUT_CTDA_BYTES = 28

#: (quest FormID low 24, objective index, state) -> the mirror GLOB this import wrote.
OBJECTIVE_GLOBALS: dict = {}


def objective_ctda(type_byte: int, comp_raw: int, func_idx: int, quest: int, index: int) -> 'bytes | None':
    """A FO3/FNV objective test as `GetGlobalValue(mirror)` with the same comparison, or None."""
    fid = OBJECTIVE_GLOBALS.get((quest & 0xFFFFFF, index, OBJECTIVE_FUNCS.get(func_idx)))
    if not fid:
        return None
    return struct.pack('<B3xIHHIIIIi', type_byte, comp_raw, _GET_GLOBAL_VALUE, 0, fid, 0, 0, 0, -1)


def objective_global_name(quest_edid: str, index: int, state: str) -> str:
    """The mirror global's EditorID for one objective state."""
    return f'TES4Obj{state}_{quest_edid}_{index}'


def _tested(by_type: dict) -> set:
    """{(quest FormID low 24, objective index, state)} the FO3/FNV conditions test."""
    out = set()
    for sig in ('INFO', 'PACK', 'QUST'):
        for rec in by_type.get(sig, ()):
            for key, raw in rec.items():
                if 'Condition' not in key or not key.endswith('.Raw') or len(raw) < 2 * _FALLOUT_CTDA_BYTES:
                    continue
                data = bytes.fromhex(raw)
                state = OBJECTIVE_FUNCS.get(struct.unpack_from('<H', data, 8)[0])
                if state:
                    quest, index = struct.unpack_from('<II', data, 12)
                    out.add((quest & 0xFFFFFF, index, state))
    return out


def objective_mirrors(by_type: dict) -> dict:
    """{(quest EditorID lower, objective index): {state: global name}} for this plugin's own quests."""
    edids = {int(q['FormID'], 16) & 0xFFFFFF: q['EditorID'] for q in by_type.get('QUST', ())
             if q.get('FormID') and q.get('EditorID')}
    out = {}
    for quest, index, state in sorted(_tested(by_type)):
        if quest in edids:
            out.setdefault((edids[quest].lower(), index), {})[state] = (
                objective_global_name(edids[quest], index, state))
    return out


def create_objective_globals(writer, by_type: dict) -> None:
    """Write every mirror global (registered by name for script properties) and fill OBJECTIVE_GLOBALS."""
    OBJECTIVE_GLOBALS.clear()
    edid_to_fid = {q['EditorID'].lower(): int(q['FormID'], 16) & 0xFFFFFF for q in by_type.get('QUST', ())
                   if q.get('FormID') and q.get('EditorID')}
    for (quest, index), states in objective_mirrors(by_type).items():
        for state, name in states.items():
            OBJECTIVE_GLOBALS[(edid_to_fid[quest], index, state)] = emit_global(writer, name, 's')
    if OBJECTIVE_GLOBALS:
        print(f"  Objective globals: {len(OBJECTIVE_GLOBALS)} objective states FO3/FNV conditions test")
