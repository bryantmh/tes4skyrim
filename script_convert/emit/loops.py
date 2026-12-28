"""OBSE's `while` as Papyrus can run it: no assignment inside the condition, and no `break` or `continue`.

See: docs/commentary/script_convert.md#loops-with-steps-and-breaks
"""

import dataclasses

from script_convert.tes4 import nodes as N

#: What a loop's own counter holds: running, done with this pass, done with the loop.
_JUMPS = {'continue': 1, 'break': 2}


def settled_loop(loop: N.While) -> tuple:
    """`(loop, statements before it)`: its steps before the first test and after each pass, its jumps as guards."""
    flag = f'TES4_loop{loop.line}'
    jumps = {_jump(st) for st in _own_statements(loop.body)} - {''}
    if not jumps:
        if not loop.steps:
            return loop, []
        return dataclasses.replace(loop, steps=[], body=loop.body + loop.steps), loop.steps
    body = _guarded(loop.body, flag)
    if loop.steps:
        body.append(N.If(cond=N.Raw(f'{flag} < {_JUMPS["break"]}'), body=list(loop.steps)))
    if 'continue' in jumps:
        body.insert(0, _line(f'{flag} = 0'))
    cond = N.BinOp('&&', N.Raw(f'{flag} < {_JUMPS["break"]}'), loop.cond)
    return dataclasses.replace(loop, cond=cond, steps=[], body=body), [_line(f'Int {flag} = 0')] + loop.steps


def _line(text: str) -> N.ExprStmt:
    """A statement already written in Papyrus."""
    return N.ExprStmt(expr=N.Raw(text))


def _jump(st) -> str:
    """'break' or 'continue' when the statement is one, else ''."""
    expr = getattr(st, 'expr', None) if isinstance(st, N.ExprStmt) else None
    name = expr.name.lower() if isinstance(expr, (N.Ident, N.Call)) and not getattr(expr, 'args', ()) else ''
    return name if name in _JUMPS else ''


def _own_statements(body):
    """Every statement of a loop's body, its `If` branches included and any loop inside it left out."""
    for st in body:
        yield st
        if isinstance(st, N.If):
            for branch in (st.body, st.orelse, *(entry[1] for entry in st.elifs)):
                yield from _own_statements(branch or [])


def _guarded(body: list, flag: str) -> list:
    """`body` with each jump setting `flag`, and whatever could follow a jump run only while it is 0."""
    out = []
    for at, st in enumerate(body):
        kind = _jump(st)
        if kind:
            return out + [_line(f'{flag} = {_JUMPS[kind]}')]
        if not (isinstance(st, N.If) and any(_jump(inner) for inner in _own_statements([st]))):
            out.append(st)
            continue
        out.append(dataclasses.replace(
            st, body=_guarded(st.body, flag), orelse=_guarded(st.orelse, flag) if st.orelse else st.orelse,
            elifs=[(entry[0], _guarded(entry[1], flag), *entry[2:]) for entry in st.elifs]))
        rest = _guarded(body[at + 1:], flag)
        return out + ([N.If(cond=N.Raw(f'{flag} == 0'), body=rest)] if rest else [])
    return out
