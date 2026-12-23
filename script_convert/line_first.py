"""A greeting said in the block that starts a fight is asked for before the fight.

See: docs/commentary/script_convert.md#a-greeting-comes-before-the-fight
"""
import re

_GREETING = re.compile(r'^(?P<pad>\s*)TES4Polyfill\.SayGreeting\(')
#: A call that can start a fight.
_FIGHT = re.compile(r'TES4Polyfill\.(ForceCombat\w*|SetAggression)\(|\.StartCombat\(|\.SetGhost\((0|false)\)', re.IGNORECASE)
_CONTROL = re.compile(r'^\s*(If|ElseIf|Else|EndIf|While|EndWhile|Return|Event|Function)\b', re.IGNORECASE)


def _block_start(lines: list, pad: str) -> int:
    """Index in `lines` where the straight run of calls indented by `pad` that ends them begins."""
    at = len(lines)
    while at and lines[at - 1].startswith(pad) and not _CONTROL.match(lines[at - 1]):
        at -= 1
    return at


def greeting_before_fight(lines: list) -> list:
    """`lines` with the calls that start a fight moved below a greeting said later in the same straight run."""
    out = []
    for line in lines:
        said = _GREETING.match(line)
        out.append(line)
        if not said:
            continue
        start = _block_start(out[:-1], said['pad'])
        run = out[start:-1]
        fights = [call for call in run if _FIGHT.search(call)]
        out[start:] = [call for call in run if not _FIGHT.search(call)] + [line] + fights
    return out
