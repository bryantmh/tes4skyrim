"""SCRO tables -> converter property refs, and stale-name recovery.

A TES4 script's SCRO table is the set of forms the COMPILED script binds;
the source text can spell them under names no record carries any more.
`preload_scro_refs` registers every SCRO as a typed property before a body
converts, and `resolve_scro_aliases` maps an unresolvable body name onto the
SCRO the compiled statement on its line reads (`bytecode_aliases`), else onto
the one SCRO the body never spells.

See: docs/commentary/script_convert.md#scro-table-outranks-script-text
See: docs/commentary/script_convert.md#bytecode-names-stale-script-text
"""

import re
import struct

from script_convert.command_rows import KNOWN_COMMANDS
from script_convert.constants import record_type_to_papyrus, safe_property_name
from script_convert.cross_ref import CrossRefGraph
from script_convert.resolve_name import script_type_binds

#: PlayerRef 0x14 and the player base NPC_ 0x07: both are the `player` keyword, never a bound property.
_PLAYER_FORMIDS = frozenset({'00000014', '00000007'})

#: A name, optionally dotted; an EditorID may start with digits (Nehrim's `1Feuerball`), a number may not.
_NAME = re.compile(r'(?<![\w.])[0-9]*[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)?')

#: A form operand in compiled script data: `r` and the 1-based ref-list slot it reads.
_SLOT_READ = re.compile(rb'r(..)', re.S)

#: Ends a script line the export added, which no compiled statement stands for.
ADDED_MARK = ';TES4 left hand'

#: The opcode prefixing a `ref.Command` statement; the ref's slot follows it.
_REF_CALL = 0x1C

#: Bytes of counts (never slot reads) before the operands: begin's type+length, if/elseif's jump+length, else's jump.
_HEADER_BYTES = {0x10: 6, 0x16: 4, 0x17: 2, 0x18: 4}

#: A local declaration, which compiles to no statement; its name is group 1.
_DECLARATION = re.compile(r'^(?:short|long|float|int|ref|reference)\s+([A-Za-z_]\w*)', re.I)

_SCRO_WALK_SKIP_KEYWORDS = frozenset({
    'begin', 'end', 'if', 'elseif', 'else', 'endif', 'while', 'loop',
    'endwhile', 'return', 'set', 'to', 'short', 'long', 'float', 'ref',
    'int', 'string_var', 'array_var', 'scn', 'scriptname', 'let', 'eval',
    'foreach', 'break', 'continue',
})


def _scro_body_tokens(body: str) -> list:
    """Return the candidate form-reference names in a TES4 script body.

    A dotted `NDLathonREF.disable` contributes only its RECEIVER, which is the
    part that names a form.  Comments are stripped, quotes around a name are
    dropped but the name kept, numeric literals never match, and command names
    are skipped (a command is not a form).  The result is a superset: locals and
    unknown OBSE commands survive, which resolve_scro_aliases handles by
    construction.
    """
    lines = []
    for raw in body.replace('\r\n', '\n').replace('\r', '\n').split('\n'):
        lines.append(raw.split(';', 1)[0])
    text = re.sub(r'"([^"]*)"', r' \1 ', '\n'.join(lines))
    out = []
    for m in _NAME.finditer(text):
        head = m.group(0).split('.', 1)[0]
        low = head.lower()
        if low in _SCRO_WALK_SKIP_KEYWORDS or low in KNOWN_COMMANDS:
            continue
        out.append(head)
    return out


def resolve_scro_aliases(body: str, scros: list, xref: CrossRefGraph, compiled=None) -> dict:
    """Map a name in `body` that resolves to NO record onto its SCRO EditorID.

    With the record's bytecode (`compiled_slots`), each name maps onto the slot its own statement reads. Without
    it, or when that pairs nothing, the binding is a set difference, made only when exactly one SCRO is unspelled
    by the body and exactly one body name resolves to nothing; a SCRO this export cannot name makes nothing
    certain, and the player is a keyword, never an unspelled SCRO.
    See: docs/commentary/script_convert.md#scro-table-outranks-script-text
    """
    paired = bytecode_aliases(body, compiled, xref) if compiled else {}
    if paired or not scros:
        return paired
    tokens = _scro_body_tokens(body)
    if not tokens:
        return {}
    spelled = {t.lower() for t in tokens}

    unspelled = []
    for fid in scros:
        if fid in _PLAYER_FORMIDS:
            continue
        edid = xref.formid_to_edid.get(fid)
        if not edid:
            return {}
        if edid.lower() not in spelled:
            unspelled.append(edid)
    if len(unspelled) != 1:
        return {}

    unresolved = []
    for tok in dict.fromkeys(tokens):
        low = tok.lower()
        if low in ('player', 'playerref'):
            continue
        if xref.edid_to_formid.get(low):
            continue
        unresolved.append(tok)
    if len(unresolved) != 1:
        return {}
    return {unresolved[0].lower(): unspelled[0]}


def compiled_slots(rec: dict, prefix: str = ''):
    """(SCDA bytes, [FormID, or None for a local variable, per ref-list slot from 1]); None without exported SCDA."""
    scda = rec.get(f'{prefix}SCDA')
    if not scda:
        return None
    forms = iter(scro_list(rec, prefix))
    local = set()
    while (slot := rec.get(f'{prefix}SCRV[{len(local)}]')) is not None:
        local.add(int(slot))
    count = len(scro_list(rec, prefix)) + len(local)
    return bytes.fromhex(scda), [None if n in local else next(forms, None) for n in range(1, count + 1)]


