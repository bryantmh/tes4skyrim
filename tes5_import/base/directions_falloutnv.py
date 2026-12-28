"""Fallout's directions to the voice actor, written in braces inside a line and never shown to the player.

See: docs/commentary/tes5_import_dialogue.md#fallout-directions
"""

#: The fields the game takes them out of, by record type: a line's words and what the player may say.
_SHOWN = {'INFO': ('.ResponseText', 'RNAM'), 'DIAL': ('FULL',)}


def without_directions(text: str) -> str:
    """`text` less what stands in braces, nested ones and a stray closing one included."""
    kept, depth = [], 0
    for char in text:
        if char == '{':
            depth += 1
        elif char == '}':
            depth = max(depth - 1, 0)
        elif not depth:
            kept.append(char)
    return ''.join(kept)


def hide_directions(records: list) -> None:
    """Take the directions out of every line and prompt.

    A line of nothing else is one space, since its sound still plays; a topic named by nothing else keeps its name.
    """
    for rec in records:
        fields = _SHOWN.get(rec.get('Signature'))
        if not fields:
            continue
        for key in [k for k, value in rec.items() if k.endswith(fields) and isinstance(value, str) and '{' in value]:
            shown = without_directions(rec[key])
            if shown.strip() or key != 'FULL':
                rec[key] = shown if shown.strip() else ' '
