"""
Author the repair window SWF and its layout header.

One movie for both of Morrowind's repair windows: OpenMW's `openmw_repair.layout` (mending your own gear with a tool)
and `openmw_merchantrepair.layout` (buying repairs). Each row is a worn weapon: its name, the condition bar with its
points, and on the right what mends it or the seller's price. Drawn like the class menu
(`gen_morrowind_chargen_swf.py`), with every string a field the plugin writes.

See: docs/commentary/tes_runtime_condition.md#repair-window
"""

import argparse
import os

from asset_convert.ui.menu_art import ICON_SETS, STYLES, menu_art
from asset_convert.ui.swf import place_object2
from tools.generators.gen_morrowind_chargen_swf import (compose, list_scroll, list_sprites, list_view, ok_field,
                                                        origin)
from tools.generators.gen_morrowind_menu_swf import ALIGN_CENTER, ALIGN_RIGHT, embed_font, style_marker
from tools.generators.gen_morrowind_stats_swf import (BAR_COLORS, BLACK, bar_number, cover, field,
                                                      line_in, movie, outline_script, place_all, rect_lines, sprite)
from tools.generators.window_chrome import chrome_tags

#: Where the plugin's copy of the layout is written, and the movie under Interface/.
HEADER_PATH = 'tes_runtime/legacy/repair_layout.h'
REPAIR_MOVIE = 'morrowind_repair.swf'

#: A row's height and the rows the list shows.
ROW_H = 22
LIST_ROWS = 10

#: The window, and its title, its question and its list, in window space.
WINDOW_W = 520
TITLE = (8, 6, WINDOW_W - 16, 20)
QUESTION = (12, 28, WINDOW_W - 24, 20)
LIST = (8, 50, WINDOW_W - 16, LIST_ROWS * ROW_H + 8)

#: The button at the bottom right, and the line beside it: the gold, or the tool's quality and uses.
OK = (WINDOW_W - 88, LIST[1] + LIST[3] + 8, 80, 24)
FOOTER = (12, OK[1], WINDOW_W - 112, 24)
WINDOW_H = OK[1] + OK[3] + 8

#: A row's parts, from its left edge: the name, the bar, and the means or price.
NAME_W = 236
BAR = (240, 130, 18)
MEANS_X = BAR[0] + BAR[1] + 8

#: Character ids: chrome, list scrollbar, the bar, its covers (2 each), fields.
CHAR_BMP = 20
CHAR_LIST_FIRST = 30
CHAR_BAR = 40
CHAR_COVER_FIRST = 50
CHAR_FIELD_FIRST = 200


def row_part(row: int, left: int, width: int, height: int = ROW_H) -> tuple:
    """A `width` px part of list row `row` starting `left` px in, centered on the row."""
    x, y, _w, _h = list_view(LIST)
    return (x + left, y + ROW_H * row + (ROW_H - height) // 2, width, height)


def bar_rect(row: int) -> tuple:
    """Row `row`'s condition bar."""
    return row_part(row, *BAR)


def fill_rect(row: int) -> tuple:
    """The tinted part of a bar, inside its box border."""
    x, y, w, h = bar_rect(row)
    return (x + 2, y + 2, w - 4, h - 4)


def bar_tags(art, at: tuple, depth: int) -> list:
    """Each row's full bar, `Bar<r>`, and the cover over its worn part, `BarCover<r>`: 2 * LIST_ROWS depths."""
    part = sprite(CHAR_BAR, art.compose_stat_bar(BAR[1], BAR[2], BAR_COLORS[0]), '', bar_rect(0), at)
    sprite_id, _name, (left, top) = part[3]
    tags = part[:3]
    for row in range(LIST_ROWS):
        tags.append(place_object2(depth=depth + row, character_id=sprite_id, name=f'Bar{row}',
                                  translate=(left, top + ROW_H * row)))
        tags += cover(CHAR_COVER_FIRST + 2 * row, f'BarCover{row}', fill_rect(row), at, depth + LIST_ROWS + row,
                      getattr(art, 'track', BLACK))
    return tags


def repair_fields(art, at: tuple) -> list:
    """Every field as `(tag, instance_name)`, a bar's points with their outline."""
    colors, (rgb, filters) = art.colors, bar_number(art)
    ids = iter(range(CHAR_FIELD_FIRST, CHAR_FIELD_FIRST + 100))
    out = [(field(next(ids), line_in(TITLE), at, colors, 'header', ALIGN_CENTER), 'Title'),
           (field(next(ids), line_in(QUESTION), at, colors), 'Question'),
           (field(next(ids), line_in(FOOTER), at, colors), 'Footer')]
    means_w = list_view(LIST)[2] - MEANS_X
    for row in range(LIST_ROWS):
        out += [(field(next(ids), line_in(row_part(row, 0, NAME_W)), at, colors), f'Row{row}'),
                (field(next(ids), line_in(bar_rect(row)), at, colors, align=ALIGN_CENTER, rgb=rgb), f'Points{row}',
                 filters),
                (field(next(ids), line_in(row_part(row, MEANS_X, means_w)), at, colors, align=ALIGN_RIGHT),
                 f'Means{row}')]
    return out + ok_field(ids, OK, at, colors)


def repair_window(art):
    """The repair window movie."""
    at = origin(WINDOW_W, WINDOW_H)
    tags = chrome_tags(art, CHAR_BMP, compose(art, (WINDOW_W, WINDOW_H), [LIST], OK), at)
    tags += bar_tags(art, at, 2)
    tags += place_all(list_sprites(art, LIST, at, CHAR_LIST_FIRST), repair_fields(art, at), 2 + 2 * LIST_ROWS)
    tags += outline_script(art, tuple(f'Points{row}' for row in range(LIST_ROWS)))
    return movie(tags + style_marker(art), embed_font(art))


def layout_header() -> str:
    """The plugin's copy of the layout, generated so nothing can disagree."""
    at = origin(WINDOW_W, WINDOW_H)
    lines = ['// GENERATED by tools/generators/gen_morrowind_repair_swf.py.',
             '// Edit the generator, not this file.', '', '#pragma once', '',
             'namespace tesruntime::mw::repair_layout {', '',
             f'constexpr int kRowH = {ROW_H};', f'constexpr int kListRows = {LIST_ROWS};',
             f'constexpr int kNameW = {NAME_W};']
    for prefix, rect in (('ListView', list_view(LIST)), ('ListScroll', list_scroll(LIST)), ('Ok', OK),
                         ('BarFill', fill_rect(0))):
        lines += rect_lines(prefix, rect, at)
    return '\n'.join(lines + ['', '}  // namespace tesruntime::mw::repair_layout', ''])


def main() -> None:
    """CLI: write the movie and the plugin's layout header."""
    ap = argparse.ArgumentParser(description='Author the repair window SWF.')
    ap.add_argument('--out', default='tes_runtime/morrowind/interface')
    ap.add_argument('--header', default=HEADER_PATH)
    ap.add_argument('--export-root', default='export')
    ap.add_argument('--style', choices=STYLES, default=None)
    ap.add_argument('--icons', choices=ICON_SETS, default=None)
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    path = os.path.join(args.out, REPAIR_MOVIE)
    with open(path, 'wb') as fh:
        fh.write(repair_window(menu_art(args.export_root, args.style, args.icons)).serialize(compress=True))
    print(f'wrote {path} ({os.path.getsize(path)} bytes)')
    with open(args.header, 'w', encoding='ascii', newline='\n') as fh:
        fh.write(layout_header())
    print(f'layout -> {args.header}')


if __name__ == '__main__':
    main()
