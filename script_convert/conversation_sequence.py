"""Fragment-body surgery for POLLED CONVERSATIONS.

A polled Oblivion conversation is a sequencer: each INFO is gated on an exact
counter and its result script steps that counter to hand off to the next line.
TES4's `Say` was SYNCHRONOUS, so the whole body ran in the frame the line
STARTED; Skyrim's is async. These helpers split such a body into the part that
must run at OnBegin, the part that stays gated at OnEnd, and the stage advances
that must survive a rejected turn.

See: docs/commentary/script_convert.md#sequenced-fragment-surgery
"""

import itertools
import operator
import re
import struct

from script_convert.constants import REMOTE_ADD_PREFIX, REMOTE_HOLD, REMOTE_RELEASE, safe_property_name
from script_convert.tes5.blocks import (
    Kind,
    classify,
    hoist_quest_start_above_writes,
    scan,
)

#: TES4 condition function index; its param2 is the script-local var index.
_GET_QUEST_VARIABLE = 79
#: TES4 GetStage / GetStageDone: a choice testing one makes the line's own SetStage of that quest run at Begin.
_STAGE_FUNCS = (58, 59)
#: Prefix of a `tested` entry that stands for a quest's stage rather than a variable.
_STAGE_KEY = 'stage:'
#: TES4 GetGlobalValue, and the prefix of a `tested` entry that stands for a global.
_GET_GLOBAL_VALUE = 74
#: TES4 GetIsID.
_GET_IS_ID = 72
_GLOBAL_KEY = 'global:'
#: A literal write to a global.
_GLOBAL_WRITE_RE = re.compile(r'^\s*(\w+)\.SetValue\([-+]?[\d.]+\)\s*(;.*)?$')
#: CTDA compare operator (type byte >> 5): ==, !=, >, >=, <, <=.
_COMPARES = (operator.eq, operator.ne, operator.gt, operator.ge, operator.lt, operator.le)

#: Statement opening a SetStage call (or its TES4SetStage wrapper), which runs that fragment INLINE.
_SETSTAGE_RE = re.compile(r'^\s*\w[\w.]*\.(?:TES4)?SetStage\s*\(', re.IGNORECASE)

#: CTDA type bit: this condition is OR-ed with the next one.
_OR_FLAG = 0x01

#: A bare literal assignment, or a counter step on the counter ITSELF.
_STATE_WRITE_RE = re.compile(
    r'^\s*(?P<lhs>\w[\w.]*)\s*=\s*'
    r'(?:[-+]?[\d.]+|(?P<base>\w[\w.]*)\s*[-+]\s*[\d.]+)\s*(;.*)?$')

#: A top-level `TES4Polyfill.SetStage(<quest>, <literal>)` or TES4SetStage form, the advance that must survive.
_STAGE_ADVANCE_RE = re.compile(
    r'^(\s*)(?P<call>(?:TES4Polyfill\.SetStage\((?P<quest>[A-Za-z_]\w*), '
    r'|\w+\.TES4SetStage\((?P<wrapped>[A-Za-z_]\w*) as \w+, )(?P<stage>\d+)\))'
    r'\s*(?P<comment>;.*)?$', re.IGNORECASE)

#: A write to another script's variable with no call on its right-hand side, or that script's add call.
_REMOTE_WRITE_RE = re.compile(
    r'^(\s*)([A-Za-z_]\w*)\.(?:\w+\s*=(?!=)[^(;]*|' + REMOTE_ADD_PREFIX + r'\w+\([^()]*\))\s*(;.*)?$')

#: A literal write to a field whose name selects the next talker.
_HANDOFF_WRITE_RE = re.compile(
    r'^\s*\w[\w.]*\.(?:speaker|target)\s*=\s*'
    r'(?:-?[\d.]+|[A-Za-z_]\w*)\s*(;.*)?$', re.IGNORECASE)


def equality_gate(raw: str):
    """(quest_fid24, var_index, int_value) for a `GetQuestVariable == N` CTDA.

    None unless the condition is that function, compares for EQUALITY, and
    tests a whole number: a `>=`/`<` gate is not a sequencer.
    """
    try:
        d = bytes.fromhex(raw)
    except ValueError:
        return None
    if len(d) < 20 or struct.unpack_from('<H', d, 8)[0] != _GET_QUEST_VARIABLE:
        return None
    if (d[0] >> 5) != 0:
        return None
    comp = struct.unpack_from('<f', d, 4)[0]
    if comp != int(comp):
        return None
    return (struct.unpack_from('<I', d, 12)[0] & 0x00FFFFFF,
            struct.unpack_from('<I', d, 16)[0], int(comp))


