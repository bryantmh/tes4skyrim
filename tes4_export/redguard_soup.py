"""Redguard's compiled SOUP scripts as statement trees, one program per actor.

Ported from TamrielMerge's RgScript.cs, permission granted. RAHD has one 165-byte record per actor after an 8-byte
prefix: script name at 4, its RANM name (the one other scripts name it by) at 25, string count at 65, string table index at 73, script length at 77, the first script's
RASC offset at 81, main-thread entry at 85, location count and offset at 97/105, variable count and offset at
117/125. RAST/RASB hold the strings, RAVA the variables' starting values, RALC extra locations, RAAT 256 attribute
bytes per actor. Every value and statement starts with a type byte (Dillonn241's redguard-mod-manager layout).
See: docs/commentary/tes4_export_redguard.md#scripts
"""

import struct
from dataclasses import dataclass, field

#: RAHD's record size and prefix.
ACTOR_SIZE = 165
ACTOR_PREFIX = 8
#: Bytes of attributes per actor in RAAT.
ATTR_BYTES = 256
#: Script coordinates (RALC, moves, distances) are 256ths of a world unit.
SCRIPT_UNITS = 256.0
#: Statement kinds 0 task (the script waits), 1 multitask (runs alongside), 2 function.
TASK, MULTITASK, FUNCTION = 0, 1, 2
#: Formula operators ++ and --, which carry one more byte and end the formula.
INCREMENT, DECREMENT = 10, 11
#: Jump statement types: goto, end, gosub, task pause (each a u32 address).
JUMPS = {4: 'goto', 5: 'end', 17: 'gosub', 27: 'pause'}
#: Statement types that end a path: return, end of the interrupt thread.
ENDS = {18: 'return', 19: 'endint'}
#: Object kinds of an object task: this object, the player, the camera.
OBJECTS = {0: 'Me', 1: 'Player', 2: 'Camera'}


@dataclass(frozen=True)
class Num:
    """A number (or a 4-character RTX tag)."""
    v: int


@dataclass(frozen=True)
class Flag:
    """A global flag, SOUP386.DEF [flags] order."""
    index: int


@dataclass(frozen=True)
class Local:
    """One of the actor's own variables (RAVA)."""
    index: int


@dataclass(frozen=True)
class FnValue:
    """A function's value; `target` is another object's ('Me', 'Player', 'Camera', 'string:N'), None for its own."""
    function: int
    args: tuple
    target: str = None


@dataclass(frozen=True)
class Other:
    """Anything else (object references, strings, anchors), by a description."""
    what: str


@dataclass
class CallStmt:
    """A call: `kind` TASK, MULTITASK or FUNCTION; `target` as FnValue's."""
    address: int
    function: int
    args: tuple
    kind: int = FUNCTION
    target: str = None


@dataclass
class IfStmt:
    """if (lhs cmp rhs [and/or ...]) {body}; cmp 0 =, 1 !=, 2 <, 3 >, 4 <=, 5 >=; conj 1 and, 2 or, 0 last."""
    address: int
    conditions: list
    body: list


@dataclass
class AssignStmt:
    """target = values combined left to right: [(value, op)], op 1 +, 2 -, 3 *, 4 /, ... 10 ++, 11 --."""
    address: int
    target: object
    formula: list


@dataclass
class JumpStmt:
    """goto, end, gosub or pause to an address in the actor's script."""
    address: int
    kind: str
    to: int


@dataclass
class OtherStmt:
    """return, endint, or a statement with no effect here."""
    address: int
    what: str


@dataclass
class Call:
    """One call an actor's script makes: function id and its arguments, None where not a number."""
    actor: str
    function: int
    args: tuple


@dataclass
class Program:
    """An actor's statements (addresses relative to its script) and data."""
    actor: str
    body: list
    strings: list
    locals: list
    entry: int
    locations: list = field(default_factory=list)
    attributes: bytes = b''
    #: The name other scripts give this actor's object (RANM), '' when it has none.
    label: str = ''


def statements(body: list):
    """Every statement of `body`, those inside its ifs too."""
    for st in body:
        yield st
        if isinstance(st, IfStmt):
            yield from statements(st.body)


