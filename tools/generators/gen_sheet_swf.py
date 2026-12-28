"""
Author the character sheet's movie and its layout header.

One movie per look and icon set. Left, the eight attributes with their icons and meters, then level, class and
birthsign. Right, a tab per topic over one scrolling page of rows, which every feature fills through the same few
kinds of line (`legacy/sheet_page.h`); the Condition page has Fallout's Vault Boy beside its rows. The plugin
writes every text, and moves the highlight, meters and scrollbar; nothing here knows a game.

See: docs/plans/character_sheet.md#redesign
See: docs/commentary/tes_runtime_side_panel.md
"""

import argparse

from PIL import Image, ImageDraw

from asset_convert.ui.morrowind_menu_art import SCROLL_TRACK, SCROLL_W
from asset_convert.ui.swf import Swf, define_shape3_solid_rects, define_sprite, place_object2
from tools.generators import sheet_doll as doll, sheet_wave as wave
from tools.generators.gen_morrowind_menu_swf import (ALIGN_CENTER, ALIGN_LEFT, ALIGN_RIGHT, CHAR_MW_FONT, THUMB_H, THUMB_W,
                                                     THUMB_X, TEXT_GUTTER, TWIP, define_edit_text, embed_font, style_marker)
from tools.generators.gen_morrowind_stats_swf import (ATTRIBUTES, BLACK, cover, movie, on_stage, outline_script,
                                                      place_all, rect_lines, sprite, tip_tags)
from tools.generators.window_chrome import chrome_tags, frame_tags, skyrim_framed, window_panel

#: The movie, as the game loads it under Interface/, and where the plugin's copy of the layout is written.
MOVIE = 'morrowind_stats.swf'
HEADER_PATH = 'tes_runtime/legacy/sheet_layout.h'

#: The sheet on the stage, between the perks menu's plates and bars.
SHEET = (110, 160, 1060, 440)

#: Its two panes in the sheet's space, and the pad inside each.
LEFT, RIGHT, PAD = (8, 8, 330, 424), (344, 52, 708, 380), 6

#: An attribute's row, and its icon, name, meter, value and gain across it.
ATTR_H, ICON, NAME_X, METER_X, METER_W, VALUE_X, VALUE_W, GAIN_X, GAIN_W = 38, 30, 40, 146, 86, 236, 36, 276, 40
METER_H = 6

#: Level, class and birthsign, under the attributes.
INFO_ROWS, ROW_H = 3, 30

#: The topic tabs: each one's button, the step between two, and the row's top; the plugin centers those shown.
TABS, TAB, TAB_STEP, TAB_Y = 4, (132, 32), 140, 12

#: The page's rows shown at once, and how far its scrollbar stands from the pane's edge.
PAGE_ROWS, SCROLL_GAP = 12, 4

#: Room round a row's text, a heading's line at its row's foot, a page meter's width and the chosen station's mark.
TEXT_X, LINE_DY, PAGE_METER_W, MARK = 10, ROW_H - 1, 150, 9

#: The chosen station's mark and the arrow before a gain, in shares of their square.
DIAMOND, ARROW = ((.5, 0), (1, .5), (.5, 1), (0, .5)), ((.5, 0), (1, .9), (0, .9))

#: Text size by look: Skyrim's face is narrow and stands larger.
FONT_PX, SKYRIM_PX = 17, 20

#: Opacity of the highlight, a meter's empty part and a heading's line, in the look's text color.
FAINT = {'highlight': 46, 'track': 60, 'line': 120}

#: Character ids: chrome, one-pixel sprites (two each), pictures (three each), fields.
CHAR_CHROME, CHAR_SOLID_FIRST, CHAR_PICTURE_FIRST, CHAR_FIELD_FIRST, CHAR_COVER_FIRST = 20, 30, 1000, 200, 1900
CHAR_WAVE = 1950


# ---------------------------------------------------------------------------
# Geometry, in the sheet's space
# ---------------------------------------------------------------------------

def attribute_row(i: int) -> tuple:
    """Attribute `i`'s row."""
    x, y, w, _h = LEFT
    return (x + PAD, y + PAD + i * ATTR_H, w - 2 * PAD, ATTR_H)