def _or_run(rec: dict, i: int, first) -> list:
    """The counter values condition `i` allows: its own, plus each following one OR-ed onto the same variable."""
    values = [first[2]]
    while int(rec.get(f'Condition[{i}].Raw')[:2], 16) & _OR_FLAG:
        i += 1
        hit = equality_gate(rec.get(f'Condition[{i}].Raw') or '')
        if hit is None or hit[:2] != first[:2]:
            break
        values.append(hit[2])
    return values


def seq_counter_condition(rec: dict, script_vars: dict, names: dict):
    """(quest_edid, var_name, [int_value, ...]) for this INFO's counter gate, or None.

    `script_vars` maps quest fid -> {SLSD index: name} and `names` maps quest
    fid -> EditorID; a TES4 condition stores only the index. A line valid at
    several counts (`== 0 OR == 3`) yields each.
    """
    i = -1
    while True:
        i += 1
        raw = rec.get(f'Condition[{i}].Raw')
        if raw is None:
            return None
        hit = equality_gate(raw)
        if hit is None:
            continue
        name = script_vars.get(hit[0], {}).get(hit[1])
        quest = names.get(hit[0], '')
        if name and quest:
            return quest, name, _or_run(rec, i, hit)


def sequence_gate(rec: dict, script_vars: dict, names: dict) -> str:
    """`<quest>.<var> == <n>` guard for a polled-conversation INFO, else ''.

    Only meaningful when the body itself steps that counter; the caller checks.
    See: docs/commentary/script_convert.md#sequence-gate
    """
    var = seq_counter_condition(rec, script_vars, names)
    if not var:
        return ''
    quest, name, values = var
    counter = f'{safe_property_name(quest)}.{safe_property_name(name)}'
    return ' || '.join(f'{counter} == {value}' for value in values)


def _condition_test(raw: str, script_vars: dict, names: dict) -> str:
    """`<quest>.<var>` a GetQuestVariable CTDA reads, `stage:<quest>` a GetStage(Done) one reads, else ''."""
    try:
        d = bytes.fromhex(raw)
    except ValueError:
        return ''
    if len(d) < 20:
        return ''
    func = struct.unpack_from('<H', d, 8)[0]
    quest = struct.unpack_from('<I', d, 12)[0] & 0x00FFFFFF
    if not names.get(quest):
        return ''
    if func in _STAGE_FUNCS:
        return (_STAGE_KEY + safe_property_name(names[quest])).lower()
    name = script_vars.get(quest, {}).get(struct.unpack_from('<I', d, 16)[0])
    if func != _GET_QUEST_VARIABLE or not name:
        return ''
    return f'{safe_property_name(names[quest])}.{safe_property_name(name)}'


def _quest_var_tests(rec: dict, script_vars: dict, names: dict) -> set:
    """What the conditions of `rec` read: `<quest>.<var>` (Papyrus names) and `stage:<quest>` entries."""
    tested = set()
    i = 0
    while (raw := rec.get(f'Condition[{i}].Raw')) is not None:
        i += 1
        tested.add(_condition_test(raw, script_vars, names))
    return tested - {''}


def choice_tested_vars(infos: list, script_vars: dict, names: dict) -> dict:
    """INFO fid24 -> what the lines of the topics it offers test: its choices' variables and stages, its Add-Topics' variables.

    A choice or an added topic names a topic; what it tests is what any of that topic's INFOs test.
    See: docs/commentary/script_convert.md#choice-gate-writes-run-at-begin
    """
    tests = {}
    for rec in infos:
        if rec.get('ParentDIAL'):
            topic = int(rec['ParentDIAL'], 16) & 0xFFFFFF
            tests.setdefault(topic, set()).update(_quest_var_tests(rec, script_vars, names))
    out = {}
    for rec in infos:
        tested = _offered_tests(rec, 'Choice[', tests) | {
            k for k in _offered_tests(rec, 'AddTopic[', tests) if not k.startswith(_STAGE_KEY)}
        if tested:
            out[int(rec['FormID'], 16) & 0xFFFFFF] = tested
    return out


