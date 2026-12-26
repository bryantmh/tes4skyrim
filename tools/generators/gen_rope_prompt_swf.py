"""Compose the key hints for Redguard's ropes, Interface/redguard_rope_prompt.swf, in the perks button's look.

The movie is one row, `Hints`, of `HINTS` hints: `Hint0` ... each two key icons (`Icon0`, `Icon1`), the text `Label`, and
for a key without an icon a drawn cap (`CapLeft`, `CapMiddle` and `CapRight`, so it widens to its key's name with its
corners round) with the name `Key`. The icons are Skyrim's own, imported from the player's `startmenu.swf` as the font
is, so no game art ships. LegacyRuntime (`redguard_rope_prompt.cpp`) picks them and sets the pieces side by side.

See: docs/commentary/tes4_export_redguard.md#rope-prompt
"""

from asset_convert.ui.swf import (TAG_SHOW_FRAME, Swf, Tag, define_bits_lossless2, define_shape3_bitmap_rects,
                                  define_sprite, do_action, drop_shadow, place_object2, place_object3, remove_object2)
from asset_convert.ui.ui_menus import premultiplied_argb
from tools.generators.gen_morrowind_menu_swf import ALIGN_LEFT, import_assets, import_font
from tools.generators.gen_morrowind_stats_swf import (BUTTON_INK, BUTTON_KEY_PX, BUTTON_LABEL_PX, BUTTON_SUPERSAMPLE,
                                                      button_text, movie, rounded)

#: The movie's name under Interface/, as LegacyRuntime loads it.
MOVIE = 'redguard_rope_prompt.swf'

#: Hints in the row, and the row's top on the stage: under the crosshair's prompt, over the health bar.
HINTS = 4
ROW_Y = 612

#: The key cap: its height, how wide each round end is, and the ends' overlap with the piece between them.
CAP_H = 26
CAP_END = 6
CAP_OVERLAP = 3
CAP_RGBA = (190, 190, 190, 255)

#: The texts' fields, wide enough for the longest key name and hint on one line.
KEY_RECT = (0, 0, 240, CAP_H)
LABEL_RECT = (0, 0, 400, CAP_H)
LABEL_RGB = (255, 255, 255)

#: The label's dark edge, readable over a bright wall: color, blur in pixels, strength.
SHADOW = ((0, 0, 0, 255), 3.0, 4.0)

#: Skyrim's movie with an icon for every key and button.
ICON_MOVIE = 'startmenu.swf'
#: Those a rope's control can be bound to: redguard_rope_prompt.cpp's kIcons, in this order (icon n is on frame 2 + n).
ICONS = (*'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789', 'Esc', 'Hyphen', 'Equal', 'Backspace', 'Tab', 'Bracketleft', 'Bracketright',
         'Enter', 'L-Ctrl', 'Semicolon', 'Quotesingle', 'Tilde', 'L-Shift', 'Backslash', 'Comma', 'Period', 'Slash', 'R-Shift',
         'NumPadMult', 'L-Alt', 'Space', 'CapsLock', 'F1', 'F2', 'F3', 'F4', 'F5', 'F6', 'F7', 'F8', 'F9', 'F10', 'F11', 'F12',
         'ScrollLock', 'NumPad9', 'NumPadMinus', 'NumPadPlus', 'NumPad0', 'NumPadDec', 'R-Ctrl', 'NumPadDivide', 'R-Alt',
         'Pause', 'Home', 'Up', 'PgUp', 'Left', 'Right', 'End', 'Down', 'PgDn', 'Insert', 'Delete', 'Mouse1', 'Mouse2',
         'Mouse3', 'Mouse4', 'Mouse5', 'Mouse6', 'Mouse7', 'Mouse8', 'Wheel', '360_A', '360_B', '360_X', '360_Y', '360_LB',
         '360_RB', '360_LT', '360_RT', '360_LS', '360_RS', '360_L3', '360_R3', '360_Start', '360_Back')
