"""
Author FalloutRuntime's terminal screen, Interface/fallout_terminal.swf.

A standalone movie loaded through the shared CustomMenu (common/custom_menu.cpp),
like MorrowindRuntime's windows. It carries NO ActionScript and no art: a
dark screen, Fallout's green text in Skyrim's own console face (imported from
gfxfontlib.swf, so nothing is shipped), and named fields and bars the plugin
fills, moves and colors. Every position is also written to a C++ header the
plugin includes, so a click is resolved against the numbers the movie was
drawn from.

The layout follows the game's ComputersMenu: two header lines and the server
line centered at the top, the welcome text, the `> ` item lines (the one under
the cursor drawn inverted on a green bar), a result line and the prompt.
See: docs/commentary/tes_runtime_terminals.md#what-the-screen-does
"""

import argparse
import os
import struct

from PIL import Image

from asset_convert.ui.swf import (Swf, Tag, define_bits_lossless2, define_shape3_bitmap_rects,
                                  define_sprite, pack_rect, place_object2)
from asset_convert.ui.ui_menus import premultiplied_argb
from tools.generators.gen_morrowind_menu_swf import (ALIGN_CENTER, ALIGN_LEFT, CHAR_FONT,
                                                     STAGE_H, STAGE_W, TAG_END,
                                                     TAG_FILE_ATTRIBUTES,
                                                     TAG_SET_BACKGROUND_COLOR,
                                                     TAG_SHOW_FRAME, TWIP,
                                                     define_edit_text, import_font)

#: The movie's file name, as the plugin loads it (LoadMovie adds the extension).
MOVIE = 'fallout_terminal.swf'

#: Skyrim's console face: the closest the game ships to a terminal's.
FONT = '$ConsoleFont'

#: Authored colors measured to display as Fallout 3's terminal green and near-black (tes_runtime_terminals.md).
GREEN = (14, 132, 64)
SCREEN_RGBA = (1, 3, 2, 255)

#: Where the stage-sized dark screen is placed again beside the stage, for screens past 16:9 (wide-screens doc).
SCREEN_OFFSETS = (2 - STAGE_W, STAGE_W - 2)

#: The text column, and the pixel height of one text line.
TEXT_X, TEXT_W = 150, 980
LINE_H = 26
FONT_HEIGHT = 20 * TWIP

#: The header lines (two of sComputersHeader, then the server), each one line.
HEADER_Y = (36, 62, 88)

#: The welcome text, and a displayed note (the note scrolls in its own taller field).
BODY_Y, BODY_H = 132, 200
NOTE_Y, NOTE_H = 132, 470

#: Item lines kept in the movie; the plugin scrolls a longer menu through them.
ITEM_ROWS = 16

#: The result line and the prompt.
RESULT_Y = 612
PROMPT_Y = 646

#: Character ids: the screen's bitmap and shape, the bar's bitmap, shape and sprite, then one per field.
CHAR_SCREEN_BMP, CHAR_SCREEN, CHAR_BAR_BMP, CHAR_BAR_SHAPE, CHAR_BAR = 1, 2, 4, 5, 6

#: Side of the one-color bitmaps the fills stretch (a solid vector fill rendered off-color in game).
SWATCH = 4
CHAR_HEADER_FIRST = 20
CHAR_BODY, CHAR_NOTE, CHAR_RESULT, CHAR_PROMPT = 30, 31, 32, 33
CHAR_ITEM_FIRST = 40

#: Instance names, which is how the plugin reaches every field and bar.
FIELD_HEADER = 'Header'
FIELD_BODY = 'Body'
FIELD_NOTE = 'Note'
FIELD_RESULT = 'Result'
FIELD_PROMPT = 'Prompt'
FIELD_ITEM = 'Item'
SPRITE_BAR = 'Bar'

#: Where the plugin's copy of the layout is written.
HEADER_PATH = 'tes_runtime/fallout/terminal_layout.h'

# ---------------------------------------------------------------------------
# The hacking screen. See: docs/commentary/tes_runtime_terminals.md#hacking
# ---------------------------------------------------------------------------