def _global_tests(rec: dict, names: dict) -> set:
    """`global:<name>` for each global the conditions of `rec` read."""
    tested, i = set(), 0
    while (raw := rec.get(f'Condition[{i}].Raw')) is not None:
        i += 1
        d = bytes.fromhex(raw)
        if len(d) >= 16 and struct.unpack_from('<H', d, 8)[0] == _GET_GLOBAL_VALUE:
            tested.add(_GLOBAL_KEY + names.get(struct.unpack_from('<I', d, 12)[0] & 0xFFFFFF, '').lower())
    return tested - {_GLOBAL_KEY}


def said_sequence_globals(by_type: dict, said: set) -> dict:
    """INFO fid24 -> the globals the OTHER lines of its topic test, for the topics scripts say (`said`, upper hex).

    See: docs/commentary/script_convert.md#a-said-lines-global-moves-at-begin
    """
    names = {int(r['FormID'], 16) & 0xFFFFFF: r.get('EditorID') or '' for r in by_type.get('GLOB', ())}
    topics = {}
    for rec in by_type.get('INFO', ()):
        if (rec.get('ParentDIAL') or '').upper() in said:
            topics.setdefault(rec['ParentDIAL'], []).append((int(rec['FormID'], 16) & 0xFFFFFF, _global_tests(rec, names)))
    return {fid: tests for lines in topics.values() for fid, _ in lines
            if (tests := set().union(*(own for other, own in lines if other != fid)))}


def _speakers(rec: dict) -> set:
    """The form ids the line's GetIsID conditions name."""
    raws = (bytes.fromhex(rec[k]) for k in rec if k.startswith('Condition[') and k.endswith('.Raw') and rec[k])
    return {struct.unpack_from('<I', d, 12)[0] for d in raws if len(d) >= 16 and struct.unpack_from('<H', d, 8)[0] == _GET_IS_ID}


def speaker_list_globals(by_type: dict) -> dict:
    """INFO fid24 -> the globals its speaker's lines test, for a line that offers no choices of its own: the list
    after it is the speaker's topics.

    See: docs/commentary/script_convert.md#choice-gate-writes-run-at-begin
    """
    names = {int(r['FormID'], 16) & 0xFFFFFF: r.get('EditorID') or '' for r in by_type.get('GLOB', ())}
    lines = [(rec, _speakers(rec)) for rec in by_type.get('INFO', ())]
    tests = {}
    for rec, speakers in lines:
        for speaker in speakers:
            tests.setdefault(speaker, set()).update(_global_tests(rec, names))
    out = {int(rec['FormID'], 16) & 0xFFFFFF: set().union(*(tests[s] for s in speakers)) for rec, speakers in lines
           if speakers and not any(k.startswith('Choice[') and rec[k] for k in rec)}
    return {fid: tested for fid, tested in out.items() if tested}


def begin_tests(by_type: dict, script_vars: dict, names: dict, said: set | None) -> dict:
    """INFO fid24 -> every variable, stage and global whose write by that line runs as the line begins.

    `said`: the topics scripts say; None for a Fallout source, whose lines name their own Begin and End scripts.
    """
    out = choice_tested_vars(by_type.get('INFO', []), script_vars, names)
    if said is None:
        return out
    for found in (said_sequence_globals(by_type, said), speaker_list_globals(by_type)):
        for fid, tests in found.items():
            out[fid] = out.get(fid, set()) | tests
    return out


def _offered_tests(rec: dict, prefix: str, tests: dict) -> set:
    """What the lines of the topics `rec` names under `prefix` (`Choice[` / `AddTopic[`) test."""
    return set().union(*(tests.get(int(rec[k], 16) & 0xFFFFFF, set()) for k in rec if k.startswith(prefix) and rec[k]))


def _written_name(line: str, tested) -> str:
    """The lower-case name `line` writes among `tested` (a variable, a global, or a quest whose stage it sets), else ''."""
    stage = _STAGE_ADVANCE_RE.match(line)
    if stage:
        quest = (stage.group('quest') or stage.group('wrapped')).lower()
        return quest if _STAGE_KEY + quest in tested else ''
    written = _GLOBAL_WRITE_RE.match(line)
    if written:
        return written[1].lower() if _GLOBAL_KEY + written[1].lower() in tested else ''
    found = _STATE_WRITE_RE.match(line)
    hit = found.group('lhs') if found and found.group('base') is None and found.group('lhs') in tested else None
    hit = hit or next((var for var in tested if _step_delta(line, var) is not None), None)
    return hit.split('.')[-1].lower() if hit else ''


def _movable(line: str, top: str, tested, before: str) -> bool:
    """Whether a top-level `line` writes a `tested` name that no line `before` it mentions."""
    if re.match(r'\s*', line).group() != top:
        return False
    name = _written_name(line, tested)
    return bool(name) and name not in before


