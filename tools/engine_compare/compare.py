"""Ask Oblivion's and Skyrim's own condition functions about every dialogue line, and list where they decide differently.

Each line gets one situation its source conditions allow, and one per condition group that fails alone.
A test the source never made is `needs more`; a failed group that ours plays through is `plays anyway`.
See: docs/plans/converter_confidence.md#calling

Usage:
  python -m tools.engine_compare.compare -f Oblivion.esm [--esm <copy.esm>] [--tsv out.tsv] [--max N]
"""
import argparse
import re
import struct
import subprocess
from collections import Counter, namedtuple
from pathlib import Path

from core.subprocess_flags import POPEN_FLAGS
from tes5_import.base.tes5_reader import subrecords, walk
from tes5_import.base.text_reader import parse_export_file
from tes5_import.generated.ctda_param_types import CTDA_FORMID_PARAMS
from tools.dialog.dialog_emulator import ENGINE_FUNCTIONS, FUNC_NAMES
from tools.engine_compare.build import ROOT, host

SPEAKER, PLAYER = 0x100, 0x14

#: Oblivion's own function table, in the decomp the source host is compiled from.
_OBLIVION_TABLE = ROOT / 'references' / 'tes4decomp' / 'src' / 'TESShared' / 'TESScriptFunctions.cpp'

#: Oblivion's condition function names by index; a number both games use can be two different functions.
SOURCE_NAMES = dict(enumerate(re.findall(r'^ *[{] "(\w+)", "\w*", FUNCTION_', _OBLIVION_TABLE.read_text("utf-8"), re.M)[:370]))

#: Parameter types both engines read as a reference (each engine's own GetParamIsReference).
_REFERENCE_TYPES = {4, 6, 24, 26}

#: Source function -> (the Skyrim function that reads the same thing, whether its first parameter stays the same).
_REWRITTEN = {79: (629, True), 53: (630, True), 249: (74, False), 251: (74, False)}

#: Comparison operator -> (offset from the compared value that passes, offset that fails).
_PASS_FAIL = {0: (0, 1), 1: (1, 0), 2: (1, 0), 3: (0, -1), 4: (-1, 0), 5: (0, 1)}

#: What every compared global holds.
_GLOBAL_VALUE = 5.0

Test = namedtuple('Test', 'flags func bits p0 p1 run_on ref data')
Case = namedtuple('Case', 'fid failed facts extra')


def source_tests(record: dict) -> list:
    """A source line's conditions, in order."""
    out = []
    while (raw := record.get(f'Condition[{len(out)}].Raw')) is not None:
        data = bytes.fromhex(raw)
        flags, bits, func, p0, p1 = struct.unpack_from('<B3xIHxxII', data)
        out.append(Test(flags, func, bits, p0, p1, flags >> 1 & 1, 0, 0))
    return out


def converted_tests(record, names: dict) -> list:
    """A converted line's conditions; a variable's name becomes a number, so two names stay two facts."""
    out = []
    for sig, data in subrecords(record.body):
        if sig == b'CTDA':
            flags, bits, func, p0, p1, run_on, ref, extra = struct.unpack_from('<B3xIHxxIIIII', data)
            out.append(Test(flags, func, bits, p0, p1, run_on, ref, extra))
        elif sig == b'CIS2' and out:
            name = data.rstrip(b'\0').lower()
            out[-1] = out[-1]._replace(p1=names.setdefault(name, 0x1000 + len(names)))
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
    return {0: SPEAKER, 1: PLAYER}.get(test.run_on, test.ref)


def key_of(test: Test) -> tuple:
    """The fact a test asks for: (function, who, parameter, parameter), form ids without their load index."""
    forms = CTDA_FORMID_PARAMS.get(test.func, ())
    who = who_of(test) & 0xFFFFFF if ENGINE_FUNCTIONS[test.func]['takes_reference'] else 0
    p0, p1 = (p & 0xFFFFFF if slot in forms else p for slot, p in ((1, test.p0), (2, test.p1)))
    return test.func, who, p0, p1


def engine_key(test: Test) -> tuple:
    """The fact key as the engine asks it: raw parameters, and the other party in place of an empty reference."""
    kinds = ENGINE_FUNCTIONS[test.func]['params'][:1]
    p0 = test.p0
    if not p0 and kinds and kinds[0]['type'] in _REFERENCE_TYPES:
        p0 = SPEAKER if test.run_on == 1 else PLAYER
    return test.func, who_of(test), p0, test.p1


