"""A poll pass's elapsed time is counted once by each timer, also by one the pass resets and advances again.

See: docs/commentary/script_convert.md#a-pass-counts-once-per-timer
"""

import re

#: `X = ...` on a line of its own, X a variable of the script itself.
_ASSIGN = re.compile(r'^(\s*)(\w+) = (.*)$')

#: The seconds since the last pass, as the poll's prologue measures them.
_ELAPSED = 'TES4_SecondsPassed'


def count_once(blocks: list) -> list:
    """`blocks` (a poll pass's emitted statements) with a share of the elapsed time per chained timer.

    A timer is chained when the pass can advance it below a line that sets it.
    Its share is the whole elapsed time until that line, then nothing: the
    time went by before the reset.
    """
    lines = '\n'.join(blocks).split('\n')
    found = [_ASSIGN.match(line) for line in lines]
    last_advance = {m[2].lower(): i for i, m in enumerate(found) if m and _ELAPSED in m[3]}
    chained = {}
    for i, m in enumerate(found):
        if m and _ELAPSED not in m[3] and i < last_advance.get(m[2].lower(), 0):
            chained.setdefault(m[2].lower(), f'TES4_Elapsed_{m[2]}')
    if not chained:
        return blocks
    out = [f'  Float {share} = {_ELAPSED}' for share in chained.values()]
    for line, m in zip(lines, found):
        share = chained.get(m[2].lower()) if m else None
        if share and _ELAPSED in m[3]:
            out.append(line.replace(_ELAPSED, share))
        else:
            out += [line, f'{m[1]}{share} = 0.0'] if share else [line]
    return out
