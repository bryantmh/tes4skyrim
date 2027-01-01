"""Statements aimed at a reference variable that nothing ever fills: the engine gives them the script's object.

See: docs/commentary/script_convert.md#an-unset-reference-means-the-object-itself
"""
import dataclasses

from script_convert.tes4 import nodes as N


def aim_unset_at_self(conv, tree, usage: dict, known: set) -> None:
    """Take the subject off every command statement aimed at a `ref` variable no script assigns.

    `usage` is the script's VarUsage by variable, `known` the variables a loop fills. A quest's script has no object,
    and a function's variables may be its parameters, so both keep their subjects.
    """
    if conv._script_extends == 'Quest' or any(block.btype.lower() == 'function' for block in tree.blocks):
        return
    unset = {low for low, use in usage.items() if not use.assigned and low not in known
             and not (conv.xref and conv.xref.remotely_assigned(conv.sc.edid, low))}
    for st in (st for block in tree.blocks for st in N.walk_stmts(block.body) if unset and isinstance(st, N.ExprStmt)):
        expr = st.expr
        if isinstance(expr, N.Call) and _names(expr.receiver, unset):
            st.expr = dataclasses.replace(expr, receiver=None)
        elif isinstance(expr, N.Member) and _names(expr.owner, unset):
            st.expr = N.Ident(expr.name, line=expr.line)


def _names(subject, names: set) -> bool:
    """Whether a subject is one of these variables."""
    return isinstance(subject, N.Ident) and subject.name.lower() in names