#: Header lines: sHackingHeader, the warning line, the attempts line.
HACK_HEAD_Y = (36, 62, 114)
#: The grid: two columns of 17 rows of an address and 12 one-character cells at a fixed pitch.
HACK_GRID_Y = 166
HACK_ROWS, HACK_COLS, HACK_ROW_CHARS = 17, 2, 12
HACK_CELL_W = 17
HACK_ADDR_W = 84
HACK_COL_X = (TEXT_X, 470)
#: The log column at the right, one line per grid row.
HACK_LOG_X, HACK_LOG_W = 800, TEXT_X + TEXT_W - 800
#: sHackingLockout3 and sHackingLockout4, centered.
HACK_LOCKED_Y = (300, 340)
CHAR_HACK_CELL, CHAR_HACK_ADDR, CHAR_HACK_LOG, CHAR_HACK_HEAD, CHAR_HACK_LOCKED = 200, 201, 202, 203, 204
CHAR_HACK_BAR_BMP, CHAR_HACK_BAR_SHAPE, CHAR_HACK_BAR = 205, 206, 207
FIELD_HACK_CELL, FIELD_HACK_ADDR, FIELD_HACK_LOG = 'HackCell', 'HackAddr', 'HackLog'
FIELD_HACK_HEAD, FIELD_HACK_LOCKED, SPRITE_HACK_BAR = 'HackHead', 'HackLocked', 'HackBar'
#: Where a hidden bar waits, off the stage and past the screen's bleed.
HACK_BAR_PARKED_X = -2000
#: The attempt blocks after the attempts line (the face has no block glyph): most shown, size, pitch.
HACK_BLOCKS, HACK_BLOCK_W, HACK_BLOCK_H, HACK_BLOCK_PITCH = 10, 12, 18, 20
CHAR_HACK_BLOCK_BMP, CHAR_HACK_BLOCK_SHAPE, CHAR_HACK_BLOCK = 208, 209, 210
SPRITE_HACK_BLOCK = 'HackBlock'


# ---------------------------------------------------------------------------
# The movie
# ---------------------------------------------------------------------------


def _field(char: int, y: int, h: int, align: int = ALIGN_LEFT, html: bool = False) -> Tag:
    """A green dynamic text field across the text column."""
    return define_edit_text(char, TEXT_X, y, TEXT_W, h, '', '', font_id=CHAR_FONT,
                            rgb=GREEN, height=FONT_HEIGHT, align=align, html=html)


def fill_rect(bitmap: int, shape: int, rect: tuple, rgba: tuple) -> list:
    """A rectangle in one color: a small bitmap of it, stretched by a shape."""
    swatch = premultiplied_argb(Image.new('RGBA', (SWATCH, SWATCH), rgba))
    return [define_bits_lossless2(bitmap, SWATCH, SWATCH, swatch),
            define_shape3_bitmap_rects(shape, [(bitmap,) + tuple(rect) + ((SWATCH, SWATCH),)])]


def _fields() -> list:
    """(tag, depth, char, name) of every field, header first."""
    out = [(_field(CHAR_HEADER_FIRST + i, y, LINE_H, ALIGN_CENTER), CHAR_HEADER_FIRST + i,
            f'{FIELD_HEADER}{i}') for i, y in enumerate(HEADER_Y)]
    out += [(_field(CHAR_BODY, BODY_Y, BODY_H), CHAR_BODY, FIELD_BODY),
            (_field(CHAR_NOTE, NOTE_Y, NOTE_H), CHAR_NOTE, FIELD_NOTE),
            (_field(CHAR_RESULT, RESULT_Y, LINE_H), CHAR_RESULT, FIELD_RESULT),
            (_field(CHAR_PROMPT, PROMPT_Y, LINE_H), CHAR_PROMPT, FIELD_PROMPT)]
    out += [(_field(CHAR_ITEM_FIRST + i, BODY_Y + BODY_H + i * LINE_H, LINE_H, html=True), CHAR_ITEM_FIRST + i,
             f'{FIELD_ITEM}{i}') for i in range(ITEM_ROWS)]
    return out


def _hack_cell_x(col: int, i: int) -> int:
    """The left edge of character `i` of a row in column `col`."""
    return HACK_COL_X[col] + HACK_ADDR_W + i * HACK_CELL_W


def _hack_field(char: int, w: int, align: int = ALIGN_LEFT, html: bool = False) -> Tag:
    """A one-line green field defined at the origin, placed wherever it is used."""
    return define_edit_text(char, 0, 0, w, LINE_H, '', '', font_id=CHAR_FONT, rgb=GREEN,
                            height=FONT_HEIGHT, align=align, html=html)


