"""A call on a reference variable goes to a copy of it.

The engine reads the callee of a method call twice: once to lock that object's script, and
again an update later to run the call. A variable another script empties in between leaves
the lock held for good, and every later call on that object waits forever. A cast compiles
to a private copy, which nobody else can change.

See: docs/commentary/script_convert.md#a-call-reads-its-callee-twice
"""
import re

#: Types that have no methods.
_VALUES = frozenset({'Int', 'Float', 'Bool', 'String'})


def call_on_copies(lines: list, variables: list) -> list:
    """`lines` with each `Var.Method(` written `(Var as Type).Method(`.

    `variables` is the script's own (name, Papyrus type) list; text in quotes and comments stays.
    """
    types = {name.lower(): ptype for name, ptype in variables if ptype not in _VALUES}
    if not types:
        return lines
    names = '|'.join(re.escape(name) for name in types)
    call = re.compile(rf'"[^"]*"|;.*|(?<![\w.])({names})(?=\.\w+\()', re.IGNORECASE)

    def copied(m):
        """The match itself, or its cast when it is a variable."""
        return f'({m[1]} as {types[m[1].lower()]})' if m[1] else m[0]

    return [call.sub(copied, line) for line in lines]
