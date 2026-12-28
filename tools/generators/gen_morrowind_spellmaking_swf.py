"""
Author the spellmaking window SWF and its layout header.

One window for every game's spellmaking: on the left the effects the player knows (or the spells already made), on
the right the effects of the spell being made, and under them the chosen effect's range, attribute or skill, a
bar each for magnitude, duration and area, and what it does. Drawn like the repair window (`gen_morrowind_repair_swf.py`), with every
string a field the plugin writes.

See: docs/commentary/tes_runtime_spellmaking.md#window
"""

import argparse
import os

from asset_convert.ui.menu_art import ICON_SETS, STYLES, menu_art
from asset_convert.ui.swf import place_object2
from tools.generators.gen_morrowind_chargen_swf import (button_caption, list_scroll, list_sprites, list_view,
                                                        origin)
from tools.generators.gen_morrowind_menu_swf import ALIGN_CENTER, ALIGN_RIGHT, embed_font, style_marker
from tools.generators.gen_morrowind_stats_swf import (BAR_COLORS, BLACK, cover, field, line_in, movie,
                                                      place_all, rect_lines, sprite)
from tools.generators.window_chrome import chrome_tags, window_panel

#: Where the plugin's copy of the layout is written, and the movie under Interface/.
HEADER_PATH = 'tes_runtime/legacy/spellmaking_layout.h'
SPELLMAKING_MOVIE = 'morrowind_spellmaking.swf'

ROW_H = 20
LIST_ROWS = 20
PARTS = 8
ABOUT_LINES = 3

#: The window in its own space: title, name box, the list on the left, the spell on the right.
WINDOW_W, WINDOW_H = 780, 560
TITLE = (8, 6, WINDOW_W - 16, 20)
NAME_LABEL = (12, 32, 56, 24)
NAME_BOX = (72, 32, 314, 24)
LEFT_HEADER = (12, 60, 370, 20)
LIST = (8, 82, 378, LIST_ROWS * ROW_H + 8)
RIGHT_X = 394
RIGHT_W = WINDOW_W - RIGHT_X - 8
RIGHT_HEADER = (RIGHT_X + 4, 60, RIGHT_W - 8, 20)
PARTS_BOX = (RIGHT_X, 82, RIGHT_W, PARTS * ROW_H + 8)
EDIT_BOX = (RIGHT_X, PARTS_BOX[1] + PARTS_BOX[3] + 6, RIGHT_W, 234)

#: The chosen effect's lines in its box: its name, its two choices, then a bar per number.
EDIT_LINES = ('EditName', 'EditRange', 'EditStat')
BARS = ('Magnitude', 'Duration', 'Area')
EDIT_ROW = 26
BAR_LABEL_W, BAR_W, BAR_H = 92, 176, 18
STEP_W, VALUE_W = 18, 52

#: The buttons, by the field their caption is, and the two lines of text beside them.
BUTTONS = {'Mode': (8, 502, 150, 24), 'Remove': (164, 502, 140, 24),
           'Create': (WINDOW_W - 188, 528, 86, 24), 'Cancel': (WINDOW_W - 94, 528, 86, 24)}
COST = (RIGHT_X, 502, RIGHT_W, 20)
MESSAGE = (12, 530, WINDOW_W - 212, 20)

#: Character ids: chrome, list scrollbar, the bar, its covers (2 each), fields.
CHAR_BMP, CHAR_LIST_FIRST, CHAR_BAR, CHAR_COVER_FIRST, CHAR_FIELD_FIRST = 20, 30, 40, 50, 200


def part_rect(row: int) -> tuple:
    """Row `row` of the spell's effects."""
    x, y, w, _h = PARTS_BOX
    return (x + 6, y + 4 + ROW_H * row, w - 12, ROW_H)


def edit_rect(row: int) -> tuple:
    """Line `row` of the chosen effect's box."""
    x, y, w, _h = EDIT_BOX
    return (x + 6, y + 6 + EDIT_ROW * row, w - 12, EDIT_ROW)