def split_choice_writes(lines: list, tested) -> tuple:
    """(writes, rest): `lines` split by whether a top-level line writes a `tested` variable.

    A write moves only when nothing before it in the body reads the variable or returns; a stage set
    only when every line before it moved too (its stage result may read what they write).
    See: docs/commentary/script_convert.md#choice-gate-writes-run-at-begin
    """
    top = re.match(r'\s*', lines[0]).group() if lines else ''
    early, rest = [], []
    for i, line in enumerate(lines):
        before = '\n'.join(lines[:i]).lower()
        moves = 'return' not in before and _movable(line, top, tested, before)
        moves = moves and not (rest and _STAGE_ADVANCE_RE.match(line))
        (early if moves else rest).append(line)
    return early, rest


def _written_value(line: str, key: str):
    """The literal `line` writes to `key` (`stage:<quest>` or `<quest>.<var>`), else None."""
    stage = _STAGE_ADVANCE_RE.match(line)
    if stage:
        quest = (stage.group('quest') or stage.group('wrapped')).lower()
        return float(stage.group('stage')) if key == _STAGE_KEY + quest else None
    found = _STATE_WRITE_RE.match(line)
    if not found or found.group('base') is not None or found.group('lhs').lower() != key.lower():
        return None
    return float(line.split('=', 1)[1].split(';')[0])


def _closes(raw: str, value: float) -> bool:
    """Whether writing `value` makes condition `raw` false (GetStageDone: `value` is the stage set)."""
    d = bytes.fromhex(raw)
    if struct.unpack_from('<H', d, 8)[0] == _STAGE_FUNCS[1]:
        value = float(value == struct.unpack_from('<I', d, 16)[0])
    return not _COMPARES[d[0] >> 5](value, struct.unpack_from('<f', d, 4)[0])


def _closed_gates(rec: dict, begun: list, script_vars: dict, names: dict) -> set:
    """What the line tests that one of its Begin writes makes false."""
    closed = set()
    i = 0
    while (raw := rec.get(f'Condition[{i}].Raw')) is not None:
        i += 1
        key = _condition_test(raw, script_vars, names)
        values = [v for v in (_written_value(line, key) for line in begun) if v is not None] if key else []
        if any(_closes(raw, v) for v in values):
            closed.add(key)
    return closed


def order_writes(begun: list, body: list, tested, rec: dict, script_vars: dict, names: dict) -> tuple:
    """(Begin lines, End lines) of a line's fragment: writes its choices test run at Begin; a Begin write that
    makes the line's own conditions false waits for its End when it offers choices.

    See: docs/commentary/script_convert.md#own-gate-writes-wait-for-the-end
    """
    offers = any(k.startswith('Choice[') and rec[k] for k in rec)
    own = _closed_gates(rec, begun, script_vars, names) - set(tested) if offers else set()
    late, begun = split_choice_writes(begun, own)
    early, body = split_choice_writes(late + body, tested)
    return begun + early, body


def _is_state_write(line: str) -> bool:
    """A bare literal assignment, or a counter step `x = x + n` on ITSELF."""
    m = _STATE_WRITE_RE.match(line)
    if not m:
        return False
    base = m.group('base')
    return base is None or base.lower() == m.group('lhs').lower()


def split_counter_step(lines: list, seq_gate: str) -> tuple:
    """Split off the `<counter> = <counter> + n` step the gate tests.

    Returns (counter_lines, rest) preserving order; ([], lines) when the body
    has no such step, meaning this INFO is not a sequencer.
    See: docs/commentary/script_convert.md#sequenced-fragment-surgery
    """
    m = re.match(r'\s*(\S+)\s*==', seq_gate or '')
    if not m:
        return [], list(lines)
    counter = m.group(1)
    idx = next((i for i, ln in enumerate(lines)
                if _step_delta(ln, counter) is not None), None)
    if idx is None:
        return [], list(lines)
    return [lines[idx]], lines[:idx] + lines[idx + 1:]