def tests_own(body: list, function: int) -> bool:
    """Whether an if in `body` tests `function` of the script's own actor."""
    for st in body:
        if isinstance(st, IfStmt) and (tests_own(st.body, function) or any(
                isinstance(v, FnValue) and v.function == function and v.target in (None, 'Me')
                for lhs, _, rhs, _ in st.conditions for v in (lhs, rhs))):
            return True
    return False


def old_table(fid: int) -> int:
    """The current id of a function compiled against SOUP386.DEF's older table (HIDEOUT.RGM's)."""
    for limit, shift in ((128, 0), (148, 1), (244, 2), (316, 3)):
        if fid < limit:
            return fid + shift
    return fid + 5


def load_programs(rgm: bytes, sections: dict) -> tuple:
    """({actor upper: Program}, [Call]) of a scene; read with the older table when its DEBUG program says so."""
    programs, calls = _load(rgm, sections, None)
    if any(c.actor.upper() == 'DEBUG' and c.function == 239 and len(c.args) == 1 for c in calls):
        programs, calls = _load(rgm, sections, old_table)
    return programs, calls


def _i32(rgm: bytes, at: int) -> int:
    """The little-endian i32 at `at`."""
    return struct.unpack_from('<i', rgm, at)[0]


def _load(rgm: bytes, sections: dict, table) -> tuple:
    """Walk every actor's script in RASC."""
    if 'RAHD' not in sections or 'RASC' not in sections:
        return {}, []
    rahd, rahd_len = sections['RAHD']
    rasc, rasc_len = sections['RASC']
    programs, calls, pos = {}, [], -1
    for i in range(_i32(rgm, rahd)):
        r = rahd + ACTOR_PREFIX + i * ACTOR_SIZE
        if r + ACTOR_SIZE > rahd + rahd_len:
            break
        name = rgm[r + 4:r + 13].split(b'\0')[0].decode('latin1').strip()
        length = _i32(rgm, r + 77)
        pos = _i32(rgm, r + 81) if pos < 0 else pos
        body = []
        if 0 < length and pos + length <= rasc_len:
            body = _Walker(rgm, (rasc + pos, rasc + pos + length), name, (calls, table)).run()
        programs.setdefault(name.upper(), _program(rgm, sections, (i, r, name), body))
        pos += max(0, length)
    return programs, calls


def _program(rgm: bytes, sections: dict, actor: tuple, body: list) -> Program:
    """An actor's Program from its RAHD record `actor` (index, offset, name) and walked `body`."""
    i, r, name = actor
    strings = _strings(rgm, sections, _i32(rgm, r + 65), _i32(rgm, r + 73))
    locals_ = _ints(rgm, sections.get('RAVA'), _i32(rgm, r + 125), min(max(_i32(rgm, r + 117), 0), 1024))
    raw = _ints(rgm, sections.get('RALC'), _i32(rgm, r + 105), 3 * min(max(_i32(rgm, r + 97), 0), 256))
    locations = [(raw[k] / SCRIPT_UNITS, raw[k + 1] / SCRIPT_UNITS, raw[k + 2] / SCRIPT_UNITS)
                 for k in range(0, len(raw), 3)]
    raat, raat_len = sections.get('RAAT', (0, 0))
    attributes = rgm[raat + i * ATTR_BYTES:raat + (i + 1) * ATTR_BYTES] if (i + 1) * ATTR_BYTES <= raat_len else b''
    ranm, ranm_len = sections.get('RANM', (0, 0))
    at = _i32(rgm, r + 25)
    label = rgm[ranm + at:rgm.find(b'\0', ranm + at)].decode('latin1') if 0 < at < ranm_len else ''
    return Program(name, body, strings, locals_, _i32(rgm, r + 85), locations, attributes, label)


