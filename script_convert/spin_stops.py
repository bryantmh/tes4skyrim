"""Where a poll's own `if` ends a turn or a move, so the last step lands there instead of past it.

TES4 tested the angle every frame and stopped a frame's step beyond the limit.
A converted poll tests it ten times a second while the object turns on.

See: docs/commentary/script_convert.md#a-spin-ends-at-its-limit
"""

from dataclasses import dataclass, replace

from script_convert.poll_motion import axis_key, read_key, step_of
from script_convert.tes4 import nodes as N

_COMPARISONS = ('>', '>=', '<', '<=')

#: The player's own axes: a cutscene keeps the view inside a range, which ends nothing.
_PLAYER = ('player', 'playerref')


@dataclass(frozen=True)
class Stop:
    """One stop: while every condition in `others` holds, the moves end once `lead`'s axis is `op` `limit`."""
    others: tuple
    op: str
    limit: N.Expr
    lead: N.Call = None


def spin_stops(blocks) -> dict:
    """(line, axis key) of each SetPos/SetAngle/Rotate in the polls -> the `Stop`s that end it.

    A move no test names ends with the tested one beside it: a bridge's pieces stop together.
    """
    found = {}
    for block in blocks:
        stops = list(_stops(block.body, _held_axes(block.body), ()))
        for calls, terms in _moves(block.body, ()):
            leads = {_key_of(call)[1]: call for call in calls}
            guards = frozenset(e.name.lower() for term in terms for e in N.walk_expr(term) if isinstance(e, N.Ident))
            ending = [replace(stop, lead=leads[axis]) for axis, sets, stop in stops
                      if axis in leads and sets & guards and not _contradict(terms, stop.others)]
            found.update({_key_of(call): ending for call in calls if ending})
    return found


def _contradict(terms, others) -> bool:
    """Do the two sides want one variable equal to different numbers?"""
    wanted = [{t.left.name.lower(): t.right.text for t in side
               if isinstance(t, N.BinOp) and t.op == '==' and isinstance(t.left, N.Ident) and isinstance(t.right, N.Literal)}
              for side in (terms, others)]
    return any(wanted[1].get(name, value) != value for name, value in wanted[0].items())


def move_key(called: str, args, receiver: str | None) -> tuple | None:
    """(line, axis key) naming one SetPos/SetAngle/Rotate call, else None."""
    if len(args) < 2 or called not in ('setpos', 'setangle', 'rotate'):
        return None
    key = axis_key('setangle' if called == 'rotate' else called, args[0], receiver or '')
    return (args[1].line, key) if key else None


def _key_of(call) -> tuple | None:
    """`move_key` of a call node."""
    return move_key(call.called, call.args, getattr(call.receiver, 'name', ''))


def _held_axes(body) -> dict:
    """Variable -> the one axis every assignment in the poll gives it, read directly or plus a step."""
    held = {}
    for st in N.walk_stmts(body):
        if not (isinstance(st, N.Assign) and isinstance(st.target, N.Ident)):
            continue
        name = st.target.name.lower()
        step = step_of(st.value, {k: v for k, v in held.items() if v})
        axis = read_key(st.value) or (step[0] if step else None)
        held[name] = axis if held.get(name, axis) == axis else None
    return {name: axis for name, axis in held.items() if axis}


def _terms(cond) -> list:
    """The conditions an `&&` chain joins."""
    if isinstance(cond, N.BinOp) and cond.op == '&&':
        return _terms(cond.left) + _terms(cond.right)
    return [cond]


def _number(node) -> bool:
    """Is this a numeric literal, signed or not?"""
    return isinstance(getattr(node, 'operand', node), N.Literal) and not getattr(node, 'is_string', False)


def _assigned(body) -> frozenset:
    """Lowercased variables a body's own statements assign."""
    return frozenset(st.target.name.lower() for st in body or ()
                     if isinstance(st, N.Assign) and isinstance(st.target, N.Ident))


def _axis_of(node, held: dict) -> tuple | None:
    """The axis `node` reads, directly or through a variable."""
    return read_key(node) or held.get(getattr(node, 'name', '').lower())


def _stops(body, held: dict, outer: tuple):
    """(axis key, variables the body assigns, Stop) for each `if` testing an axis against a number."""
    for st in body or ():
        if not isinstance(st, N.If):
            continue
        terms = _terms(st.cond)
        for term in terms:
            if not (isinstance(term, N.BinOp) and term.op in _COMPARISONS and _number(term.right)):
                continue
            axis = _axis_of(term.left, held)
            others = outer + tuple(other for other in terms if other is not term)
            if axis and axis[2] not in _PLAYER and not any(
                    _axis_of(e, held) == axis for other in others for e in N.walk_expr(other)):
                yield axis, _assigned(st.body), Stop(others, term.op, term.right)
        yield from _stops(st.body, held, outer + tuple(terms))


def _moves(body, terms: tuple):
    """(the SetPos/SetAngle/Rotate calls, the conditions around them) of each body that holds any."""
    calls = [st.expr for st in body or ()
             if isinstance(getattr(st, 'expr', None), N.Call) and _key_of(st.expr)]
    if calls:
        yield calls, terms
    for st in body or ():
        if isinstance(st, N.If):
            yield from _moves(st.body, terms + tuple(_terms(st.cond)))