def _statements(scda: bytes) -> list:
    """Each compiled statement's data; a `ref.Command` statement's starts with its ref's slot read."""
    out, pos = [], 0
    while pos + 4 <= len(scda):
        op, size = struct.unpack_from('<HH', scda, pos)
        head = b''
        if op == _REF_CALL and pos + 8 <= len(scda):
            head = b'r' + scda[pos + 2:pos + 4]
            pos += 4
            op, size = struct.unpack_from('<HH', scda, pos)
        out.append(head + scda[pos + 4 + _HEADER_BYTES.get(op, 0):pos + 4 + size])
        pos += 4 + size
    return out


def _code_lines(body: str) -> tuple:
    """(lines that compile to a statement, the names the body declares as locals)."""
    lines, local = [], set()
    for raw in body.splitlines():
        code = '' if raw.endswith(ADDED_MARK) else raw.split(';', 1)[0].strip()
        declared = _DECLARATION.match(code)
        if declared:
            local.add(declared.group(1).lower())
        elif code:
            lines.append(code)
    return lines, local


def _line_pairs(line: str, data: bytes, slots: list, xref: CrossRefGraph, local: set) -> list:
    """[(stale name, FormID)] for one line: its unresolved names and the forms its statement reads that its
    resolved names do not, paired in order when the two counts agree; [] otherwise."""
    spelled, stale = set(_PLAYER_FORMIDS), []
    tokens = _scro_body_tokens(line)
    for tok in tokens[line.lower().startswith('begin'):]:
        low = tok.lower()
        fid = xref.edid_to_formid.get(low)
        if fid:
            spelled.add(fid)
        elif low not in local and low not in ('player', 'playerref'):
            stale.append(low)
    reads = (int.from_bytes(m.group(1), 'little') for m in _SLOT_READ.finditer(data))
    unread = [slots[n - 1] for n in reads if 0 < n <= len(slots) and slots[n - 1] not in spelled | {None}]
    return list(zip(stale, unread)) if len(stale) == len(unread) else []


def bytecode_aliases(body: str, compiled: tuple, xref: CrossRefGraph) -> dict:
    """{stale name: EditorID} read from the bytecode: each code line pairs with its compiled statement.

    Bails when line and statement counts differ; a name pairing two ways, or with a form this export cannot
    name, is left out.
    See: docs/commentary/script_convert.md#bytecode-names-stale-script-text
    """
    scda, slots = compiled
    lines, local = _code_lines(body)
    statements = _statements(scda)
    if len(lines) != len(statements):
        return {}
    found, refused = {}, set()
    for line, data in zip(lines, statements):
        for name, fid in _line_pairs(line, data, slots, xref, local):
            edid = xref.formid_to_edid.get(fid)
            if not edid or found.setdefault(name, edid) != edid:
                refused.add(name)
    return {name: edid for name, edid in found.items() if name not in refused}


def scro_list(rec: dict, prefix: str = '') -> list:
    """Return a record's SCRO FormIDs in table order (optionally a stage log's)."""
    out = []
    i = 0
    while True:
        fid = rec.get(f'{prefix}SCRO[{i}]')
        if fid is None:
            break
        out.append(fid)
        i += 1
    return out


def preload_scro_refs(conv, rec: dict, xref: CrossRefGraph) -> None:
    """Pre-populate converter property_refs from SCRO entries in a record."""
    for fid in scro_list(rec):
        add_scro_ref(conv, fid, xref)


def preload_stage_scro_refs(conv, rec: dict, xref: CrossRefGraph,
                            stage_arr_idx: int, log_arr_idx: int) -> None:
    """Pre-populate converter property_refs from per-stage/log SCRO entries."""
    for fid in scro_list(rec, f'Stage[{stage_arr_idx}].Log[{log_arr_idx}].'):
        add_scro_ref(conv, fid, xref)


def add_scro_ref(conv, fid: str, xref: CrossRefGraph) -> None:
    """Add a single SCRO FormID as a property ref on the converter.

    A QUST stays the generic `Quest` (the body promotes it on dot access);
    other records take their attached script's type where that class can
    bind the record.  A property already typed more specifically than
    `Quest`, or typed `ActorBase`, is kept.
    See: docs/commentary/script_convert.md#property-type-merge
    See: docs/commentary/script_convert.md#script-type-property-binding
    """
    if fid in _PLAYER_FORMIDS:
        return
    edid = xref.formid_to_edid.get(fid)
    if not edid:
        return
    rtype = xref.record_type.get(fid, '')
    ptype = record_type_to_papyrus(rtype)
    if rtype != 'QUST':
        script_type = xref.get_record_script_type(edid)
        if script_type and script_type_binds(xref, ptype, fid):
            ptype = script_type
    key = safe_property_name(edid)
    cur = conv.sc.property_refs.get(key, '')
    if cur == 'ActorBase' or (cur and cur != 'Quest' and ptype == 'Quest'):
        return
    conv.sc.property_refs[key] = ptype
