"""Take a save's Papyrus block apart into records and put it back together.

`PapyrusBlock(data)` holds every table as a list of `Record`s that keep their
original bytes, so `build()` of an untouched block returns the same bytes.
`remove()` cuts script instances out with everything that hangs on them: their
data, arrays, running stacks, queued calls, timers and event registrations.

Layout measured on SSE saves (UESP documents the LE one).
"""

import struct
from typing import NamedTuple

from tools.esm.save_papyrus_dump import Cursor

#: Fixed parameter count of each Papyrus opcode, by opcode number.
OPCODE_PARAMS = (0, 3, 3, 3, 3, 3, 3, 3, 3, 3, 2, 2, 2, 2, 2, 3, 3, 3, 3, 3,
                 1, 2, 2, 3, 2, 3, 1, 3, 3, 3, 2, 2, 3, 3, 4, 4)
#: The call opcodes, whose fixed parameters are followed by a counted list.
CALL_OPCODES = (23, 24, 25)
#: Bytes that follow the kind of a stack's results fragment.
FRAGMENT_BYTES = {b'QuestStage': 6, b'ScenePhaseResults': 7,
                  b'SceneActionResults': 7, b'SceneResults': 3, b'TopicInfo': 0}
#: Bytes of the five lists before the handles; when one holds something, all after it stays in `end`.
EMPTY_LISTS = 20


class Record(NamedTuple):
    """One table entry: its id or name, what it refers to, and its bytes."""

    key: object
    refs: object
    raw: bytes


def u32(value):
    """`value` as four little-endian bytes."""
    return struct.pack('<I', value)


def bare(records):
    """The bytes of `records` alone."""
    return b''.join(r.raw for r in records)


def table(records):
    """A counted table of `records`."""
    return u32(len(records)) + bare(records)


class _Reader(Cursor):
    """A cursor that also reads the block's compound values."""

    def record(self, read):
        """The Record of what `read(self)` consumes; it returns (key, refs)."""
        start = self.pos
        key, refs = read(self)
        return Record(key, refs, self.data[start:self.pos])

    def records(self, read, count=None):
        """`count` Records, or as many as the u32 at the cursor says."""
        count = self.take('<I') if count is None else count
        return [self.record(read) for _ in range(count)]

    def variable(self):
        """(offset of the id, id) of the object or array the variable holds, else None."""
        kind = self.take('<B')
        if kind in (1, 2, 11):
            self.sref()
        if kind == 1 or 11 <= kind <= 15:
            return self.pos, self.take('<Q')
        if kind in (0, 3, 4, 5):
            self.pos += 4
        elif kind != 2:
            raise ValueError(f'Papyrus variable of unknown kind {kind}')
        return None

    def variables(self, count, base=0):
        """[(offset from `base`, id)] of the ids `count` variables hold."""
        found = [self.variable() for _ in range(count)]
        return [(v[0] - base, v[1]) for v in found if v and v[1]]

    def ids(self, count):
        """The set of ids `count` variables hold."""
        return {i for _, i in self.variables(count)}

    def parameter(self):
        """Step over one opcode parameter; an integer's value is returned."""
        kind = self.take('<B')
        if kind in (1, 2):
            return self.sref()
        if kind == 5:
            return self.take('<B')
        if kind > 5:
            raise ValueError(f'opcode parameter of unknown kind {kind}')
        return self.take('<I') if kind else 0


def _script(c):
    """A script class: its name, and its parent."""
    name, parent = c.sref(), c.sref()
    for _ in range(2 * c.take('<I')):
        c.sref()
    return name, parent


def _instance(c):
    """A script instance: its id, its class and the RefID it is bound to."""
    sid, name = c.take('<Q'), c.sref()
    c.pos += 4
    refid = c.refid()
    c.pos += 1
    return sid, (name, refid)


def _reference(c):
    """A script object without a form: its id and class."""
    return c.take('<Q'), c.sref()


def _array(c):
    """An array: its id and length."""
    aid, kind = c.take('<Q'), c.take('<B')
    if kind == 1:
        c.sref()
    return aid, c.take('<I')


def _script_data(c):
    """An instance's variables: its id and the ids they hold."""
    start, sid = c.pos, c.take('<Q')
    flag = c.take('<B')
    c.sref()
    c.pos += 8 if flag & 4 else 4
    return sid, c.variables(c.take('<I'), start)


def _frame(c):
    """Step over one stack frame; returns the ids it holds."""
    count, flag, kind = c.take('<I'), c.take('<B'), c.take('<B')
    for _ in range(3 if flag & 1 or kind else 4):
        c.sref()
    c.pos += 2
    c.sref()
    c.sref()
    c.pos += 5
    for _ in range(2):
        for _ in range(2 * c.take('<H')):
            c.sref()
    for _ in range(c.take('<H')):
        opcode = c.take('<B')
        for _ in range(OPCODE_PARAMS[opcode]):
            c.parameter()
        if opcode in CALL_OPCODES:
            for _ in range(c.parameter()):
                c.parameter()
    c.pos += 4
    return c.ids(count + 1)