def info_row(i: int) -> tuple:
    """Level's, the class's or the birthsign's row."""
    x, y, w, _h = LEFT
    return (x + PAD, y + 2 * PAD + ATTRIBUTES * ATTR_H + i * ROW_H, w - 2 * PAD, ROW_H)


def page_row(i: int) -> tuple:
    """The page's row `i`."""
    x, y, w, _h = RIGHT
    return (x + PAD, y + PAD + i * ROW_H, w - 2 * PAD - SCROLL_W - SCROLL_GAP, ROW_H)


def page_scroll() -> tuple:
    """The page's scrollbar."""
    x, y, w, _h = RIGHT
    return (x + w - PAD - SCROLL_W, y + PAD, SCROLL_W, PAGE_ROWS * ROW_H)


def doll_at() -> tuple:
    """The Vault Boy's corner."""
    return (RIGHT[0] + PAD, RIGHT[1] + 3 * PAD)


def wave_at() -> tuple:
    """The corner of the radio's waveform: at the rows' right end, centered down the page."""
    x, _y, w, _h = page_row(0)
    return (x + w - wave.SIZE, RIGHT[1] + (RIGHT[3] - wave.SIZE) // 2)


def text_in(rect: tuple, px: int) -> tuple:
    """A field rect whose one `px` line is centered down `rect`, with room under it for a tall face."""
    x, y, w, h = rect
    return (x, y + (h - px) // 2 - TEXT_GUTTER, w, h + PAD)


# ---------------------------------------------------------------------------
# The movie
# ---------------------------------------------------------------------------

class _Fields:
    """The sheet's text fields as they are added."""

    def __init__(self, art):
        self.colors, self.skyrim, self.found = art.colors, art.style == 'skyrim', []

    def add(self, name: str, rect: tuple, color: str = 'normal', align: int = ALIGN_LEFT, smaller: int = 0) -> None:
        """Field `name`, centered down `rect` in the sheet's space."""
        px = (SKYRIM_PX if self.skyrim else FONT_PX) - smaller
        tag = define_edit_text(CHAR_FIELD_FIRST + len(self.found), *on_stage(text_in(rect, px), SHEET), '', '',
                               font_id=CHAR_MW_FONT, rgb=self.colors[color], height=px * TWIP, align=align)
        self.found.append((tag, name))

    def pair(self, kind: str, i: int, rect: tuple) -> None:
        """A name and a right-aligned value on one row."""
        x, y, w, h = rect
        self.add(f'{kind}Name{i}', (x + TEXT_X, y, w - 2 * TEXT_X, h))
        self.add(f'{kind}Value{i}', (x + TEXT_X, y, w - 2 * TEXT_X, h), 'header', ALIGN_RIGHT)


def sheet_fields(art) -> list:
    """Every field as `(tag, name)`."""
    fields = _Fields(art)
    for i in range(ATTRIBUTES):
        x, y, _w, h = attribute_row(i)
        fields.add(f'AttrName{i}', (x + NAME_X, y, METER_X - NAME_X, h))
        fields.add(f'AttrValue{i}', (x + VALUE_X, y, VALUE_W, h), 'header', ALIGN_RIGHT)
        fields.add(f'AttrGain{i}', (x + GAIN_X + MARK, y, GAIN_W - MARK, h), 'normal_over', smaller=2)
    for i in range(INFO_ROWS):
        fields.pair('Info', i, info_row(i))
    for i in range(TABS):
        fields.add(f'TabName{i}', (TAB_STEP * i, TAB_Y, *TAB), align=ALIGN_CENTER)
    for i in range(PAGE_ROWS):
        fields.pair('Row', i, page_row(i))
    if doll.vault_boy():
        for i, (x, y, w, h) in enumerate(doll.crippled_rects()):
            fields.add(f'Crippled{i}', (x + doll_at()[0], y + doll_at()[1], w, h), align=ALIGN_CENTER, smaller=2)
    return fields.found


def solids(rgb: tuple) -> tuple:
    """One-pixel-wide sprites in the text color `rgb`: `(definitions, [(character, name, rect)])`."""
    kinds = {'highlight': [('Highlight', (*attribute_row(0)[:2], 1, ROW_H))],
             'track': [(f'AttrTrack{i}', _meter(i, METER_W)) for i in range(ATTRIBUTES)] + [('PageTrack', _page_meter(PAGE_METER_W))],
             'fill': [(f'AttrFill{i}', _meter(i, 1)) for i in range(ATTRIBUTES)] + [('PageFill', _page_meter(1))],
             'line': [(f'RowLine{i}', _row_line(i)) for i in range(PAGE_ROWS)] + [('InfoLine', _info_line())]}
    tags, placed, char = [], [], CHAR_SOLID_FIRST
    for kind, spots in kinds.items():
        for size in sorted({rect[2:] for _name, rect in spots}):
            tags += [define_shape3_solid_rects(char, [(0, 0, *size)], (*rgb, FAINT.get(kind, 255))),
                     define_sprite(char + 1, [place_object2(depth=1, character_id=char)])]
            placed += [(char + 1, name, rect) for name, rect in spots if rect[2:] == size]
            char += 2
    return tags, placed


def _meter(i: int, width: int) -> tuple:
    """Attribute `i`'s meter, `width` wide."""
    x, y, _w, h = attribute_row(i)
    return (x + METER_X, y + (h - METER_H) // 2, width, METER_H)


def _page_meter(width: int) -> tuple:
    """The page's one meter, on its first row until the plugin moves it."""
    x, y, _w, h = page_row(0)
    return (x + TEXT_X, y + (h - METER_H) // 2, width, METER_H)


def _row_line(i: int) -> tuple:
    """The line under page row `i` when it is a heading."""
    x, y, w, _h = page_row(i)
    return (x, y + LINE_DY, w, 1)


def _info_line() -> tuple:
    """The line between the attributes and what is under them."""
    x, y, w, _h = info_row(0)
    return (x, y - PAD // 2, w, 1)


def _mark(rgb: tuple, corners: tuple) -> Image.Image:
    """A small filled shape, `corners` in shares of its square."""
    size = MARK * 4
    image = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(image).polygon([(x * (size - 1), y * (size - 1)) for x, y in corners], fill=(*rgb, 255))
    return image


def _gain_arrow(i: int) -> tuple:
    """The arrow before attribute `i`'s gain."""
    x, y, _w, h = attribute_row(i)
    return (x + GAIN_X, y + (h - MARK) // 2, MARK, MARK)


def sheet_pictures(art) -> list:
    """`(name, image, rect)` of the tab buttons, attribute icons, scrollbar, mark, waveform and Vault Boy, back to front."""
    out = [] if art.style == 'skyrim' else [(f'TabBack{i}', art.compose_button(*TAB), (TAB_STEP * i, TAB_Y, *TAB)) for i in range(TABS)]
    for i in range(ATTRIBUTES):
        image, (x, y, _w, h) = art.icons.attribute(i), attribute_row(i)
        if image:
            image = image.crop(image.getbbox() or (0, 0, *image.size))
            scale = ICON / max(image.size)
            w, tall = image.width * scale, image.height * scale
            out.append((f'AttrIcon{i}', image, (x + (ICON - w) / 2, y + (h - tall) / 2, w, tall)))
    bar = page_scroll()
    out += [('PageScroll', art.compose_scrollbar(bar[3]), bar),
            ('PageThumb', art.compose_thumb(THUMB_W, THUMB_H), (bar[0] + THUMB_X, bar[1] + SCROLL_TRACK[0], THUMB_W, THUMB_H)),
            ('Mark', _mark(art.colors['header'], DIAMOND), (*page_row(0)[:2], MARK, MARK))]
    out += [(f'AttrUp{i}', _mark(art.colors['normal_over'], ARROW), _gain_arrow(i)) for i in range(ATTRIBUTES)]
    for (dx, dy), part in ((wave_at(), wave), (doll_at(), doll)):
        out += [(name, image, (x + dx, y + dy, w, h)) for name, image, (x, y, w, h) in part.pictures(art.style)]
    return out


def window(art) -> list:
    """The sheet's chrome at depth 1: the look's frame and two panes, or Skyrim's frame with its rail between them."""
    if skyrim_framed(art):
        return frame_tags(SHEET, SHEET[0] + (LEFT[0] + LEFT[2] + RIGHT[0]) / 2, crest=True)
    panel = window_panel(art, *SHEET[2:])
    for x, y, w, h in (LEFT, RIGHT):
        panel.alpha_composite(art.compose_box(w, h).convert('RGBA'), (x, y))
    return chrome_tags(art, CHAR_CHROME, panel, SHEET[:2])


def sheet_movie(art) -> Swf:
    """The character sheet in `art`'s look, with its icons."""
    tags, (solid_tags, solid) = window(art), solids(art.colors['normal'])
    tags += solid_tags
    depth = 2
    for char, name, rect in solid:
        tags.append(place_object2(depth=depth, character_id=char, name=name, translate=on_stage(rect, SHEET)[:2]))
        depth += 1
    pictures = [sprite(CHAR_PICTURE_FIRST + 3 * i, image, name, rect, SHEET, image.size)
                for i, (name, image, rect) in enumerate(sheet_pictures(art))]
    fields = sheet_fields(art)
    tags += place_all(pictures, fields, depth)
    depth += len(pictures) + len(fields)
    for i, (x, y, _w, h) in enumerate(doll.bar_rects(doll_at()) if doll.vault_boy() else ()):
        tags += cover(CHAR_COVER_FIRST + 2 * i, f'BarCover{i}', (x, y + 2, 1, h - 4), SHEET, depth, BLACK)
        depth += 1
    tags += wave.wave_tags(CHAR_WAVE, art.style, on_stage((*wave_at(), 0, 0), SHEET)[:2], depth)
    tags += tip_tags(art, depth + 1) + outline_script(art, ('TipProgress',))
    return movie(tags + style_marker(art), embed_font(art))


# ---------------------------------------------------------------------------
# The plugin's header and the CLI
# ---------------------------------------------------------------------------

def layout_header() -> str:
    """The plugin's copy of the layout, generated so nothing can disagree."""
    numbers = {'AttributeRows': ATTRIBUTES, 'InfoRows': INFO_ROWS, 'RowH': ROW_H, 'LineDy': LINE_DY, 'Tabs': TABS,
               'TabStep': TAB_STEP, 'PageRows': PAGE_ROWS, 'TextX': TEXT_X, 'PageMeterW': PAGE_METER_W, 'MeterW': METER_W,
               'MeterH': METER_H, 'Mark': MARK}
    lines = ['// GENERATED by tools/generators/gen_sheet_swf.py.', '// Edit the generator, not this file.', '', '#pragma once',
             '', 'namespace tesruntime::mw::sheet_layout {', '']
    lines += [f'constexpr int k{name} = {value};' for name, value in numbers.items()]
    for name, rect in (('Sheet', (0, 0, *SHEET[2:])), ('AttrRow', attribute_row(0)), ('InfoRow', info_row(0)),
                       ('Tab', (RIGHT[0], TAB_Y, *TAB)), ('Page', RIGHT), ('PageRow', page_row(0)), ('PageScroll', page_scroll())):
        lines += rect_lines(name, rect, SHEET)
    at = on_stage((*doll_at(), 0, 0), SHEET)[:2]
    lines += wave.layout_lines(on_stage((*wave_at(), 0, 0), SHEET)[:2])
    return '\n'.join(lines + doll.layout_lines(at) + ['', '}  // namespace tesruntime::mw::sheet_layout', ''])


def main() -> None:
    """CLI: write the plugin's layout header."""
    ap = argparse.ArgumentParser(description="Write the character sheet's layout header; package_runtime_dll composes its movies.")
    ap.add_argument('--header', default=HEADER_PATH)
    args = ap.parse_args()
    with open(args.header, 'w', encoding='ascii', newline='\n') as fh:
        fh.write(layout_header())
    print(f'layout -> {args.header}')


if __name__ == '__main__':
    main()
