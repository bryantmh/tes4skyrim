"""SetPos/SetAngle steps a TES4 GameMode block takes from the object's own pose.

TES4 ran GameMode every frame, so `SetAngle Z (GetAngle Z - 2)` turns two
degrees per FRAME: a rate.  Such a step is handed to TESRuntime as a rate per
second, which turns the object on its own tick instead of per Papyrus pass.

See: docs/commentary/script_convert.md#gamemode-steps-are-rates
"""

from dataclasses import replace

from script_convert.tes4 import nodes as N

#: The frame rate a per-frame TES4 step is taken to have run at.
TES4_FRAME_RATE = 30.0

#: `sc.glide_secs` in a poll (its measured gap) and in an OnLoad block (GlideAxis's shortest glide).
POLL_GLIDE, LOAD_GLIDE = 'TES4_SecondsPassed', '0.05'

#: The arrays GlideAxis keeps one pass's goals in.
GLIDE_GOALS = ('  ObjectReference[] TES4_GlideRefs = new ObjectReference[8]',
               '  Float[] TES4_GlideGoals = new Float[96]')

_KINDS = {'getpos': 'pos', 'getangle': 'angle', 'setpos': 'pos', 'setangle': 'angle'}
_READS = ('getpos', 'getangle')


def axis_key(kind_name: str, axis_node, receiver: str) -> tuple | None:
    """('pos'|'angle', axis, receiver) for one of the four commands, else None."""
    axis = getattr(axis_node, 'name', '').upper()
    if kind_name not in _KINDS or axis not in ('X', 'Y', 'Z'):
        return None
    return _KINDS[kind_name], axis, (receiver or '').lower()


def _read_key(expr) -> tuple | None:
    """The axis a `GetPos`/`GetAngle` call reads, else None."""
    if not isinstance(expr, N.Call) or expr.called not in _READS or not expr.args:
        return None
    return axis_key(expr.called, expr.args[0], getattr(expr.receiver, 'name', ''))


def _held_key(expr, reads: dict) -> tuple | None:
    """The axis `expr` reads directly, or through a variable holding a read."""
    return _read_key(expr) or reads.get(getattr(expr, 'name', '').lower())


def step_of(expr, reads: dict) -> tuple | None:
    """(axis key, step node, sign) when `expr` is an axis read plus or minus a step."""
    if not isinstance(expr, N.BinOp) or expr.op not in ('+', '-'):
        return None
    key = _held_key(expr.left, reads)
    if key:
        return key, expr.right, 1 if expr.op == '+' else -1
    key = _held_key(expr.right, reads) if expr.op == '+' else None
    return (key, expr.left, 1) if key else None


def set_key(call) -> tuple | None:
    """(value line, axis key) naming one SetPos/SetAngle call in `relative_sets`."""
    if len(call.args) < 2 or call.called not in ('setpos', 'setangle'):
        return None
    key = axis_key(call.called, call.args[0], getattr(call.receiver, 'name', ''))
    return (call.args[1].line, key) if key else None


def load_glides(sc, block, extends: str) -> list:
    """The goals' declarations, with `sc.glide_secs` armed, for an OnLoad block that turns or moves its own object.

    Papyrus's SetAngle and SetPosition reload the object's 3D, which raises OnLoad again, without end.
    See: docs/commentary/script_convert.md#onload-places-itself
    """
    own = extends == 'ObjectReference' and block.btype.lower() == 'onload' and any(
        set_key(call) and set_key(call)[1][2] in ('', 'self') for call in N.walk_exprs_in(block.body)
        if isinstance(call, N.Call))
    sc.glide_secs = LOAD_GLIDE if own else ''
    return list(GLIDE_GOALS) if own else []


def relative_sets(blocks) -> dict:
    """`set_key` -> `step_of` result, for each SetPos/SetAngle stepping from an axis read of the SAME pass.

    A read or step made inside an `if` reaches only the statements after it in
    that branch: one made once behind a DoOnce is a stored base, not this
    pass's pose.
    """
    found = {}
    for block in blocks:
        _scan(block.body, {}, {}, found)
    return found


def _scan(body, reads: dict, steps: dict, found: dict) -> None:
    """Record the relative sets in `body`; `reads`/`steps` are what this pass holds so far."""
    for st in body or ():
        if isinstance(st, N.Assign) and isinstance(st.target, N.Ident):
            name = st.target.name.lower()
            read, step = _read_key(st.value), step_of(st.value, reads)
            reads.pop(name, None)
            steps.pop(name, None)
            if read:
                reads[name] = read
            elif step:
                steps[name] = step
        elif isinstance(getattr(st, 'expr', None), N.Call):
            key = set_key(st.expr)
            value = st.expr.args[1] if key else None
            step = key and (steps.get(getattr(value, 'name', '').lower())
                            or step_of(value, reads))
            if step and step[0] == key[1]:
                found[key] = step
        branches = [getattr(st, 'body', None), getattr(st, 'orelse', None)]
        branches += [entry[1] for entry in getattr(st, 'elifs', None) or ()]
        for branch in branches:
            _scan(branch, dict(reads), dict(steps), found)


#: Commands that show a float a fade or growth steps every frame.
_FADE_COMMANDS = ('setactoralpha', 'saa', 'setscale')


def _self_step(st, floats: set) -> str:
    """The float variable `st` steps by a number (`set f to f +/- 0.01`), else ''."""
    if not (isinstance(st, N.Assign) and isinstance(st.target, N.Ident)):
        return ''
    name, value = st.target.name.lower(), st.value
    if (name in floats and isinstance(value, N.BinOp) and value.op in ('+', '-')
            and getattr(value.left, 'name', '').lower() == name
            and isinstance(value.right, N.Literal) and not value.right.is_string):
        return name
    return ''


def _shows(st, name: str) -> bool:
    """Does `st` hand variable `name` to a fade command?"""
    call = getattr(st, 'expr', None)
    return (isinstance(call, N.Call) and call.called in _FADE_COMMANDS and bool(call.args)
            and getattr(call.args[0], 'name', '').lower() == name)


def scale_frame_fades(blocks, floats: set) -> int:
    """Scale each poll float step a fade command then shows to the frames its pass stood for; how many.

    See: docs/commentary/script_convert.md#frame-fades-are-rates
    """
    return sum(_scale_body(block.body, floats) for block in blocks)


def _scale_body(body, floats: set) -> int:
    """Rewrite the frame-fade steps of `body` (a mutable statement list) and its branches in place."""
    count = 0
    for i, st in enumerate(body or ()):
        name = _self_step(st, floats)
        if name and any(_shows(later, name) for later in body[i + 1:]):
            body[i] = _frame_scaled(st)
            count += 1
        branches = [getattr(st, 'body', None), getattr(st, 'orelse', None)]
        branches += [entry[1] for entry in getattr(st, 'elifs', None) or ()]
        count += sum(_scale_body(branch, floats) for branch in branches)
    return count


def _frame_scaled(stmt):
    """`stmt` (a frame-fade step) with its step times the frames this pass stood for."""
    step = stmt.value
    frames = N.BinOp('*', N.Literal(str(TES4_FRAME_RATE)), N.Ident('TES4_SecondsPassed'))
    return replace(stmt, value=replace(step, right=N.BinOp('*', step.right, frames)))


def rate_scale(step) -> str:
    """Suffix making `step` per second (per pass if it has GetSecondsPassed)."""
    if any(e.called == 'getsecondspassed' for e in N.walk_expr(step)):
        return ' / TES4_SecondsPassed'
    return f' * {TES4_FRAME_RATE}'
