"""What a script carries for adds other scripts make into its variables: one add function per variable, the hold
pair, and the frame settle of a counter several polls add to.

See: docs/commentary/script_convert.md#remote-write-runs
"""

import re
from collections import defaultdict

from script_convert.constants import REMOTE_ADD_PREFIX, REMOTE_HOLD, REMOTE_RELEASE, safe_property_name

#: `set Owner.var to Owner.var + X` (or `-`), and `let Owner.var += X`: a cross-script read-then-write.
ADD_RE = re.compile(
    r'^[ \t]*(?:set|let)[ \t]+(\w+)[ \t]*\.[ \t]*(\w+)[ \t]*'
    r'(?:(?:to\b|:=)[ \t(]*\1[ \t]*\.[ \t]*\2[ \t]*[-+]|[-+]:=)',
    re.I | re.M)

#: The rest of an add's line when its amount is a plain number (a counter step, not a timer's seconds).
_LITERAL_RE = re.compile(r'[ \t(]*\d+(?:\.\d+)?[ \t)]*(?:;[^\r\n]*)?\r?$', re.M)

#: `<var> - GetSecondsPassed`: the variable is a timer counted down, so an add to it is padding, not a count.
_TIMER_RE = re.compile(r'(\w+)[ \t)]*-[ \t(]*GetSecondsPassed', re.I)

#: One TES4 `begin <block> ... end` block: its type and body.
_BLOCK_RE = re.compile(r'^[ \t]*begin[ \t]+(\w+)(.*?)^[ \t]*end\b', re.I | re.M | re.S)

#: A TES4 script's name line.
_NAME_RE = re.compile(r'^[ \t]*(?:scn|scriptname)[ \t]+(\w+)', re.I | re.M)

#: Real seconds an owner's pass waits after a frame counter's first add since its last pass.
FRAME_SETTLE_SECS = '1.0'

#: One writer at a time for a run of writes from another script; a lost release frees itself after 100 waits.
_HOLD_PAIR = ['', 'Bool TES4_held', 'Float TES4_heldAt', '', f'Function {REMOTE_HOLD}()', '  Int TES4_tries = 0',
              '  While TES4_held && TES4_tries < 100', '    Utility.WaitMenuMode(0.01)', '    TES4_tries += 1',
              '  EndWhile', '  TES4_held = True', '  TES4_heldAt = Utility.GetCurrentRealTime()', 'EndFunction', '',
              f'Function {REMOTE_RELEASE}()', '  TES4_held = False', 'EndFunction']

#: Set by a frame counter's add (once per owner pass), cleared when the pass runs.
_ADDED_AT = 'TES4_addedAt'


def _poll_counter_adds(text: str):
    """(owner, var) of each add of a plain number inside a GameMode block of `text`."""
    for block, body in _BLOCK_RE.findall(text):
        if block.lower() != 'gamemode':
            continue
        for m in ADD_RE.finditer(body):
            if _LITERAL_RE.match(body, m.end()):
                yield m.group(1), m.group(2).lower()


def index_adds(texts, own: set, scripts_of, adds: set, counters: set) -> None:
    """Fill `adds` with every (owner script, var) some text adds to, `counters` with those that GameMode blocks of
    two or more scripts add a plain number to (no timer); only owners among this plugin's `own` scripts.

    `scripts_of(name)` gives the lowercase script EditorIDs an owner name reaches. A master's script is left out:
    its compiled copy may predate the helper.
    """
    pollers = defaultdict(set)
    timers = {name.lower() for text in texts for name in _TIMER_RE.findall(text)}
    for i, text in enumerate(texts):
        for owner, var in ADD_RE.findall(text):
            scripts = scripts_of(owner)
            if scripts and scripts <= own:
                adds.update((s, var.lower()) for s in scripts)
        name = str((_NAME_RE.search(text) or [None, i])[1]).lower()
        for key in _poll_counter_adds(text):
            pollers[key].add(name)
    for (owner, var), names in pollers.items():
        scripts = scripts_of(owner)
        if len(names) > 1 and var not in timers and scripts and scripts <= own:
            counters.update((s, var) for s in scripts)


def remote_added(conv, tree, editor_id: str) -> list:
    """(property name, type, frame counter?) of each number variable another script adds to."""
    xref = conv.xref
    owner = (editor_id or '').lower()
    out = []
    for var in (tree.variables if tree and xref else ()):
        safe = safe_property_name(var.name)
        ptype = conv.sc.var_types.get(safe.lower(), 'Int')
        if ptype in ('Int', 'Float') and (owner, var.name.lower()) in xref.remote_adds:
            out.append((safe, ptype, (owner, var.name.lower()) in xref.frame_counters))
    return out


def _counted(added: list) -> bool:
    """Whether any of `remote_added`'s variables is a frame counter."""
    return any(counter for _safe, _type, counter in added)


def remote_adders(conv, tree, editor_id: str) -> list:
    """An add function per variable another script adds to (the read and the write as one step), the hold pair."""
    added = remote_added(conv, tree, editor_id)
    out = [f'Float {_ADDED_AT} = 0.0'] if _counted(added) else []
    stamp = [f'  If {_ADDED_AT} == 0.0', f'    {_ADDED_AT} = Utility.GetCurrentRealTime()', '  EndIf']
    for safe, ptype, counter in added:
        total = f'{safe} + amount' if ptype == 'Float' else f'({safe} + amount) as Int'
        out += ['', f'Function {REMOTE_ADD_PREFIX}{safe}(Float amount)', f'  {safe} = {total}',
                *(stamp if counter else []), 'EndFunction']
    return out + _HOLD_PAIR if added else out


def pass_waits(conv, tree, editor_id: str) -> list:
    """What the owner's poll pass waits out: a held run of writes into it, a frame counter's first add.

    See: docs/commentary/script_convert.md#remote-write-runs
    """
    added = remote_added(conv, tree, editor_id)
    waits = ['(TES4_held && TES4_passNow - TES4_heldAt < 1.0)'] if added else []
    if _counted(added):
        waits.append(f'({_ADDED_AT} > 0.0 && TES4_passNow - {_ADDED_AT} < {FRAME_SETTLE_SECS})')
    return waits


def pass_start(conv, tree, editor_id: str) -> list:
    """Lines a running pass starts with: it has seen every frame counter add so far."""
    return [f'  {_ADDED_AT} = 0.0'] if _counted(remote_added(conv, tree, editor_id)) else []