def _stack(c):
    """A running script: its id and the ids its frames hold."""
    sid = c.take('<I')
    c.pos += 2
    ids = c.ids(1)
    flag = c.take('<B')
    c.pos += 5 if flag & 1 else 1
    kind = c.take('<B')
    if kind in (1, 3):
        size = c.take('<I')
        c.pos += size
        c.pos += FRAGMENT_BYTES[c.data[c.pos - size:c.pos]]
    if kind in (2, 3):
        ids |= c.ids(1)
    frames = c.take('<I')
    for _ in range(frames):
        ids |= _frame(c)
    c.pos += 1 if frames else 0
    return sid, ids


def _call(c, has_stack=True):
    """A queued call: its stack's id, and the ids it carries."""
    sid, ids = c.take('<I') if has_stack else None, set()
    if c.take('<B'):
        c.pos += 1
        c.sref()
        c.sref()
        ids = c.ids(1)
        ids |= c.ids(c.take('<I'))
    return sid, ids


def _message(c):
    """A queued message: a call that may have no stack."""
    return _call(c, c.take('<B') <= 2)


def _wait(c):
    """A waiting script: its time and its stack's id."""
    return c.take('<I'), c.take('<I')


def _active(c):
    """The id and kind of a running script."""
    return c.take('<I'), c.take('<B')


def _unbind(c):
    """The id of an instance waiting to be unbound."""
    return c.take('<Q'), c.take('<I')


def _handle(c):
    """An object handle, keyed by its RefID."""
    c.pos += 4
    return c.refid(), None


def _timer(c):
    """An update registration, keyed by the RefID it updates."""
    c.pos += 9
    return _handle(c)


def _item_filter(c):
    """An inventory event filter, keyed by the RefID that set it."""
    key, _ = _handle(c)
    for _ in range(c.take('<I') + c.take('<I')):
        c.refid()
    return key, None


def _narrow_refs(data, pos, strings):
    """Whether string references are u16: the script table then reads sensibly."""
    c = _Reader(data, pos)
    try:
        for _ in range(c.take('<I')):
            if max(_script(c)) >= strings:
                return False
        return all(_instance(c)[1][0] < strings
                   for _ in range(min(c.take('<I'), 50)))
    except (IndexError, struct.error):
        return False


