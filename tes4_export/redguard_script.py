"""Redguard's compiled SOUP scripts as the calls they make, and its RTX text by tag.

Ported from TamrielMerge's RgScript.cs (the bytecode walk, kept to the calls) and RgRtx.cs (the text),
permission granted. RAHD has one 165-byte record per actor after an 8-byte prefix: script name at 4, string count
at 65, string table index at 73, script length at 77, first script's RASC offset at 81. RAST/RASB hold the strings.
See: docs/commentary/tes4_export_redguard.md#scripts
"""

import struct
from dataclasses import dataclass

#: RAHD's record size and prefix.
ACTOR_SIZE = 165
ACTOR_PREFIX = 8
#: Statement/value types whose operand is a u32 (an address, number or string index).
_WORD = (4, 5, 17, 27, 7, 22, 21)


@dataclass
class Call:
    """One call in an actor's script: function id (SOUP386.DEF order) and its arguments, None where not a number."""
    actor: str
    function: int
    args: tuple


def function_names(def_text: str) -> list:
    """SOUP function names by id (0 the null function), from SOUP386.DEF's [functions] section."""
    names, inside = ['NullFunction'], False
    for raw in def_text.splitlines():
        line = raw.strip()
        if line == '[functions]':
            inside = True
        elif line == '[refs]':
            break
        elif inside and line and not line.startswith(';') and len(line.split()) >= 2:
            names.append(line.split()[1])
    return names


def old_table(fid: int) -> int:
    """The current id of a function compiled against SOUP386.DEF's older table (HIDEOUT.RGM's)."""
    for limit, shift in ((128, 0), (148, 1), (244, 2), (316, 3)):
        if fid < limit:
            return fid + shift
    return fid + 5


def load_calls(rgm: bytes, sections: dict) -> tuple:
    """Every call of a scene's scripts; read with the older table when its DEBUG program says so."""
    calls = _load(rgm, sections, None)
    if any(c.actor.upper() == 'DEBUG' and c.function == 239 and len(c.args) == 1 for c in calls):
        calls = _load(rgm, sections, old_table)
    return calls


def _load(rgm: bytes, sections: dict, table) -> tuple:
    """Walk every actor's script in RASC, collecting its calls and strings."""
    if 'RAHD' not in sections or 'RASC' not in sections:
        return []
    (rahd, rahd_len), (rasc, rasc_len) = sections['RAHD'], sections['RASC']
    calls, pos = [], -1
    for i in range(struct.unpack_from('<i', rgm, rahd)[0]):
        r = rahd + ACTOR_PREFIX + i * ACTOR_SIZE
        if r + ACTOR_SIZE > rahd + rahd_len:
            break
        name = rgm[r + 4:r + 13].split(b'\0')[0].decode('latin1').strip()
        length = struct.unpack_from('<i', rgm, r + 77)[0]
        pos = struct.unpack_from('<i', rgm, r + 81)[0] if pos < 0 else pos
        if 0 < length and pos + length <= rasc_len:
            _Walker(rgm, (rasc + pos, rasc + pos + length), name, (calls, table)).run()
        pos += max(0, length)
    return calls