def _hack_defs() -> list:
    """The hacking layer's field and bar characters."""
    return [_hack_field(CHAR_HACK_CELL, HACK_CELL_W, ALIGN_CENTER, html=True),
            _hack_field(CHAR_HACK_ADDR, HACK_ADDR_W), _hack_field(CHAR_HACK_LOG, HACK_LOG_W),
            _hack_field(CHAR_HACK_HEAD, TEXT_W), _hack_field(CHAR_HACK_LOCKED, TEXT_W, ALIGN_CENTER),
            *fill_rect(CHAR_HACK_BAR_BMP, CHAR_HACK_BAR_SHAPE, (0, 0, HACK_CELL_W, LINE_H), GREEN + (255,)),
            define_sprite(CHAR_HACK_BAR, [place_object2(depth=1, character_id=CHAR_HACK_BAR_SHAPE)]),
            *fill_rect(CHAR_HACK_BLOCK_BMP, CHAR_HACK_BLOCK_SHAPE, (0, 0, HACK_BLOCK_W, HACK_BLOCK_H), GREEN + (255,)),
            define_sprite(CHAR_HACK_BLOCK, [place_object2(depth=1, character_id=CHAR_HACK_BLOCK_SHAPE)])]


def _hack_places(depth: int) -> list:
    """Every hacking piece placed from `depth` up: bars (parked), then the fields over them."""
    rows = [(col, row) for col in range(HACK_COLS) for row in range(HACK_ROWS)]
    places = [(CHAR_HACK_BAR, f'{SPRITE_HACK_BAR}{n}', (HACK_BAR_PARKED_X, 0)) for n in range(len(rows))]
    places += [(CHAR_HACK_BLOCK, f'{SPRITE_HACK_BLOCK}{n}', (HACK_BAR_PARKED_X, 0)) for n in range(HACK_BLOCKS)]
    places += [(CHAR_HACK_ADDR, f'{FIELD_HACK_ADDR}{n}', (HACK_COL_X[col], HACK_GRID_Y + row * LINE_H))
               for n, (col, row) in enumerate(rows)]
    places += [(CHAR_HACK_CELL, f'{FIELD_HACK_CELL}{n * HACK_ROW_CHARS + i}',
                (_hack_cell_x(col, i), HACK_GRID_Y + row * LINE_H))
               for n, (col, row) in enumerate(rows) for i in range(HACK_ROW_CHARS)]
    places += [(CHAR_HACK_LOG, f'{FIELD_HACK_LOG}{row}', (HACK_LOG_X, HACK_GRID_Y + row * LINE_H))
               for row in range(HACK_ROWS)]
    places += [(CHAR_HACK_HEAD, f'{FIELD_HACK_HEAD}{i}', (TEXT_X, y)) for i, y in enumerate(HACK_HEAD_Y)]
    places += [(CHAR_HACK_LOCKED, f'{FIELD_HACK_LOCKED}{i}', (TEXT_X, y)) for i, y in enumerate(HACK_LOCKED_Y)]
    return [place_object2(depth=depth + k, character_id=char, name=name, translate=at)
            for k, (char, name, at) in enumerate(places)]


def terminal_movie() -> Swf:
    """The terminal screen: the dark stage, the item bars, then every field over them."""
    tags = [Tag(TAG_FILE_ATTRIBUTES, struct.pack('<I', 0)),
            Tag(TAG_SET_BACKGROUND_COLOR, bytes(SCREEN_RGBA[:3])),
            import_font(FONT),
            *fill_rect(CHAR_SCREEN_BMP, CHAR_SCREEN, (0, 0, STAGE_W, STAGE_H), SCREEN_RGBA),
            place_object2(depth=1, character_id=CHAR_SCREEN, name='Screen'),
            *[place_object2(depth=2 + n, character_id=CHAR_SCREEN, translate=(x, 0))
              for n, x in enumerate(SCREEN_OFFSETS)],
            *fill_rect(CHAR_BAR_BMP, CHAR_BAR_SHAPE, (0, 0, TEXT_W, LINE_H), GREEN + (255,)),
            define_sprite(CHAR_BAR, [place_object2(depth=1, character_id=CHAR_BAR_SHAPE)])]
    tags += [place_object2(depth=10 + i, character_id=CHAR_BAR, name=f'{SPRITE_BAR}{i}',
                           translate=(TEXT_X, BODY_Y + BODY_H + i * LINE_H)) for i in range(ITEM_ROWS)]
    for depth, (tag, char, name) in enumerate(_fields(), start=100):
        tags += [tag, place_object2(depth=depth, character_id=char, name=name)]
    tags += _hack_defs() + _hack_places(1000)
    tags += [Tag(TAG_SHOW_FRAME, b''), Tag(TAG_END, b'')]
    return Swf(version=9, frame_size=pack_rect(0, STAGE_W * TWIP, 0, STAGE_H * TWIP),
               framerate=(24 << 8), framecount=1, tags=tags)