def bar_part(bar: int, left: int, width: int, height: int = EDIT_ROW) -> tuple:
    """A `width` px part of number `bar`'s line, `left` px in, centered on it."""
    x, y, _w, h = edit_rect(len(EDIT_LINES) + bar)
    return (x + left, y + (h - height) // 2, width, height)


def bar_rect(bar: int) -> tuple:
    """The bar itself, between its minus and plus."""
    return bar_part(bar, BAR_LABEL_W + STEP_W, BAR_W, BAR_H)


def about_rect(line: int) -> tuple:
    """Line `line` of what the chosen effect does, under its bars."""
    x, y, w, h = edit_rect(len(EDIT_LINES) + len(BARS) - 1)
    return (x, y + h + 6 + ROW_H * line, w, ROW_H)


def fill_rect(bar: int) -> tuple:
    """The tinted part of a bar, inside its box border."""
    x, y, w, h = bar_rect(bar)
    return (x + 2, y + 2, w - 4, h - 4)


def minus_rect(bar: int) -> tuple:
    """The step down, left of the bar."""
    return bar_part(bar, BAR_LABEL_W, STEP_W)


def plus_rect(bar: int) -> tuple:
    """The step up, right of the bar."""
    return bar_part(bar, BAR_LABEL_W + STEP_W + BAR_W, STEP_W)


def chrome(art):
    """The window's frame, boxes and buttons as one image."""
    panel = window_panel(art, WINDOW_W, WINDOW_H)
    for x, y, w, h in (NAME_BOX, LIST, PARTS_BOX, EDIT_BOX):
        panel.alpha_composite(art.compose_box(w, h), (x, y))
    for x, y, w, h in BUTTONS.values():
        panel.alpha_composite(art.compose_button(w, h), (x, y))
    return panel


def bar_tags(art, at: tuple, depth: int) -> list:
    """Each number's full bar, `Bar<i>`, and the cover over its unused part, `BarCover<i>`: 2 depths each."""
    part = sprite(CHAR_BAR, art.compose_stat_bar(BAR_W, BAR_H, BAR_COLORS[1]), '', bar_rect(0), at)
    sprite_id, _name, (left, top) = part[3]
    tags = part[:3]
    for bar in range(len(BARS)):
        tags.append(place_object2(depth=depth + bar, character_id=sprite_id, name=f'Bar{bar}',
                                  translate=(left, top + EDIT_ROW * bar)))
        tags += cover(CHAR_COVER_FIRST + 2 * bar, f'BarCover{bar}', fill_rect(bar), at, depth + len(BARS) + bar,
                      getattr(art, 'track', BLACK))
    return tags


def window_fields(art, at: tuple) -> list:
    """Every field as `(tag, instance_name)`."""
    ids = iter(range(CHAR_FIELD_FIRST, CHAR_FIELD_FIRST + 200))

    def text(name: str, rect: tuple, color: str = 'normal', **kwargs) -> tuple:
        """One single-line field."""
        return field(next(ids), line_in(rect), at, art.colors, color, **kwargs), name

    x, y, w, _h = list_view(LIST)
    out = [text('Title', TITLE, 'header', align=ALIGN_CENTER), text('NameLabel', NAME_LABEL),
           text('NameText', (NAME_BOX[0] + 6, NAME_BOX[1], NAME_BOX[2] - 12, NAME_BOX[3])),
           text('LeftHeader', LEFT_HEADER, 'header'), text('RightHeader', RIGHT_HEADER, 'header'),
           text('Cost', COST), text('Message', MESSAGE)]
    out += [text(f'Row{row}', (x, y + ROW_H * row, w, ROW_H)) for row in range(LIST_ROWS)]
    out += [text(f'Part{row}', part_rect(row)) for row in range(PARTS)]
    out += [text(name, edit_rect(row), 'header' if row == 0 else 'normal') for row, name in enumerate(EDIT_LINES)]
    out += [text(f'About{line}', about_rect(line)) for line in range(ABOUT_LINES)]
    for bar in range(len(BARS)):
        out += [text(f'BarLabel{bar}', bar_part(bar, 0, BAR_LABEL_W)),
                text(f'Minus{bar}', minus_rect(bar), align=ALIGN_CENTER),
                text(f'Plus{bar}', plus_rect(bar), align=ALIGN_CENTER),
                text(f'BarValue{bar}', bar_part(bar, BAR_LABEL_W + 2 * STEP_W + BAR_W, VALUE_W), align=ALIGN_RIGHT)]
    return out + [text(f'{name}Caption', button_caption(rect), align=ALIGN_CENTER)
                  for name, rect in BUTTONS.items()]


def spellmaking_window(art):
    """The spellmaking window movie."""
    at = origin(WINDOW_W, WINDOW_H)
    tags = chrome_tags(art, CHAR_BMP, chrome(art), at) + bar_tags(art, at, 2)
    tags += place_all(list_sprites(art, LIST, at, CHAR_LIST_FIRST), window_fields(art, at), 2 + 2 * len(BARS))
    return movie(tags + style_marker(art), embed_font(art))


def layout_header() -> str:
    """The plugin's copy of the layout, generated so nothing can disagree."""
    at = origin(WINDOW_W, WINDOW_H)
    lines = ['// GENERATED by tools/generators/gen_morrowind_spellmaking_swf.py.',
             '// Edit the generator, not this file.', '', '#pragma once', '',
             'namespace tesruntime::mw::spellmaking_layout {', '',
             f'constexpr int kRowH = {ROW_H};', f'constexpr int kListRows = {LIST_ROWS};',
             f'constexpr int kParts = {PARTS};', f'constexpr int kBars = {len(BARS)};',
             f'constexpr int kEditRow = {EDIT_ROW};', f'constexpr int kAboutLines = {ABOUT_LINES};']
    rects = {'ListView': list_view(LIST), 'ListScroll': list_scroll(LIST), 'Part0': part_rect(0),
             'EditRange': edit_rect(1), 'EditStat': edit_rect(2), 'BarFill0': fill_rect(0),
             'Minus0': minus_rect(0), 'Plus0': plus_rect(0), 'NameBox': NAME_BOX, **BUTTONS}
    for prefix, rect in rects.items():
        lines += rect_lines(prefix, rect, at)
    return '\n'.join(lines + ['', '}  // namespace tesruntime::mw::spellmaking_layout', ''])


def main() -> None:
    """CLI: write the movie and the plugin's layout header."""
    ap = argparse.ArgumentParser(description='Author the spellmaking window SWF.')
    ap.add_argument('--out', default='tes_runtime/morrowind/interface')
    ap.add_argument('--header', default=HEADER_PATH)
    ap.add_argument('--export-root', default='export')
    ap.add_argument('--style', choices=STYLES, default=None)
    ap.add_argument('--icons', choices=ICON_SETS, default=None)
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    path = os.path.join(args.out, SPELLMAKING_MOVIE)
    with open(path, 'wb') as fh:
        fh.write(spellmaking_window(menu_art(args.export_root, args.style, args.icons)).serialize(compress=True))
    print(f'wrote {path} ({os.path.getsize(path)} bytes)')
    with open(args.header, 'w', encoding='ascii', newline='\n') as fh:
        fh.write(layout_header())
    print(f'layout -> {args.header}')


if __name__ == '__main__':
    main()