class _Walker:
    """Reads one actor's bytecode as RgScript's Walker does, keeping only the calls."""

    def __init__(self, b: bytes, span: tuple, actor: str, sink: tuple):
        """Walk `b` over `span` (start, end) for `actor`; calls go to sink's list, ids through sink's table."""
        self.b, (self.start, self.end), self.actor = b, span, actor
        self.calls, self.table = sink
        self.p = self.start

    def run(self) -> None:
        """Walk the whole script; a malformed tail ends the walk."""
        try:
            self._block(self.end)
        except (IndexError, struct.error):
            pass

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

    def _block(self, last: int) -> None:
        """Statements up to `last`."""
        last = min(last, self.end)
        while self.p < last:
            self._statement(self._u8())

    def _statement(self, kind: int) -> None:
        """One statement of type `kind`."""
        if kind in _WORD:
            self._num('<i')
            return
        handler = {0: self._task_call, 1: self._task_call, 2: self._task_call, 3: self._if,
                   6: self._assign_flag, 10: self._assign_local, 15: self._object_ref, 16: self._object_ref,
                   20: self._assign_ref, 25: self._object_task, 26: self._object_task,
                   30: self._script_rv, 23: self._u8}.get(kind)
        if handler:
            handler()

    def _assign_flag(self) -> None:
        """flag = formula."""
        self._num('<H')
        self._formula()

    def _assign_local(self) -> None:
        """local = formula."""
        self._u8()
        self._formula()

    def _assign_ref(self) -> None:
        """object.reference = formula."""
        self._object_ref()
        self._formula()

    def _object_task(self) -> None:
        """object.task(...)."""
        self._object_name()
        self._value('reference')

    def _script_rv(self) -> None:
        """A byte and a 4-byte block."""
        self._u8()
        self._block(self.p + 4)

    def _if(self) -> None:
        """Conditions until a zero conjunction, then the block's end address and the block."""
        while True:
            self._value('lhs')
            self._u8()
            self._value('rhs')
            if self._u8() == 0:
                break
        self._block(self.start + self._num('<i'))

    def _value(self, mode: str):
        """One value; a number's value, else None."""
        kind = self._u8()
        if kind in (7, 22):
            return self._num('<i')
        if kind in (0, 1, 2):
            self._task_call()
        elif kind in (6, 10):
            self._num('<H') if kind == 6 else self._u8()
            self._value_tail(kind, mode)
        elif kind in (15, 16, 20):
            self._ref_value(kind, mode)
        elif kind in (25, 26):
            self._object_name()
            self._value('reference') if mode == 'main' else self._task_call()
        else:
            self._skip_operand(kind)
        return None

    def _ref_value(self, kind: int, mode: str) -> None:
        """object.reference as a value; an operator follows it on a comparison's left."""
        self._object_ref()
        if kind == 20 and mode == 'lhs':
            self._operator()

    def _skip_operand(self, kind: int) -> None:
        """A string index or jump's u32, an anchor's byte; nothing for other types."""
        if kind in _WORD:
            self._num('<i')
        elif kind == 23:
            self._u8()

    def _value_tail(self, kind: int, mode: str) -> None:
        """What follows a flag or local: an operator in a comparison, padding as an argument."""
        if mode in ('lhs', 'rhs'):
            self._operator()
        elif mode == 'parameter':
            self.p += 2 if kind == 6 else 3

    def _task_call(self) -> None:
        """A function id, its argument count and arguments, recorded as a Call."""
        fid = self._num('<H')
        count = self._u8() if fid else 0
        if self.table and fid:
            fid = self.table(fid)
        args = tuple(self._value('parameter') for _ in range(count))
        self.calls.append(Call(self.actor, fid, args))

    def _object_ref(self) -> None:
        """object.reference."""
        self._object_name()
        self._num('<H')

    def _object_name(self) -> None:
        """An object: Me, Player, Camera (with a byte), a string or object number (with a byte), or a bare kind."""
        if self._u8() in (0, 1, 2, 4, 10):
            self._u8()

    def _formula(self) -> None:
        """Values joined by operators until one ends it."""
        while True:
            self._value('formula')
            op = self._u8()
            if op in (10, 11):
                self._u8()
                return
            if op <= 0 or op >= 10:
                return

    def _operator(self) -> None:
        """A comparison's operator (++/-- carry a byte)."""
        if self._u8() in (10, 11):
            self._u8()


#: Redguard's names with a capital after the apostrophe; the upper-case RTX text cannot tell them from J'ffer.
APOSTROPHE_CAPS = {"m'kai": "M'Kai", "n'gasta": "N'Gasta", "n'gasta's": "N'Gasta's"}


def tag_string(value: int) -> str:
    """A 4-character RTX tag from its little-endian number."""
    return struct.pack('<i', value).decode('latin1')


def load_rtx_text(b: bytes) -> dict:
    """{tag: text} of ENGLISH.RTX: an RNAV index at the end points at each entry's payload."""
    if len(b) < 12 or b[-12:-8] != b'RNAV':
        return {}
    index, count = struct.unpack_from('<ii', b, len(b) - 8)
    out = {}
    for i in range(count):
        o = index + i * 12
        at, size = struct.unpack_from('<ii', b, o + 4)
        if 0 <= at and at + size <= len(b) and size >= 6:
            length = struct.unpack_from('<H', b, at + 2)[0]
            out[b[o:o + 4].decode('latin1')] = b[at + 6:at + 6 + min(length, size - 6)].decode('latin1').rstrip(chr(0))
    return out


def title_case(text: str) -> str:
    """Redguard's upper-case labels in title case: small words lower, a letter after an apostrophe lower
    except in APOSTROPHE_CAPS (J'ffer's, M'Kai)."""
    small = {'of', 'the', 'a', 'an', 'and', 'to', 'in', 'with', 'from'}
    words = text.strip().lower().split()
    for i, word in enumerate(words):
        if i and word in small:
            continue
        words[i] = APOSTROPHE_CAPS.get(word, word[:1].upper() + word[1:])
    return ' '.join(words)