def layout_header() -> str:
    """The C++ header carrying the layout and instance names the plugin reads."""
    rows = [('kTextX', TEXT_X), ('kTextW', TEXT_W), ('kLineH', LINE_H), ('kBodyY', BODY_Y),
            ('kBodyH', BODY_H), ('kItemRows', ITEM_ROWS), ('kHackGridY', HACK_GRID_Y),
            ('kHackRows', HACK_ROWS), ('kHackCols', HACK_COLS), ('kHackRowChars', HACK_ROW_CHARS),
            ('kHackCellW', HACK_CELL_W), ('kHackCol0X', _hack_cell_x(0, 0)), ('kHackCol1X', _hack_cell_x(1, 0)),
            ('kHackBarParkedX', HACK_BAR_PARKED_X), ('kHackHeadLines', len(HACK_HEAD_Y)),
            ('kHackLockedLines', len(HACK_LOCKED_Y)), ('kHackBlocks', HACK_BLOCKS),
            ('kHackBlockPitch', HACK_BLOCK_PITCH), ('kHackBlockY', HACK_HEAD_Y[2] + (LINE_H - HACK_BLOCK_H) // 2),
            ('kHackHeadX', TEXT_X)]
    names = [('kFieldHeader', FIELD_HEADER), ('kFieldBody', FIELD_BODY), ('kFieldNote', FIELD_NOTE),
             ('kFieldResult', FIELD_RESULT), ('kFieldPrompt', FIELD_PROMPT),
             ('kFieldItem', FIELD_ITEM), ('kSpriteBar', SPRITE_BAR), ('kFieldHackCell', FIELD_HACK_CELL),
             ('kFieldHackAddr', FIELD_HACK_ADDR), ('kFieldHackLog', FIELD_HACK_LOG),
             ('kFieldHackHead', FIELD_HACK_HEAD), ('kFieldHackLocked', FIELD_HACK_LOCKED),
             ('kSpriteHackBar', SPRITE_HACK_BAR), ('kSpriteHackBlock', SPRITE_HACK_BLOCK)]
    out = ['// GENERATED by tools/generators/gen_fallout_terminal_swf.py.',
           '// Edit the generator, not this file.', '', '#pragma once', '',
           'namespace tesruntime::fallout::layout {', '']
    out += [f'constexpr int {name} = {value};' for name, value in rows]
    out += [f'constexpr const char* {name} = "_root.{value}";' for name, value in names]
    out += [f'constexpr unsigned kGreen = 0x{GREEN[0]:02X}{GREEN[1]:02X}{GREEN[2]:02X};',
            f'constexpr unsigned kScreen = 0x{SCREEN_RGBA[0]:02X}{SCREEN_RGBA[1]:02X}{SCREEN_RGBA[2]:02X};',
            '', '}  // namespace tesruntime::fallout::layout', '']
    return '\n'.join(out)


def main() -> None:
    """CLI: write the movie (and, with --header, the plugin's layout header)."""
    ap = argparse.ArgumentParser(description="Author FalloutRuntime's terminal screen SWF.")
    ap.add_argument('--out', required=True, help='folder the movie goes in')
    ap.add_argument('--header', default=HEADER_PATH, help='where the C++ layout header goes')
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    path = os.path.join(args.out, MOVIE)
    data = terminal_movie().serialize(compress=True)
    with open(path, 'wb') as fh:
        fh.write(data)
    with open(args.header, 'w', encoding='ascii') as fh:
        fh.write(layout_header())
    print(f'wrote {path} ({len(data)} bytes) and {args.header}')


if __name__ == '__main__':
    main()
