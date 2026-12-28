"""The control codes Oblivion's and Fallout's texts carry, spelled as Skyrim's default keys.

`&sUActnJump;` is an instruction ("press Space") and `&-sUActnJump;` the key alone ("Space"); the source games fill in
the player's binding. See: docs/commentary/tes5_import_quest.md#control-codes
"""

import re

#: code -> (verb, key): the instruction is both, the key alone the second.
_ACTIONS = {
    'forward':   ('press', 'W'),
    'back':      ('press', 'S'),
    'sldleft':   ('press', 'A'),
    'sldright':  ('press', 'D'),
    'run':       ('hold', 'Shift'),
    'togglerun': ('press', 'Caps Lock'),
    'activate':  ('press', 'E'),
    'grab':      ('hold', 'E'),
    'menumode':  ('press', 'Tab'),
    'rdyitem':   ('press', 'R'),
    'use':       ('click the', 'left mouse button'),
    'block':     ('click the', 'right mouse button'),
    'cast':      ('click the', 'right mouse button'),
    'crouch':    ('press', 'Ctrl'),
    'jump':      ('press', 'Space'),
    'togglepov': ('press', 'F'),
    'vats':      ('press', 'V'),
}

#: A named button or device: always its name alone.
_BUTTONS = {
    'sdevicemouse':      'Mouse',
    'smouseleftbutton':  'Left mouse button',
    'smouserightbutton': 'Right mouse button',
    'skbe':              'E',
    'skbf':              'F',
    'skbspace':          'Space',
    'sxbabtn':           'A',
    'sxbbbtn':           'B',
    'sxbxbtn':           'X',
    'sxbdpad':           'D-pad',
    'sxbdpadup':         'D-pad up',
    'sxblstick':         'Left stick',
    'sxbrstick':         'Right stick',
    'sxblthumb':         'Left stick button',
    'sxbrthumb':         'Right stick button',
    'sxbrbumper':        'Right bumper',
}
_CODE_RE = re.compile(r'&(-?)(\w+);')


def _spelled(match) -> str:
    """The words for one code; a code nobody names stays as written."""
    name = match.group(2).lower()
    verb, key = _ACTIONS.get(name.removeprefix('suactn'), ('', ''))
    if not key:
        return _BUTTONS.get(name, match.group(0))
    return key[0].upper() + key[1:] if match.group(1) else f'{verb} {key}'


def expand_control_tokens(text: str) -> str:
    """`text` with every control code spelled out."""
    return _CODE_RE.sub(_spelled, text) if text and '&' in text else text
