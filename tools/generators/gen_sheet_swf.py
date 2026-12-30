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
from typing import NamedTuple

from PIL import Image, ImageDraw

from asset_convert.ui.morrowind_menu_art import SCROLL_TRACK, SCROLL_W
from asset_convert.ui.skyrim_frame import LINE_RGB
from asset_convert.ui.swf import Swf, define_shape3_solid_rects, define_sprite, place_object2
from tools.generators import sheet_doll as doll, sheet_wave as wave
from tools.generators.gen_morrowind_menu_swf import (ALIGN_CENTER, ALIGN_LEFT, ALIGN_RIGHT, CHAR_MW_FONT, THUMB_H, THUMB_W,
                                                     THUMB_X, TEXT_GUTTER, TWIP, define_edit_text, embed_font, style_marker)
from tools.generators.gen_morrowind_stats_swf import (ATTRIBUTES, BLACK, cover, movie, on_stage, outline_script,
                                                      place_all, sprite, tip_tags)
from tools.generators.window_chrome import chrome_tags, frame_tags, skyrim_framed, window_panel

#: The movie, as the game loads it under Interface/, and where the plugin's copy of the layout is written.
MOVIE = 'morrowind_stats.swf'
HEADER_PATH = 'tes_runtime/legacy/sheet_layout.h'

#: The sheet on the stage, between the perks menu's plates and bars.
SHEET = (110, 160, 1060, 440)

#: Its two panes in the sheet's space, and the pad inside each.
LEFT, RIGHT, PAD = (8, 8, 330, 424), (344, 52, 708, 380), 6

#: Enderal's Hero Menu on the stage: its frame's inside, its divider's sides, its joints' left, right and depth.
HERO, HERO_DIVIDER, HERO_JOINT = (77.5, 102, 1128, 541.5), (440.5, 444), (430, 458, 9)
#: The divider's own line where that menu's level line joins it, drawn on over the joint.
HERO_CROSSING = (440.8, 402, 3.2, 24)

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
CHAR_WAVE, CHAR_HERO_MARKER = 1950, 1960


# ---------------------------------------------------------------------------
# Geometry, in the sheet's space
# ---------------------------------------------------------------------------

class Layout(NamedTuple):
    """Where a sheet stands on the stage, its two panes and its tabs' top in its own space, and its page's rows."""

    sheet: tuple
    left: tuple
    right: tuple
    tab_y: int
    page_rows: int


#: The sheet in a window of its own, and filling the frame of Enderal's Hero Menu.
WINDOW = Layout(SHEET, LEFT, RIGHT, TAB_Y, PAGE_ROWS)
HERO_WINDOW = Layout((78, 102, 1127, 541), (12, 12, 342, 517), (376, 56, 739, 473), 16, 15)

#: The movie's look over the Hero Menu, and the empty sprite that tells the plugin its layout.
HERO_LOOK, HERO_MARKER = 'enderal', 'HeroFrame'


def attribute_row(i: int, at: Layout = WINDOW) -> tuple:
    """Attribute `i`'s row."""
    x, y, w, _h = at.left
    return (x + PAD, y + PAD + i * ATTR_H, w - 2 * PAD, ATTR_H)


def info_row(i: int, at: Layout = WINDOW) -> tuple:
    """Level's, the class's or the birthsign's row."""
    x, y, w, _h = at.left
    return (x + PAD, y + 2 * PAD + ATTRIBUTES * ATTR_H + i * ROW_H, w - 2 * PAD, ROW_H)


def page_row(i: int, at: Layout = WINDOW) -> tuple:
    """The page's row `i`."""
    x, y, w, _h = at.right
    return (x + PAD, y + PAD + i * ROW_H, w - 2 * PAD - SCROLL_W - SCROLL_GAP, ROW_H)


def page_scroll(at: Layout = WINDOW) -> tuple:
    """The page's scrollbar."""
    x, y, w, _h = at.right
    return (x + w - PAD - SCROLL_W, y + PAD, SCROLL_W, at.page_rows * ROW_H)


def doll_at(at: Layout = WINDOW) -> tuple:
    """The Vault Boy's corner."""
    return (at.right[0] + PAD, at.right[1] + 3 * PAD)