def _strings(rgm: bytes, sections: dict, count: int, index: int) -> list:
    """An actor's script strings: RASB offsets into RAST's NUL-ended text."""
    if 'RASB' not in sections or 'RAST' not in sections:
        return []
    (rasb, rasb_len), (rast, rast_len) = sections['RASB'], sections['RAST']
    out = []
    for k in range(max(count, 0)):
        if index + k * 4 + 4 > rasb_len:
            break
        so = _i32(rgm, rasb + index + k * 4)
        if not 0 <= so < rast_len:
            out.append('')
            continue
        end = rgm.find(b'\0', rast + so, rast + rast_len)
        out.append(rgm[rast + so:end if end >= 0 else rast + rast_len].decode('latin1'))
    return out


def _ints(rgm: bytes, section, offset: int, count: int) -> list:
    """`count` i32 at `offset` into a section, 0 where the section is absent or ends first."""
    at, length = section or (0, 0)
    fit = max(0, min(count, (length - offset) // 4)) if offset >= 0 else 0
    return list(struct.unpack_from(f'<{fit}i', rgm, at + offset)) + [0] * (count - fit)


class _Walker:
    """Reads one actor's bytecode into statements, recording every call."""

    def __init__(self, b: bytes, span: tuple, actor: str, sink: tuple):
        """Walk `b` over `span` (start, end) for `actor`; calls go to sink's list, ids through sink's table."""
        self.b, (self.start, self.end), self.actor = b, span, actor
        self.calls, self.table = sink
        self.p = self.start

    def run(self) -> list:
        """The script's statements; a malformed tail ends the walk with what was read."""
        body = []
        try:
            self._block(self.end, body)
        except (IndexError, struct.error):
            pass
        return body

    def _u8(self) -> int:
        """The next byte."""
        if self.p >= self.end:
            raise IndexError
        self.p += 1
        return self.b[self.p - 1]

    def _num(self, fmt: str) -> int:
        """The next little-endian u16 ('<H') or i32 ('<i')."""
        v = struct.unpack_from(fmt, self.b, self.p)[0]
        self.p += struct.calcsize(fmt)
        return v

    def _block(self, last: int, into: list) -> None:
        """Statements up to `last` into `into`."""
        last = min(last, self.end)
        while self.p < last:
            into.append(self._statement())

    def _statement(self):
        """One statement."""
        at = self.p - self.start
        kind = self._u8()
        if kind in JUMPS:
            return JumpStmt(at, JUMPS[kind], self._num('<i'))
        if kind in ENDS:
            return OtherStmt(at, ENDS[kind])
        handler = {0: self._call_stmt, 1: self._call_stmt, 2: self._call_stmt, 3: self._if,
                   6: self._assign, 10: self._assign, 20: self._assign, 15: self._step, 16: self._step,
                   25: self._object_task, 26: self._object_task, 30: self._script_rv}.get(kind)
        if handler:
            return handler(at, kind)
        self._skip_operand(kind)
        return OtherStmt(at, f'op{kind}')

    def _call_stmt(self, at: int, kind: int) -> CallStmt:
        """A task, multitask or function call."""
        fid, args = self._task_call()
        return CallStmt(at, fid, args, kind)

    def _assign(self, at: int, kind: int) -> AssignStmt:
        """flag, local or object.reference = formula."""
        target = Flag(self._num('<H')) if kind == 6 else Local(self._u8()) if kind == 10 else self._object_ref()
        return AssignStmt(at, target, self._formula())

    def _step(self, at: int, kind: int) -> AssignStmt:
        """object.reference ++ or --."""
        return AssignStmt(at, self._object_ref(), [(Num(1), INCREMENT if kind == 15 else DECREMENT)])

    def _object_task(self, at: int, _kind: int):
        """object.task(...): a call on another object."""
        target = self._object_name()
        kind = self.b[self.p] if self.p < self.end else FUNCTION
        value = self._value('reference')
        if isinstance(value, FnValue):
            return CallStmt(at, value.function, value.args, kind if kind in (TASK, MULTITASK) else FUNCTION, target)
        return OtherStmt(at, 'object task')

    def _script_rv(self, at: int, _kind: int) -> IfStmt:
        """A byte and a jump, taken when the raised Flask of Lillandril caught a shot (IFLASK, its one use)."""
        self._u8()
        body = []
        self._block(self.p + 4, body)
        return IfStmt(at, [(Other('scriptrv'), 0, Num(1), 0)], body)

    def _if(self, at: int, _kind: int) -> IfStmt:
        """Conditions until a zero conjunction, then the block's end address and the block."""
        conditions = []
        while True:
            lhs = self._value('lhs')
            cmp = self._u8()
            rhs = self._value('rhs')
            conj = self._u8()
            conditions.append((lhs, cmp, rhs, conj))
            if conj == 0:
                break
        body = []
        self._block(self.start + self._num('<i'), body)
        return IfStmt(at, conditions, body)

    def _value(self, mode: str):
        """One value; `mode` is main, lhs, rhs, parameter, reference or formula."""
        kind = self._u8()
        if kind in (7, 22):
            return Num(self._num('<i'))
        if kind in (0, 1, 2):
            return FnValue(*self._task_call())
        if kind in (6, 10):
            value = Flag(self._num('<H')) if kind == 6 else Local(self._u8())
            self._value_tail(kind, mode)
            return value
        if kind in (15, 16, 20):
            return self._ref_value(kind, mode)
        if kind in (25, 26):
            return self._task_value(mode)
        return self._other_value(kind)

    def _task_value(self, mode: str):
        """object.task as a value."""
        target = self._object_name()
        if mode == 'main':
            value = self._value('reference')
            return FnValue(value.function, value.args, target) if isinstance(value, FnValue) else Other('object task')
        fid, args = self._task_call()
        return FnValue(fid, args, target)

    def _other_value(self, kind: int) -> Other:
        """A string index, anchor or jump operand, as a description."""
        if kind == 21:
            return Other(f'string{self._num("<i")}')
        if kind == 23:
            return Other(f'anchor{self._u8()}')
        self._skip_operand(kind)
        return Other(f'type{kind}')

    def _ref_value(self, kind: int, mode: str) -> Other:
        """object.reference as a value; an operator follows it on a comparison's left."""
        value = self._object_ref()
        if kind == 20 and mode == 'lhs':
            self._operator()
        return value

    def _skip_operand(self, kind: int) -> None:
        """A u32 operand of a jump, number or string; an anchor's byte; nothing for other types."""
        if kind in (4, 5, 17, 27, 7, 22, 21):
            self._num('<i')
        elif kind == 23:
            self._u8()

    def _value_tail(self, kind: int, mode: str) -> None:
        """What follows a flag or local: an operator in a comparison, padding as an argument."""
        if mode in ('lhs', 'rhs'):
            self._operator()
        elif mode == 'parameter':
            self.p += 2 if kind == 6 else 3

    def _task_call(self) -> tuple:
        """(function id, arguments) of a call, recorded as a Call."""
        fid = self._num('<H')
        count = self._u8() if fid else 0
        if self.table and fid:
            fid = self.table(fid)
        args = tuple(self._value('parameter') for _ in range(count))
        self.calls.append(Call(self.actor, fid, tuple(a.v if isinstance(a, Num) else None for a in args)))
        return fid, args

    def _object_ref(self) -> Other:
        """object.reference."""
        name = self._object_name()
        return Other(f'{name}.ref{self._num("<H") & 0xFF}')

    def _object_name(self) -> str:
        """An object: Me, Player, Camera (with a byte), a script string or object number (with a byte), or a kind."""
        kind = self._u8()
        if kind in OBJECTS:
            self._u8()
            return OBJECTS[kind]
        if kind == 4:
            return f'string:{self._u8()}'
        return f'obj{kind}:{self._u8()}' if kind == 10 else f'obj{kind}'

    def _formula(self) -> list:
        """Values joined by operators until one ends it."""
        parts = []
        while True:
            value = self._value('formula')
            op = self._u8()
            if op in (INCREMENT, DECREMENT):
                self._u8()
            parts.append((value, op))
            if op <= 0 or op >= INCREMENT:
                return parts

    def _operator(self) -> None:
        """A comparison's operator (++/-- carry a byte)."""
        if self._u8() in (INCREMENT, DECREMENT):
            self._u8()