#: ActionScript bytecode: Stop, end of the actions.
STOP = bytes([0x07, 0x00])

#: Character ids: the cap's ends and middle (bitmap, shape, sprite each), the two texts, the hint, the row.
_CHAR_LEFT, _CHAR_MIDDLE, _CHAR_RIGHT = 20, 30, 40
_CHAR_KEY, _CHAR_LABEL, _CHAR_HINT, _CHAR_ROW, _CHAR_ICON, _CHAR_ICONS = 50, 51, 60, 61, 62, 100


def _cap_piece(first: int, image, width: int) -> list:
    """Bitmap, shape and sprite of a cap piece `width` wide, its origin at its top left."""
    return [define_bits_lossless2(first, *image.size, premultiplied_argb(image)),
            define_shape3_bitmap_rects(first + 1, [(first, 0, 0, width, CAP_H, image.size)]),
            define_sprite(first + 2, [place_object2(depth=1, character_id=first + 1)])]


def cap_tags() -> list:
    """The key cap's three pieces, cut from one rounded rectangle."""
    whole = rounded((0, 0, 4 * CAP_END, CAP_H), CAP_RGBA)
    end, (width, height) = CAP_END * BUTTON_SUPERSAMPLE, whole.size
    return [*_cap_piece(_CHAR_LEFT, whole.crop((0, 0, end, height)), CAP_END),
            *_cap_piece(_CHAR_MIDDLE, whole.crop((end, 0, 2 * end, height)), CAP_END),
            *_cap_piece(_CHAR_RIGHT, whole.crop((width - end, 0, width, height)), CAP_END)]


def icon_tags() -> list:
    """The icons' imports (Skyrim binds only the first name of a tag), and the clip with one on each frame from its second."""
    frames = [do_action(STOP)]
    for i in range(len(ICONS)):
        frames += [Tag(TAG_SHOW_FRAME, b''), *([remove_object2(i)] if i else []),
                   place_object2(depth=i + 1, character_id=_CHAR_ICONS + i)]
    return [*(import_assets(ICON_MOVIE, {_CHAR_ICONS + i: name}) for i, name in enumerate(ICONS)),
            define_sprite(_CHAR_ICON, frames)]


def rope_prompt_movie() -> Swf:
    """The hints' movie: `Hints` holding `Hint0` to `Hint3`."""
    tags = [*icon_tags(), *cap_tags(), button_text(_CHAR_KEY, KEY_RECT, BUTTON_KEY_PX, BUTTON_INK, ALIGN_LEFT),
            button_text(_CHAR_LABEL, LABEL_RECT, BUTTON_LABEL_PX, LABEL_RGB, ALIGN_LEFT)]
    tags.append(define_sprite(_CHAR_HINT, [
        place_object2(depth=1, character_id=_CHAR_MIDDLE + 2, name='CapMiddle', translate=(CAP_OVERLAP, 0)),
        place_object2(depth=2, character_id=_CHAR_LEFT + 2, name='CapLeft'),
        place_object2(depth=3, character_id=_CHAR_RIGHT + 2, name='CapRight'),
        place_object2(depth=4, character_id=_CHAR_KEY, name='Key', translate=(0, 1)),
        place_object3(5, _CHAR_LABEL, 'Label', [drop_shadow(*SHADOW)]),
        place_object2(depth=6, character_id=_CHAR_ICON, name='Icon0'),
        place_object2(depth=7, character_id=_CHAR_ICON, name='Icon1')]))
    tags.append(define_sprite(_CHAR_ROW, [place_object2(depth=i + 1, character_id=_CHAR_HINT, name=f'Hint{i}')
                                          for i in range(HINTS)]))
    tags.append(place_object2(depth=1, character_id=_CHAR_ROW, name='Hints', translate=(0, ROW_Y)))
    return movie(tags, import_font())