class PapyrusBlock:
    """Every table of a Papyrus block, in file order."""

    def __init__(self, data):
        """Read `data`, the block without its global data header."""
        c = _Reader(data, 2)
        self.strings = [c.wstring() for _ in range(c.take('<I'))]
        self.head = data[:c.pos]
        c.wide = self.wide = not _narrow_refs(data, c.pos, len(self.strings))
        self.scripts = c.records(_script)
        self.instances = c.records(_instance)
        self.references = c.records(_reference)
        self.arrays = c.records(_array)
        self.next_id = c.take('<I')
        self.active = c.records(_active)
        self.instance_data = c.records(_script_data, len(self.instances))
        self.reference_data = c.records(_script_data, len(self.references))
        self.array_data = [
            c.record(lambda c, n=a.refs, at=c.pos: (c.take('<Q'), c.variables(n, at)))
            for a in self.arrays]
        self.stacks = c.records(_stack, len(self.active))
        self.calls = [c.records(_message), c.records(_call), c.records(_call)]
        self._read_tail(c)

    def _read_tail(self, c):
        """The lists after the queued calls; those not understood stay as bytes in `end`."""
        start = c.pos
        if c.take('<I'):
            c.pos += 4
        for _ in range(c.take('<I')):
            c.take('<Q')
        self.unknown = c.data[start:c.pos]
        self.unbinds = c.records(_unbind)
        self.save_version = c.take('<H')
        self.waits = [c.records(_wait) for _ in range(3)]
        self.timers = [c.records(_timer), c.records(_timer)]
        start = c.pos
        for _ in range(c.take('<I')):
            size = c.take('<I')
            c.pos += size
        self.names = c.data[start:c.pos]
        self.handles, self.filters = [[], []], []
        self.understood = not any(c.data[c.pos:c.pos + EMPTY_LISTS])
        if self.understood:
            c.pos += EMPTY_LISTS
            self.handles = [c.records(_handle), c.records(_handle)]
            self.filters = c.records(_item_filter)
        self.end = c.data[c.pos:]
        if c.pos > len(c.data):
            raise ValueError('the Papyrus block ends early')

    def build(self):
        """The block's bytes."""
        return b''.join((
            self.head, table(self.scripts), table(self.instances),
            table(self.references), table(self.arrays), u32(self.next_id),
            table(self.active), bare(self.instance_data),
            bare(self.reference_data), bare(self.array_data),
            bare(self.stacks), *map(table, self.calls), self.unknown,
            table(self.unbinds), struct.pack('<H', self.save_version),
            *map(table, self.waits), *map(table, self.timers), self.names,
            *self._build_registrations(), self.end))

    def _build_registrations(self):
        """The handle and filter lists, when they were read."""
        if not self.understood:
            return ()
        return bytes(EMPTY_LISTS), *map(table, self.handles), table(self.filters)

    def remove(self, is_removed):
        """Cut every script bound to a RefID `is_removed` accepts; returns {what: count}."""
        gone = {r.key for r in self.instances if is_removed(r.refs[1])}
        gone |= self._orphaned_arrays(gone)
        stacks = {r.key for r in self.stacks if r.refs & gone}
        counts = {'script classes': self._drop_classes(gone),
                  'script instances': self._keep('instances', lambda r: r.key not in gone),
                  'script arrays': self._keep('arrays', lambda r: r.key not in gone)}
        for name in ('instance_data', 'array_data', 'reference_data'):
            self._keep(name, lambda r: r.key not in gone)
            setattr(self, name, [_cleared(r, gone) for r in getattr(self, name)])
        self._keep('active', lambda r: r.key not in stacks)
        counts['running scripts'] = self._keep('stacks', lambda r: r.key not in stacks)
        counts['queued calls'] = self._keep(
            'calls', lambda r: r.key not in stacks and not r.refs & gone)
        counts['queued unbinds'] = self._keep('unbinds', lambda r: r.key not in gone)
        counts['script waits'] = self._keep('waits', lambda r: r.refs not in stacks)
        for name in ('timers', 'handles', 'filters'):
            counts[f'script {name}'] = self._keep(name, lambda r: not is_removed(r.key))
        return counts

    def _keep(self, name, accept):
        """Keep the records of attribute `name` that `accept` likes; returns how many went."""
        old = getattr(self, name)
        nested = bool(old) and isinstance(old[0], list)
        tables = old if nested else [old]
        new = [[r for r in t if accept(r)] for t in tables]
        setattr(self, name, new if nested else new[0])
        return sum(map(len, tables)) - sum(map(len, new))

    def _orphaned_arrays(self, gone):
        """The arrays only scripts in `gone` hold, arrays inside them included."""
        arrays = {r.key: {i for _, i in r.refs} for r in self.array_data}
        mine, held = set(), set()
        for r in self.instance_data + self.reference_data:
            (mine if r.key in gone else held).update(i for _, i in r.refs)
        for r in self.stacks:
            if not r.refs & gone:
                held |= r.refs
        return _reached(mine, arrays) - _reached(held, arrays)

    def _held_types(self, gone):
        """The classes that variables and arrays outside `gone` are typed as.

        The game refuses a save with a variable of a class it finds neither
        in the class table nor on disk.
        """
        held = set()
        for r in self.instance_data + self.reference_data:
            if r.key not in gone:
                held |= _variable_types(r, self.wide)
        for r in self.arrays:
            if r.key not in gone and r.raw[8] == 1:
                held.add(_Reader(r.raw, 9, self.wide).sref())
        return held

    def unlisted_types(self):
        """Names of the classes variables are typed as that have no class table entry."""
        listed = {self.strings[r.key].lower() for r in self.scripts}
        return sorted(n for n in {self.strings[t] for t in self._held_types(())}
                      if n.lower() not in listed)

    def _drop_classes(self, gone):
        """Drop the classes only instances in `gone` use, and return how many."""
        mine, held = set(), {r.refs for r in self.references} | self._held_types(gone)
        for r in self.instances:
            (mine if r.key in gone else held).add(r.refs[0])
        used = _reached(held, {r.key: {r.refs} for r in self.scripts})
        return self._keep('scripts', lambda r: r.key not in mine or r.key in used)


def _variable_types(record, wide):
    """The class names (string indexes) the variables of a script data `record` are typed as."""
    c = _Reader(record.raw, 8, wide)
    flag = c.take('<B')
    c.sref()
    c.pos += 8 if flag & 4 else 4
    found = set()
    for _ in range(c.take('<I')):
        if c.data[c.pos] in (1, 11):
            found.add(_Reader(c.data, c.pos + 1, wide).sref())
        c.variable()
    return found


def _reached(start, links):
    """The keys of `links` reachable from `start`; `links` maps a key to a set of keys."""
    found, todo = set(), list(start)
    while todo:
        key = todo.pop()
        if key in links and key not in found:
            found.add(key)
            todo += links[key]
    return found


def _cleared(record, gone):
    """`record` with every variable that holds an id in `gone` set to None."""
    raw = bytearray(record.raw)
    for at, i in record.refs:
        if i in gone:
            raw[at:at + 8] = bytes(8)
    return record._replace(raw=bytes(raw))