def _value(test: Test) -> float:
    """The number a test compares with."""
    return _GLOBAL_VALUE if test.flags & 4 else struct.unpack('<f', struct.pack('<I', test.bits))[0]


def _holds(test: Test, value: float) -> bool:
    """Whether a value passes a test."""
    want = _value(test)
    return [value == want, value != want, value > want, value >= want, value < want, value <= want][test.flags >> 5 & 7]


def solve(wanted: list) -> 'dict | None':
    """{fact key: value} meeting every (test, passes) pair, or None when no value can."""
    by_key = {}
    for test, passes in wanted:
        by_key.setdefault(key_of(test), []).append((test, passes))
    out = {}
    for key, pairs in by_key.items():
        tries = [_value(t) + _PASS_FAIL[t.flags >> 5 & 7][0 if ok else 1] for t, ok in pairs]
        out[key] = next((v for v in tries if all(_holds(t, v) == ok for t, ok in pairs)), None)
        if out[key] is None:
            return None
    return out


def situations(fid: int, tests: list) -> list:
    """The allowed situation (failed = -1) and one per group failing alone, leaving out the impossible ones."""
    split = groups(tests)
    out = []
    for failed in range(-1, len(split)):
        facts = solve([(t, i != failed) for i, group in enumerate(split) for t in group])
        if facts is not None:
            out.append(Case(fid, failed, facts, {}))
    return out


def same_function(func: int) -> bool:
    """Whether a number names one function in both games."""
    return SOURCE_NAMES.get(func, '').lower() == FUNC_NAMES.get(func, '').lower()


def renamed(source: list, ours: list) -> dict:
    """{converted fact key: source fact key}: the same function, or a rewritten one making the same test."""
    out = {key: key for key in map(key_of, source) if same_function(key[0])}
    for old, (new, same_parameter) in _REWRITTEN.items():
        left = [t for t in source if t.func == old]
        for test in (t for t in ours if t.func == new):
            match = next((s for s in left if (s.flags & 0xE0, s.bits) == (test.flags & 0xE0, test.bits)
                          and (not same_parameter or (s.p0 ^ test.p0) & 0xFFFFFF == 0)), None)
            if match:
                left.remove(match)
                out[key_of(test)] = key_of(match)
    return out


def signatures() -> str:
    """The function table both hosts are sent."""
    rows = []
    for index, info in ENGINE_FUNCTIONS.items():
        kinds = [int(p['type'] in _REFERENCE_TYPES) for p in info['params'][:2]]
        padded = ' '.join(map(str, (kinds + [0, 0])[:2]))
        rows.append(f'FN {index:x} {int(info["takes_reference"])} {len(kinds)} {padded}')
    return '\n'.join(rows)


def question(tests: list, facts: dict) -> str:
    """One case in the hosts' protocol; `facts` is keyed by what the engine will ask."""
    rows = [f'CASE {SPEAKER:x} {PLAYER:x} 0']
    for test in tests:
        rows.append('C ' + ' '.join(f'{v:x}' for v in test))
        if test.flags & 4:
            rows.append(f'G {test.bits:x} {_GLOBAL_VALUE}')
    rows += [f'K {f:x} {who:x} {p0:x} {p1:x} {value}' for (f, who, p0, p1), value in facts.items()]
    return '\n'.join(rows + ['RUN'])


def ask(engine: str, questions: list) -> list:
    """The answers of one engine's host; a fact it asks for that was not given is an error."""
    run = subprocess.run([host(engine)], input='\n'.join([signatures(), *questions, '']),
                         capture_output=True, text=True, **POPEN_FLAGS)
    if run.returncode:
        raise RuntimeError(f'{engine} host: {run.stderr.strip()}')
    rows = run.stdout.splitlines()
    missing = next((i for i, row in enumerate(rows) if ' ' in row), None)
    if missing is not None or len(rows) != len(questions):
        raise RuntimeError(f'{engine} host: {len(rows)} answers; {rows[missing or 0]}\n{questions[missing or 0]}')
    return [row == '1' for row in rows]


def modeled(tests: list) -> bool:
    """Whether every test runs on the speaker, the target or a named reference, with a known function."""
    return all(t.run_on <= 2 and t.func in ENGINE_FUNCTIONS for t in tests)