def wave_at(at: Layout = WINDOW) -> tuple:
    """The corner of the radio's waveform: at the rows' right end, centered down the page."""
    x, _y, w, _h = page_row(0, at)
    return (x + w - wave.SIZE, at.right[1] + (at.right[3] - wave.SIZE) // 2)


def text_in(rect: tuple, px: int) -> tuple:
    """A field rect whose one `px` line is centered down `rect`, with room under it for a tall face."""
    x, y, w, h = rect
    return (x, y + (h - px) // 2 - TEXT_GUTTER, w, h + PAD)


# ---------------------------------------------------------------------------
# The movie
# ---------------------------------------------------------------------------

class _Fields:
    """The sheet's text fields as they are added."""

    def __init__(self, art, sheet: tuple):
        self.colors, self.skyrim, self.found, self.sheet = art.colors, art.style == 'skyrim', [], sheet

    def add(self, name: str, rect: tuple, color: str = 'normal', align: int = ALIGN_LEFT, smaller: int = 0) -> None:
        """Field `name`, centered down `rect` in the sheet's space."""
        px = (SKYRIM_PX if self.skyrim else FONT_PX) - smaller
        tag = define_edit_text(CHAR_FIELD_FIRST + len(self.found), *on_stage(text_in(rect, px), self.sheet), '', '',
                               font_id=CHAR_MW_FONT, rgb=self.colors[color], height=px * TWIP, align=align)
        self.found.append((tag, name))

    def pair(self, kind: str, i: int, rect: tuple) -> None:
        """A name and a right-aligned value on one row."""
        x, y, w, h = rect
        self.add(f'{kind}Name{i}', (x + TEXT_X, y, w - 2 * TEXT_X, h))
        self.add(f'{kind}Value{i}', (x + TEXT_X, y, w - 2 * TEXT_X, h), 'header', ALIGN_RIGHT)


def sheet_fields(art, at: Layout = WINDOW) -> list:
    """Every field as `(tag, name)`."""
    fields = _Fields(art, at.sheet)
    for i in range(ATTRIBUTES):
        x, y, _w, h = attribute_row(i, at)
        fields.add(f'AttrName{i}', (x + NAME_X, y, METER_X - NAME_X, h))
        fields.add(f'AttrValue{i}', (x + VALUE_X, y, VALUE_W, h), 'header', ALIGN_RIGHT)
        fields.add(f'AttrGain{i}', (x + GAIN_X + MARK, y, GAIN_W - MARK, h), 'normal_over', smaller=2)
    for i in range(INFO_ROWS):
        fields.pair('Info', i, info_row(i, at))
    for i in range(TABS):
        fields.add(f'TabName{i}', (TAB_STEP * i, at.tab_y, *TAB), align=ALIGN_CENTER)
    for i in range(at.page_rows):
        fields.pair('Row', i, page_row(i, at))
    if doll.vault_boy():
        for i, (x, y, w, h) in enumerate(doll.crippled_rects()):
            fields.add(f'Crippled{i}', (x + doll_at(at)[0], y + doll_at(at)[1], w, h), align=ALIGN_CENTER, smaller=2)
    return fields.found


def solids(rgb: tuple, at: Layout = WINDOW) -> tuple:
    """One-pixel-wide sprites in the text color `rgb`: `(definitions, [(character, name, rect)])`."""
    kinds = {'highlight': [('Highlight', (*attribute_row(0, at)[:2], 1, ROW_H))],
             'track': [(f'AttrTrack{i}', _meter(i, METER_W, at)) for i in range(ATTRIBUTES)] + [('PageTrack', _page_meter(PAGE_METER_W, at))],
             'fill': [(f'AttrFill{i}', _meter(i, 1, at)) for i in range(ATTRIBUTES)] + [('PageFill', _page_meter(1, at))],
             'line': [(f'RowLine{i}', _row_line(i, at)) for i in range(at.page_rows)] + [('InfoLine', _info_line(at))]}
    tags, placed, char = [], [], CHAR_SOLID_FIRST
    for kind, spots in kinds.items():
        for size in sorted({rect[2:] for _name, rect in spots}):
            tags += [define_shape3_solid_rects(char, [(0, 0, *size)], (*rgb, FAINT.get(kind, 255))),
                     define_sprite(char + 1, [place_object2(depth=1, character_id=char)])]
            placed += [(char + 1, name, rect) for name, rect in spots if rect[2:] == size]
            char += 2
    return tags, placed


def _meter(i: int, width: int, at: Layout) -> tuple:
    """Attribute `i`'s meter, `width` wide."""
    x, y, _w, h = attribute_row(i, at)
    return (x + METER_X, y + (h - METER_H) // 2, width, METER_H)


def _page_meter(width: int, at: Layout) -> tuple:
    """The page's one meter, on its first row until the plugin moves it."""
    x, y, _w, h = page_row(0, at)
    return (x + TEXT_X, y + (h - METER_H) // 2, width, METER_H)


def _row_line(i: int, at: Layout) -> tuple:
    """The line under page row `i` when it is a heading."""
    x, y, w, _h = page_row(i, at)
    return (x, y + LINE_DY, w, 1)


def _info_line(at: Layout) -> tuple:
    """The line between the attributes and what is under them."""
    x, y, w, _h = info_row(0, at)
    return (x, y - PAD // 2, w, 1)


def _mark(rgb: tuple, corners: tuple) -> Image.Image:
    """A small filled shape, `corners` in shares of its square."""
    size = MARK * 4
    image = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(image).polygon([(x * (size - 1), y * (size - 1)) for x, y in corners], fill=(*rgb, 255))
    return image


def _gain_arrow(i: int, at: Layout) -> tuple:
    """The arrow before attribute `i`'s gain."""
    x, y, _w, h = attribute_row(i, at)
    return (x + GAIN_X, y + (h - MARK) // 2, MARK, MARK)


def sheet_pictures(art, at: Layout = WINDOW) -> list:
    """`(name, image, rect)` of the tab buttons, attribute icons, scrollbar, mark, waveform and Vault Boy, back to front."""
    out = [] if art.style == 'skyrim' else [(f'TabBack{i}', art.compose_button(*TAB), (TAB_STEP * i, at.tab_y, *TAB)) for i in range(TABS)]
    for i in range(ATTRIBUTES):
        image, (x, y, _w, h) = art.icons.attribute(i), attribute_row(i, at)
        if image:
            image = image.crop(image.getbbox() or (0, 0, *image.size))
            scale = ICON / max(image.size)
            w, tall = image.width * scale, image.height * scale
            out.append((f'AttrIcon{i}', image, (x + (ICON - w) / 2, y + (h - tall) / 2, w, tall)))
    bar = page_scroll(at)
    out += [('PageScroll', art.compose_scrollbar(bar[3]), bar),
            ('PageThumb', art.compose_thumb(THUMB_W, THUMB_H), (bar[0] + THUMB_X, bar[1] + SCROLL_TRACK[0], THUMB_W, THUMB_H)),
            ('Mark', _mark(art.colors['header'], DIAMOND), (*page_row(0, at)[:2], MARK, MARK))]
    out += [(f'AttrUp{i}', _mark(art.colors['normal_over'], ARROW), _gain_arrow(i, at)) for i in range(ATTRIBUTES)]
    for (dx, dy), part in ((wave_at(at), wave), (doll_at(at), doll)):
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


def hero_window() -> list:
    """The black inside the Hero Menu's own frame, clear of its divider and the joints of it, at depth 1; at 2 the
    layout's marker, which holds the divider's line over the crossing."""
    (x, y, w, h), (line, past), (joint, end, deep) = HERO, HERO_DIVIDER, HERO_JOINT
    panes = [(x, y, joint - x, h), (joint, y + deep, line - joint, h - 2 * deep),
             (past, y + deep, end - past, h - 2 * deep), (end, y, x + w - end, h)]
    return [define_shape3_solid_rects(CHAR_CHROME, panes, BLACK), place_object2(depth=1, character_id=CHAR_CHROME),
            define_shape3_solid_rects(CHAR_CHROME + 1, [HERO_CROSSING], (*LINE_RGB, 255)),
            define_sprite(CHAR_HERO_MARKER, [place_object2(depth=1, character_id=CHAR_CHROME + 1)]),
            place_object2(depth=2, character_id=CHAR_HERO_MARKER, name=HERO_MARKER)]


def hero_sheet_movie(art) -> Swf:
    """The character sheet over Enderal's Hero Menu: no frame of its own, it fills that menu's.

    See: docs/commentary/enderal.md#hero-menu
    """
    return sheet_movie(art, HERO_WINDOW)


def sheet_movie(art, at: Layout = WINDOW) -> Swf:
    """The character sheet in `art`'s look, with its icons."""
    tags, (solid_tags, solid) = hero_window() if at is HERO_WINDOW else window(art), solids(art.colors['normal'], at)
    tags += solid_tags
    depth = 3 if at is HERO_WINDOW else 2
    for char, name, rect in solid:
        tags.append(place_object2(depth=depth, character_id=char, name=name, translate=on_stage(rect, at.sheet)[:2]))
        depth += 1
    pictures = [sprite(CHAR_PICTURE_FIRST + 3 * i, image, name, rect, at.sheet, image.size)
                for i, (name, image, rect) in enumerate(sheet_pictures(art, at))]
    fields = sheet_fields(art, at)
    tags += place_all(pictures, fields, depth)
    depth += len(pictures) + len(fields)
    for i, (x, y, _w, h) in enumerate(doll.bar_rects(doll_at(at)) if doll.vault_boy() else ()):
        tags += cover(CHAR_COVER_FIRST + 2 * i, f'BarCover{i}', (x, y + 2, 1, h - 4), at.sheet, depth, BLACK)
        depth += 1
    tags += wave.wave_tags(CHAR_WAVE, art.style, on_stage((*wave_at(), 0, 0), SHEET)[:2], depth)
    tags += tip_tags(art, depth + 1) + outline_script(art, ('TipProgress',))
    return movie(tags + style_marker(art), embed_font(art))


# ---------------------------------------------------------------------------
# The plugin's header and the CLI
# ---------------------------------------------------------------------------

def _layout_rects(at: Layout) -> dict:
    """The plugin's name for each rect of `at` that differs between the layouts, on the stage."""
    rects = {'attrs': (*attribute_row(0, at)[:3], ATTRIBUTES * ATTR_H), 'info': info_row(0, at),
             'tabs': (at.right[0], at.tab_y, at.right[2], TAB[1]), 'page': at.right,
             'rows': (*page_row(0, at)[:3], at.page_rows * ROW_H), 'scroll': page_scroll(at),
             'wave': (*wave_at(at), wave.SIZE, wave.SIZE), 'doll': (*doll_at(at), *doll.SIZE)}
    return {name: on_stage(rect, at.sheet) for name, rect in rects.items()}


def _layout_line(name: str, at: Layout) -> str:
    """One C++ Layout constant."""
    rects = ', '.join('{%d, %d, %d, %d}' % rect for rect in _layout_rects(at).values())
    return f'constexpr Layout {name}{{{at.page_rows}, {rects}}};'


def layout_header() -> str:
    """The plugin's copy of the layouts, generated so nothing can disagree."""
    numbers = {'AttributeRows': ATTRIBUTES, 'AttrRowH': ATTR_H, 'InfoRows': INFO_ROWS, 'RowH': ROW_H, 'LineDy': LINE_DY,
               'Tabs': TABS, 'TabW': TAB[0], 'TabStep': TAB_STEP, 'TextX': TEXT_X,
               'PageMeterW': PAGE_METER_W, 'MeterW': METER_W, 'MeterH': METER_H, 'Mark': MARK}
    lines = ['// GENERATED by tools/generators/gen_sheet_swf.py.', '// Edit the generator, not this file.', '', '#pragma once',
             '', '#include "menu_widgets.h"', '', 'namespace tesruntime::mw::sheet_layout {', '']
    lines += [f'constexpr int k{name} = {value};' for name, value in numbers.items()]
    lines += wave.layout_lines() + doll.layout_lines()
    lines += ['', "// What differs between the sheet in a window of its own and the one filling the Hero Menu's frame.",
              'struct Layout {', '    int pageRows;', f'    Rect {", ".join(_layout_rects(WINDOW))};', '};',
              _layout_line('kWindow', WINDOW), _layout_line('kHeroWindow', HERO_WINDOW),
              f'constexpr const char* kHeroMarker = "_root.{HERO_MARKER}._x";']
    return '\n'.join(lines + ['', '}  // namespace tesruntime::mw::sheet_layout', ''])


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
