"""A GetSecondsPassed timer a GameMode pass tests stops at the limit it crosses.

TES4 ran GameMode every frame, so `set Timer to Timer + GetSecondsPassed`
followed by `if Timer >= Zeit` passed `Zeit` by one frame at most.  A
converted pass stands for many frames, so the step is clipped at each limit
the same body tests the timer against (TES4Polyfill.StepTo), and anything the
pass computes from the timer sees the value the crossing frame saw.

See: docs/commentary/script_convert.md#a-timer-stops-at-its-limit
"""

from dataclasses import replace

from script_convert.tes4 import nodes as N

#: The tests a clip can meet: a rising timer's `>=`, a falling one's `<=` (landing ON a `>` limit fails it).
_RISING, _FALLING = ('>=',), ('<=',)

#: The converter's own command (a COMMAND_ROWS row) for TES4Polyfill.StepTo; no TES4 command has the name.
STEP_TO = 'tes4stepto'

#: The operator seen from the other side (`Zeit <= Timer` is `Timer >= Zeit`).
_FLIPPED = {'>=': '<=', '>': '<', '<=': '>=', '<': '>'}


def limit_timer_steps(blocks) -> int:
    """Clip each poll timer step at the limits its body tests; how many steps were clipped."""
    return sum(_limit_body(block.body) for block in blocks)


def _limit_body(body) -> int:
    """Rewrite the timer steps of `body` (a mutable statement list) and its branches in place."""
    count = 0
    for i, st in enumerate(body or ()):
        step = _timer_step(st)
        limits = _limits(body[i + 1:], *step) if step else []
        if limits:
            body[i] = _clipped(st, limits)
            count += 1
        branches = [getattr(st, 'body', None), getattr(st, 'orelse', None)]
        branches += [entry[1] for entry in getattr(st, 'elifs', None) or ()]
        count += sum(_limit_body(branch) for branch in branches)
    return count


def _timer_step(st) -> tuple | None:
    """(variable, operators it crosses) when `st` is `set v to v +/- GetSecondsPassed`."""
    if not (isinstance(st, N.Assign) and not st.op and isinstance(st.target, N.Ident)):
        return None
    name, value = st.target.name.lower(), st.value
    if not (isinstance(value, N.BinOp) and value.op in ('+', '-')):
        return None
    if getattr(value.left, 'name', '').lower() != name or value.right.called != 'getsecondspassed':
        return None
    return name, _RISING if value.op == '+' else _FALLING


def _limits(later, name: str, ops: tuple) -> list:
    """The limits the `if`s among `later` (same body) test variable `name` against with `ops`."""
    found = []
    for st in later:
        if not isinstance(st, N.If):
            continue
        for cond in [st.cond] + [entry[0] for entry in st.elifs or ()]:
            for e in N.walk_expr(cond):
                limit = _limit_of(e, name, ops)
                if limit is not None and limit not in found:
                    found.append(limit)
    return found


def _limit_of(e, name: str, ops: tuple):
    """The other side of comparison `e` when it tests `name` with one of `ops`, else None."""
    if not isinstance(e, N.BinOp) or e.op not in _FLIPPED:
        return None
    if getattr(e.left, 'name', '').lower() == name and e.op in ops:
        return e.right if _plain(e.right) else None
    if getattr(e.right, 'name', '').lower() == name and _FLIPPED[e.op] in ops:
        return e.left if _plain(e.left) else None
    return None


def _plain(e) -> bool:
    """Is `e` a number or a bare variable, a limit that holds for the whole pass?"""
    return isinstance(e, N.Ident) or (isinstance(e, N.Literal) and not e.is_string)


def _clipped(st, limits: list):
    """`st` with its GetSecondsPassed step passed through StepTo for every limit."""
    step = st.value.right
    rising = N.Literal('1' if st.value.op == '+' else '0')
    for limit in limits:
        step = N.Call(name=STEP_TO, args=(st.target, step, limit, rising), line=st.line)
    return replace(st, value=replace(st.value, right=step))