def passing(tests: list) -> dict:
    """{fact key: (key the engine asks it by, a value that passes)}; the first test's value where they conflict."""
    by_key = {}
    for test in tests:
        by_key.setdefault(key_of(test), []).append((test, True))
    return {key: (engine_key(same[0][0]), (solve(same) or solve(same[:1]))[key]) for key, same in by_key.items()}


def our_facts(case: Case, passes: dict, names: dict) -> dict:
    """The situation as Skyrim asks it; a fact the source never set gets its passing value, kept in `case.extra`."""
    facts = {}
    for key, (asked, value) in passes.items():
        known = case.facts.get(names.get(key))
        if known is None:
            case.extra[key] = value
        facts[asked] = value if known is None else known
    return facts


def load(plugin: str, esm: str, most: int) -> tuple:
    """({line: source tests}, {line: converted tests}) of the lines both files hold."""
    source = {int(r['FormID'], 16) & 0xFFFFFF: source_tests(r)
              for r in parse_export_file(str(ROOT / 'export' / plugin / 'INFO.txt'))}
    names, ours = {}, {}
    for record, _stack in walk(Path(esm).read_bytes(), bodies=frozenset({b'INFO'})):
        fid = record.form_id & 0xFFFFFF
        if record.sig == b'INFO' and fid in source and len(ours) < most:
            ours[fid] = converted_tests(record, names)
    return {fid: source[fid] for fid in ours}, ours


def named(functions, names: dict) -> str:
    """Condition function names, sorted and joined."""
    return '+'.join(sorted({names.get(f, str(f)) for f in functions}))


def finding(case: Case, answer: bool, source: list) -> 'tuple | None':
    """(line, kind, source functions, functions only ours asks) when Skyrim's answer differs, or costs more."""
    extra = named((key[0] for key in case.extra), FUNC_NAMES)
    if case.failed >= 0:
        failed = named((t.func for t in groups(source)[case.failed]), SOURCE_NAMES)
        return (case.fid, 'plays anyway', failed, extra) if answer else None
    if answer and not extra:
        return None
    return case.fid, 'needs more' if answer else 'never plays', '', extra


def compare(source: dict, ours: dict) -> tuple:
    """(findings, counts) over every line both engines can be asked about."""
    lines = [fid for fid in ours if modeled(ours[fid]) and modeled(source[fid])]
    cases = [case for fid in lines for case in situations(fid, source[fid])]
    truth = ask('oblivion', [question(source[c.fid], {engine_key(t): c.facts[key_of(t)] for t in source[c.fid]})
                             for c in cases])
    wrong = next((c.fid for c, allowed in zip(cases, truth) if allowed != (c.failed < 0)), None)
    if wrong is not None:
        raise RuntimeError(f'{wrong:06X}: the source engine disagrees with its own situation')
    names = {fid: renamed(source[fid], ours[fid]) for fid in lines}
    passes = {fid: passing(ours[fid]) for fid in lines}
    answers = ask('skyrim', [question(ours[c.fid], our_facts(c, passes[c.fid], names[c.fid])) for c in cases])
    found = [row for c, answer in zip(cases, answers) if (row := finding(c, answer, source[c.fid]))]
    return found, Counter(lines=len(ours), modeled=len(lines), situations=len(cases))


def main() -> None:
    """Run the comparison and print the findings by kind, most common first."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('-f', '--file', required=True, help='plugin name, e.g. Oblivion.esm')
    parser.add_argument('--esm', help='a converted plugin to read instead of the one in output/')
    parser.add_argument('--tsv', help='write every finding here')
    parser.add_argument('--max', type=int, default=1 << 30, help='compare at most this many lines')
    args = parser.parse_args()
    found, counts = compare(*load(args.file, args.esm or str(ROOT / 'output' / args.file / args.file), args.max))
    print(', '.join(f'{name} {n}' for name, n in counts.items()), f"NOT MODELED {counts['lines'] - counts['modeled']}")
    if args.tsv:
        rows = [f'{fid:06X}\t{kind}\t{failed}\t{extra}' for fid, kind, failed, extra in found]
        Path(args.tsv).write_text('\n'.join(rows) + '\n', encoding='utf-8')
    example = {row[1:]: f'{row[0]:06X}' for row in reversed(found)}
    for row, n in Counter(row[1:] for row in found).most_common(60):
        print(f'{n:6} {row[0]:12} {re.sub("^$", "-", row[1]):40} ours also asks: {row[2] or "-"}  e.g. {example[row]}')


if __name__ == '__main__':
    main()
