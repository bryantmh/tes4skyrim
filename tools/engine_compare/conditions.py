"""Condition lists of both games, and the questions put to each engine's own condition functions.

See: docs/plans/converter_confidence.md#calling
"""
import struct
import subprocess
from collections import namedtuple

from core.subprocess_flags import POPEN_FLAGS
from tes5_import.base.tes5_reader import subrecords
from tools.dialog.dialog_emulator import FUNC_NAMES
from tools.engine_compare.build import host
from tools.engine_compare.games import SKYRIM

#: The references standing for whoever speaks and whoever is spoken to.
SPEAKER, PLAYER = 0x100, 0x14

#: Condition flag: compare with a global's value.
USE_GLOBAL = 4

#: Skyrim's condition flag that swaps the speaker and the target.
_SWAPPED = 0x10

#: Comparison operator -> (offset from the compared value that passes, offset that fails).
_PASS_FAIL = {0: (0, 1), 1: (1, 0), 2: (1, 0), 3: (0, -1), 4: (-1, 0), 5: (0, 1)}

#: What every compared global holds.
GLOBAL_VALUE = 5.0

Test = namedtuple('Test', 'flags func bits p0 p1 run_on ref data name other', defaults=('', False))


def source_tests(record: dict, game) -> list:
    """A source record's conditions, in order."""
    out = []
    while (raw := record.get(f'Condition[{len(out)}].Raw')) is not None:
        flags, bits, func, p0, p1, run_on, ref = game.unpack(bytes.fromhex(raw))
        out.append(Test(flags, func, bits, p0, p1, run_on, ref, 0, '', _empty_is_other(game.signatures, func)))
    return out


def _empty_is_other(signatures: dict, func: int) -> bool:
    """Whether an empty first parameter means the other party of the conversation."""
    return func in signatures and signatures[func].refs[:1] == (True,)


def converted_tests(body: bytes, names: dict) -> list:
    """A converted record's conditions; a variable's name is kept beside its test, and numbered so two stay two facts."""
    out = []
    for sig, data in subrecords(body):
        if sig == b'CTDA':
            flags, bits, func, p0, p1, run_on, ref, extra = struct.unpack_from('<B3xIHxxIIIII', data)
            out.append(Test(flags, func, bits, p0, p1, run_on, ref, extra, '', _empty_is_other(SKYRIM, func)))
        elif sig == b'CIS2' and out:
            name = data.rstrip(b'\0').decode('latin-1').lower()
            out[-1] = out[-1]._replace(name=name, p1=names.setdefault(name, 0x1000 + len(names)))
    return out


def groups(tests: list) -> list:
    """The tests split into OR groups, as both engines read them."""
    out, start = [], True
    for test in tests:
        if start:
            out.append([])
        out[-1].append(test)
        start = not test.flags & 1
    return out


def who_of(test: Test) -> int:
    """The reference a test runs on."""
    parties = (PLAYER, SPEAKER) if test.flags & _SWAPPED else (SPEAKER, PLAYER)
    return parties[test.run_on] if test.run_on < 2 else test.ref


def engine_key(test: Test) -> tuple:
    """The fact a test asks for, as the engine asks it: the other party stands in for an empty reference."""
    p0 = test.p0
    if not p0 and test.other:
        p0 = SPEAKER if test.run_on == 1 else PLAYER
    return test.func, who_of(test), p0, test.p1


def about_player(test: Test) -> bool:
    """Whether a test runs on the player, as the listener or by reference."""
    return who_of(test) == PLAYER


def value_of(test: Test) -> float:
    """The number a test compares with."""
    return GLOBAL_VALUE if test.flags & USE_GLOBAL else struct.unpack('<f', struct.pack('<I', test.bits))[0]


def operator(test: Test) -> int:
    """A test's comparison: == != > >= < <=, from 0."""
    return test.flags >> 5 & 7


def holds(test: Test, value: float) -> bool:
    """Whether a value passes a test."""
    want = value_of(test)
    return [value == want, value != want, value > want, value >= want, value < want, value <= want][operator(test)]


def solve(wanted: list) -> 'dict | None':
    """{engine key: value} meeting every (test, passes) pair, 0 or 1 where they do, or None when no value can."""
    by_key = {}
    for test, passes in wanted:
        by_key.setdefault(engine_key(test), []).append((test, passes))
    out = {}
    for key, pairs in by_key.items():
        tries = [0.0, 1.0, *(value_of(t) + _PASS_FAIL[operator(t)][0 if ok else 1] for t, ok in pairs)]
        out[key] = next((v for v in tries if all(holds(t, v) == ok for t, ok in pairs)), None)
        if out[key] is None:
            return None
    return out


def _table(signatures: dict) -> str:
    """The function table a host is sent."""
    return '\n'.join(f'FN {index:x} {int(s.needs)} {s.count} ' + ' '.join(str(int(r)) for r in (*s.refs, False, False)[:2])
                     for index, s in signatures.items())


def rows_of(tests: list) -> str:
    """The condition rows of a question."""
    rows = []
    for test in tests:
        rows.append('C ' + ' '.join(f'{v:x}' for v in test[:8]))
        if test.flags & USE_GLOBAL:
            rows.append(f'G {test.bits:x} {GLOBAL_VALUE}')
    return '\n'.join(rows)


def question(rows: str, facts: dict, inherited: int = 0) -> str:
    """One case in the hosts' protocol; the first `inherited` conditions are the quest's, `facts` answers each test."""
    known = [f'K {f:x} {who:x} {p0:x} {p1:x} {value}' for (f, who, p0, p1), value in facts.items()]
    return '\n'.join([f'CASE {SPEAKER:x} {PLAYER:x} 0', *([rows] if rows else []), *known, f'RUN {inherited:x}'])


def ask(engine: str, signatures: dict, questions: list) -> list:
    """The answers of one engine's host; a fact it asks for that was not given is an error."""
    run = subprocess.run([host(engine)], input='\n'.join([_table(signatures), *questions, '']),
                         capture_output=True, text=True, **POPEN_FLAGS)
    if run.returncode:
        raise RuntimeError(f'{engine} host: {run.stderr.strip()}')
    rows = run.stdout.splitlines()
    missing = next((i for i, row in enumerate(rows) if ' ' in row), None)
    if missing is not None or len(rows) != len(questions):
        raise RuntimeError(f'{engine} host: {len(rows)} answers; {rows[missing or 0]}\n{questions[missing or 0]}')
    return [row == '1' for row in rows]


def named(functions, names: dict) -> str:
    """Condition function names, sorted and joined."""
    return '+'.join(sorted({names.get(f, str(f)) for f in functions}))


def skyrim_name(func: int) -> str:
    """Skyrim's name of a condition function."""
    return FUNC_NAMES.get(func, str(func))
