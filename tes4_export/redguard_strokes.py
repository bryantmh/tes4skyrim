"""Which blocks of a converted Redguard script may run before their time, so moves that follow each other never pause.

See: docs/commentary/tes4_export_redguard.md#chained-strokes
"""
import re

#: Seconds before its time a block may run: one that only moves, turns or waits; one that also sounds or reads a flag.
UNSEEN, HEARD = 2.5, 0.25

_ARGS = r'\((-?\d+|v\d+)?(, (-?\d+|v\d+))*\)'
_MOVE = (r'S_(RotateByAxis|RotateToAxis|MoveByAxis|MoveAlongAxis|MoveObjectAxis|MoveToLocation|WanderToLocation'
         r'|MoveForward|MoveBackward|MoveLeft|MoveRight)' + _ARGS)
_SOUND = r'S_(Sound|FlatSound|AmbientSound)' + _ARGS
_LOCAL = r'(S_PlayerDistance\(\)|v\d+)'
_FLAG = r'(S_PlayerDistance\(\)|v\d+|Flag\(\d+\))'
_PLAIN = (rf'Task\(({_MOVE}|S_(Wait|WaitOnTasks){_ARGS}), \d+\)', r'If !TaskRunning\(\d+\)', r'MultiBegin\(\)',
          rf'MultiAt\(\d+, {_MOVE}\)', r'EndIf', r'Else', r'EndTo\(\d+\)', r'Go\(\d+\)', r'S_None\(\).*',
          r'v\d+ = ((Div|Shl|Shr)\(|[-\dv+*, ()])+')


def _test(term: str) -> str:
    """An `If` on comparisons of `term` with numbers."""
    one = rf'\(*{term} (==|!=|<|>|<=|>=) -?\d+\)*'
    return rf'If {one}( (&&|\|\|) {one})*'


_QUIET_LINE = re.compile(r'\s*(' + '|'.join((*_PLAIN, _test(_LOCAL))) + ')')
_HEARD_LINE = re.compile(r'\s*(' + '|'.join((*_PLAIN, _test(_FLAG), _SOUND, rf'MultiAt\(\d+, {_SOUND}\)')) + ')')
_NEXT = re.compile(r'(?:Task\(.*, |EndTo\(|Go\(|Gosub\(\d+, )(\d+)\)$')
_LOCAL_NAME = re.compile(r'\bv\d+\b')
_SETS = re.compile(r'\s*(v\d+) = ')


def bodies(blocks: list) -> dict:
    """The lines of each block, by its number."""
    out, start = {}, None
    for line in blocks:
        if line.startswith('Function B'):
            start = int(line[len('Function B'):-2])
            out[start] = []
        elif line and line != 'EndFunction':
            out[start].append(line)
    return out


def _reached(lines: dict, start: int) -> set:
    """The blocks a thread begun at `start` can come to."""
    seen, work = set(), [start]
    while work:
        b = work.pop()
        if b in lines and b not in seen:
            seen.add(b)
            work += [int(n) for line in lines[b] for n in _NEXT.findall(line)]
    return seen


def _shared(lines: dict, entry: int) -> set:
    """The variables the interrupt thread (block 0 on, when the program enters elsewhere) sets under the main one."""
    if entry <= 0:
        return set()
    return {name for b in _reached(lines, 0) for line in lines[b] for name in _SETS.findall(line)}


def early(blocks: list, entry: int) -> list:
    """The `Early` function: how long before its time each block may run; none when no block may, or none moves."""
    lines = bodies(blocks)
    shared = _shared(lines, entry)
    lead = {}
    for b, body in lines.items():
        if not body or shared & {name for line in body for name in _LOCAL_NAME.findall(line)}:
            continue
        if all(_QUIET_LINE.fullmatch(line) for line in body):
            lead[b] = UNSEEN
        elif all(_HEARD_LINE.fullmatch(line) for line in body):
            lead[b] = HEARD
    if not any(re.search(_MOVE, line) for b in lead for line in lines[b]):
        return []
    out = ['Float Function Early(Int b)']
    for seconds in (UNSEEN, HEARD):
        those = [b for b in sorted(lead) if lead[b] == seconds]
        if those:
            out += ['  If ' + ' || '.join(f'b == {b}' for b in those), f'    Return {seconds}', '  EndIf']
    return out + ['  Return 0.0', 'EndFunction', '']
