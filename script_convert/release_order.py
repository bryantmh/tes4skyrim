"""Statements whose order Oblivion did not feel, because a block ran within one frame.

See: docs/commentary/script_convert.md#setrestrained-is-restrained
See: docs/commentary/script_convert.md#a-greeting-follows-its-stage
See: docs/commentary/script_convert.md#the-others-arrive-with-the-player
"""
import re

#: A converted release: `TES4Polyfill.SetRestrained(<ref>, false, <list>)`.
_RELEASE = re.compile(r'^(?P<pad>\s*)TES4Polyfill\.SetRestrained\((?P<ref>[^,]+), false, (?P<held>\w+)\)\s*$')
#: A converted AddScriptPackage call on a reference.
_ADD = re.compile(r'^\s*TES4Polyfill\.AddScriptPackage\((?P<ref>[^,]+), (?P<rest>.*)\)\s*$')
#: A converted `StartConversation Player`.
_GREET = re.compile(r'\s*TES4Polyfill\.(?:Force|Polled)Greet\(')
#: A converted MoveTo of anyone but the player: `TES4Polyfill.MoveTo(<ref>, <arguments>)`.
_MOVE = re.compile(r'^(?P<pad>\s*)TES4Polyfill\.MoveTo\((?P<ref>[^,]+), (?P<rest>.*)\)\s*$')
#: A converted MoveTo of the player.
_PLAYER_MOVE = re.compile(r'\b(?:Game\.GetPlayer\(\)|Player|PlayerRef)\.MoveTo\(')
#: A statement that ends a straight run of statements.
_FLOW = re.compile(r'\s*(If|ElseIf|Else|EndIf|While|EndWhile|Return|EndEvent|EndFunction)\b', re.I)


def release_into_package(lines: list) -> list:
    """`lines` with each release directly followed by an AddScriptPackage on the same actor merged.

    Oblivion ran both in one frame, so the freed actor's first package was the
    script's; the merged call holds its AI off while both change.
    """
    out, i = [], 0
    while i < len(lines):
        release = _RELEASE.match(lines[i])
        add = _ADD.match(lines[i + 1]) if release and i + 1 < len(lines) else None
        if add and release.group('ref').strip() == add.group('ref').strip():
            out.append(f"{release.group('pad')}TES4Polyfill.ReleaseIntoPackage({release.group('ref')}, "
                       f"{add.group('rest')}, {release.group('held')})")
            i += 2
            continue
        out.append(lines[i])
        i += 1
    return out


def arrive_with_player(lines: list) -> list:
    """`lines` with everyone moved in the straight run before a MoveTo of the player put back after it.

    See: docs/commentary/script_convert.md#the-others-arrive-with-the-player
    """
    out, moved = [], {}
    for line in lines:
        out.append(line)
        move = _MOVE.match(line)
        if move:
            moved[move.group('ref')] = f"{move.group('pad')}TES4Polyfill.PutBack({move.group('ref')}, {move.group('rest')})"
        elif _PLAYER_MOVE.search(line):
            out += moved.values()
            moved = {}
        elif _FLOW.match(line):
            moved = {}
    return out


def greet_after_stage(lines: list) -> list:
    """`lines` with each ForceGreet moved behind the last SetStage of the straight run of statements after it.

    Oblivion opened the conversation after the block, at the stage the block had set.
    """
    out = list(lines)
    for i in reversed(range(len(out))):
        if not _GREET.match(out[i]):
            continue
        end = next((j for j in range(i + 1, len(out)) if _FLOW.match(out[j])), len(out))
        last = max((j for j in range(i + 1, end) if 'SetStage(' in out[j]), default=i)
        out.insert(last, out.pop(i))
    return out