def _step_delta(line: str, counter: str):
    """How far `line` steps `counter` (`c = c + n`, or its owner's TES4Add_ call), else None."""
    owner, _, var = counter.rpartition('.')
    name = re.escape(counter)
    plain = re.match(rf'^\s*{name}\s*=\s*{name}\s*([-+])\s*([\d.]+)\s*(;.*)?$',
                     line, re.IGNORECASE)
    call = plain or re.match(
        rf'^\s*{re.escape(owner)}\.{REMOTE_ADD_PREFIX}{re.escape(var)}'
        r'\(\s*(0\s*-)?\s*([\d.]+)\s*\)\s*(;.*)?$', line, re.IGNORECASE)
    if not call:
        return None
    sign = -1.0 if (call.group(1) or '+').strip().endswith('-') else 1.0
    return sign * float(call.group(2))


def _held_owner(line: str, holds):
    """(indent, owner) of a plain write to a holding script, else None."""
    found = _REMOTE_WRITE_RE.match(line)
    return found.group(1, 2) if found and holds(found.group(2)) else None


def hold_runs(lines: list, holds) -> list:
    """`lines` with each run of two or more plain writes to one holding script between its hold and release.

    `holds(owner)` says whether the owner carries the pair. Two scripts'
    runs then cannot interleave; a single write needs no hold.
    See: docs/commentary/script_convert.md#remote-write-runs
    """
    out = []
    for key, group in itertools.groupby(lines, lambda line: _held_owner(line, holds)):
        run = list(group)
        if key and len(run) > 1:
            run = [f'{key[0]}{key[1]}.{REMOTE_HOLD}()', *run, f'{key[0]}{key[1]}.{REMOTE_RELEASE}()']
        out += run
    return out


def split_turn_handoff(counter_step, gated_rest):
    """Split the turn handoff out of an End-fragment body.

    Returns (handoff, remainder): the counter step plus any speaker/target
    literal writes, and everything else in original order.
    See: docs/commentary/script_convert.md#turn-handoff
    """
    handoff = list(counter_step)
    rest = []
    for line in gated_rest:
        if _HANDOFF_WRITE_RE.match(line):
            handoff.append(line)
        else:
            rest.append(line)
    return handoff, rest


def stepped_gate(seq_gate, counter_step):
    """The sequence gate rewritten for AFTER the counter step has applied.

    See: docs/commentary/script_convert.md#stepped-gate
    """
    parts = [re.match(r'\s*(\S+)(\s*==\s*)(-?[\d.]+)\s*$', part) for part in (seq_gate or '').split(' || ')]
    if not all(parts) or not counter_step:
        return seq_gate
    delta = _step_delta(counter_step[0], parts[0].group(1))
    if delta is None:
        return seq_gate
    return ' || '.join(m.group(1) + m.group(2) + '%g' % (float(m.group(3)) + delta) for m in parts)


def split_stage_advances(body: list) -> tuple:
    """Split a sequenced fragment body into (gated writes, stage advances).

    Advances are re-emitted behind a `!GetStageDone(N)` guard so they
    survive a rejected turn. Only TOP-LEVEL advances are lifted; `scan` is fed
    a synthetic header so `not stack` means the top level of the body.
    See: docs/commentary/script_convert.md#stage-advances-survive
    """
    gated, advances = [], []
    for ln in scan(['Function _()'] + list(body)):
        if ln.kind is Kind.HEADER:
            continue
        m = _STAGE_ADVANCE_RE.match(ln.text) if not ln.stack else None
        if not m:
            gated.append(ln.text)
            continue
        indent, comment = m.group(1), m.group('comment')
        quest = m.group('quest') or m.group('wrapped')
        advances.append(f'{indent}If !{quest}.GetStageDone({m.group("stage")})'
                        '  ; advance survives a rejected turn')
        advances.append(f'{indent}  {m.group("call")}'
                        + (f'  {comment}' if comment else ''))
        advances.append(f'{indent}EndIf')
    return gated, advances


def state_writes_before_setstage(lines: list) -> list:
    """Move plain state assignments ahead of the first SetStage call.

    Only literal assignments, and only from a FLAT tail: `classify` is the
    shared barrier for a nested block that may depend on what the stage did.
    The result is re-fixed so no `Start()` sits below a write to its own quest.
    See: docs/commentary/script_convert.md#writes-before-setstage
    """
    first = next((i for i, ln in enumerate(lines) if _SETSTAGE_RE.match(ln)),
                 None)
    if first is None:
        return lines
    tail = lines[first + 1:]
    if any(classify(ln) is not Kind.OTHER for ln in tail):
        return lines
    hoist = [ln for ln in tail if _is_state_write(ln)]
    if not hoist:
        return lines
    rest = [ln for ln in tail if not _is_state_write(ln)]
    out = lines[:first] + hoist + [lines[first]] + rest
    return hoist_quest_start_above_writes(out)
