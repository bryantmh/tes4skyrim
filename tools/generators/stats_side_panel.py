"""The Fallout panel of the character sheet's movie: the Vault Boy and his limbs, radiation, factions and the radio.

One sprite, `Side`, right of the sheet, so the plugin shows or hides it whole. Its pages share a list of rows; the
Vault Boy is Fallout's own art from the player's install, laid out as `menus/main/stats_menu.xml` has it.

See: docs/commentary/tes_runtime_side_panel.md
"""

import os
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw

from asset_convert.sources import source_registry
from asset_convert.ui.swf import TAG_PLACE_OBJECT_2, TAG_PLACE_OBJECT_3, define_sprite, place_object2
from asset_convert.ui.ui_menus import to_image
from core.chargen_source import exported_plugins
from output_layout import DATA_ROOT
from tools.generators.gen_fallout_karma_swf import read_textures
from tools.generators.gen_fallout_rads_swf import BRACKET_RECT, POINTER_RECT, RADS_EXPORT, rads_art

#: The panel on the stage, and its tabs and rows inside it.
PANEL = (330, 140, 340, 450)
TABS = ('Limbs', 'Radiation', 'Factions', 'Radio')
TAB = (4, 6, 83, 20)
ROW = (12, 34, 316, 18)
ROWS = 21
RULE_Y = 29

#: The Vault Boy's head in panel space, and his size there against stats_menu.xml's.
HEAD_AT, DOLL = (136, 52), 0.8

#: stats_menu.xml's pieces in limb order: texture, place from the head's corner, and the part of the texture shown.
PIECES = (('head', (0, 0), (85, 92)), ('torso', (-14, 86), (102, 128)), ('left_arm', (76, 86), (100, 52)),
          ('right_arm', (-102, 81), (96, 54)), ('left_leg', (33, 172), (72, 112)), ('right_leg', (-51, 169), (84, 112)))
#: His faces by health lost (0 to 4), and while a drug works (10); placed inside the head.
FACES, FACE_AT, FACE_SIZE = (0, 1, 2, 3, 4, 10), (15, 30), (48, 64)

#: Each limb's bar in panel space, and its fill.
BARS = ((138, 40, 64, 8), (134, 150, 64, 8), (236, 104, 64, 8), (40, 100, 64, 8), (208, 222, 64, 8), (30, 222, 64, 8))
BAR_RGB = (230, 230, 230)
CRIPPLED_W = 90

#: The rad meter's bracket in panel space, and its size there against the HUD's.
METER_AT, METER = (28, 40), 0.5

#: Character ids: chrome, the sprite, then pictures (three each), covers (two each) and fields.
CHAR_CHROME, CHAR_PANEL, CHAR_PICTURE_FIRST, CHAR_COVER_FIRST, CHAR_FIELD_FIRST = 800, 803, 810, 900, 920

INSTANCE = 'Side'


def scaled(at: tuple, size: tuple) -> tuple:
    """A stats_menu.xml rect, from the head's corner, in panel space."""
    return (round(HEAD_AT[0] + at[0] * DOLL), round(HEAD_AT[1] + at[1] * DOLL), round(size[0] * DOLL),
            round(size[1] * DOLL))


def _texture(name: str) -> str:
    return f'textures\\interface\\stats\\{name}.dds'


@lru_cache(maxsize=1)
def vault_boy() -> dict:
    """{texture stem: image} of the stats screen from the first converted Fallout game whose install has it, or {}."""
    root = DATA_ROOT / 'export'
    names = [n for piece, _at, _size in PIECES for n in (piece, f'{piece}_broken')] + [f'face_{i:02d}' for i in FACES]
    for plugin, folder in exported_plugins(root).items():
        if not os.path.isfile(os.path.join(folder, RADS_EXPORT)):
            continue
        found = read_textures(Path(source_registry.directory_for(root, plugin)), plugin, {_texture(n) for n in names})
        if len(found) == len(names):
            return {n: to_image(found[_texture(n)]).convert('RGBA') for n in names}
    return {}


def _pictures() -> list:
    """`(name, image, rect)` of every picture: his limbs whole and broken, his faces, the rad meter's two parts."""
    art = vault_boy()
    out = []
    for i, (stem, at, size) in enumerate(PIECES if art else ()):
        for name, texture in ((f'Whole{i}', stem), (f'Broken{i}', f'{stem}_broken')):
            out.append((name, art[texture].crop((0, 0, *size)), scaled(at, size)))
    for i, face in enumerate(FACES if art else ()):
        out.append((f'Face{i}', art[f'face_{face:02d}'].crop((0, 0, *FACE_SIZE)), scaled(FACE_AT, FACE_SIZE)))
    meter = rads_art(DATA_ROOT / 'export')
    for name, image, rect in zip(('RadBracket', 'RadNeedle'), meter or (), (BRACKET_RECT, POINTER_RECT)):
        out.append((name, image.convert('RGBA').resize(rect[2:]), meter_rect(rect)))
    return out


def meter_rect(rect: tuple) -> tuple:
    """A rect of the HUD's rad meter in panel space."""
    return (round(METER_AT[0] + (rect[0] - BRACKET_RECT[0]) * METER), round(METER_AT[1] + rect[1] * METER),
            round(rect[2] * METER), round(rect[3] * METER))


def _chrome(art, line: tuple):
    """The panel and the line under its tabs."""
    panel = art.compose_frame(PANEL[2], PANEL[3], fill=art.background)
    ImageDraw.Draw(panel).line((ROW[0], RULE_Y, ROW[0] + ROW[2] - 1, RULE_Y), fill=line)
    return panel


def _bar(size: tuple):
    """A limb's bar: Fallout's plain white one in a thin frame."""
    bar = Image.new('RGBA', size, (0, 0, 0, 255))
    draw = ImageDraw.Draw(bar)
    draw.rectangle((0, 0, size[0] - 1, size[1] - 1), outline=(150, 150, 150, 255))
    draw.rectangle((2, 2, size[0] - 3, size[1] - 3), fill=(*BAR_RGB, 255))
    return bar


def _fields(make, line_in, aligns: tuple) -> list:
    """The tabs, rows and crippled marks as `(tag, name)`; `make` builds one field."""
    left, center, right = aligns
    x, y, w, h = TAB
    spots = [(f'Tab{i}', (x + i * w, y, w, h), 'normal', center) for i in range(len(TABS))]
    x, y, w, h = ROW
    for i in range(ROWS):
        spots += [(f'RowName{i}', (x, y + i * h, w, h), 'normal', left),
                  (f'RowValue{i}', (x, y + i * h, w, h), 'header', right)]
    for i, (x, y, w, h) in enumerate(BARS):
        spots.append((f'Crippled{i}', (x + (w - CRIPPLED_W) // 2, y - 4, CRIPPLED_W, 16), 'normal', center))
    return [(make(CHAR_FIELD_FIRST + i, line_in(rect), color, align), name)
            for i, (name, rect, color, align) in enumerate(spots)]


def panel_tags(art, depth: int, parts) -> list:
    """The panel as one sprite at `depth`; `parts` is the sheet's generator, whose pieces it is built from."""
    origin = PANEL[:2]
    tags = parts.chrome_tags(CHAR_CHROME, _chrome(art, parts.PANE_LINE), origin)
    pictures = _pictures() + [(f'Bar{i}', _bar(rect[2:]), rect) for i, rect in enumerate(BARS)]
    tags += parts.place_all([parts.sprite(CHAR_PICTURE_FIRST + 3 * i, image, name, rect, origin, image.size)
                             for i, (name, image, rect) in enumerate(pictures)], [], 2)
    at = 2 + len(pictures)
    for i, (x, y, _w, h) in enumerate(BARS):
        tags += parts.cover(CHAR_COVER_FIRST + 2 * i, f'BarCover{i}', (x, y + 2, 1, h - 4), origin, at + i, parts.BLACK)

    def make(char_id: int, rect: tuple, color: str, align: int):
        return parts.field(char_id, rect, origin, art.colors, color, align)

    aligns = (parts.ALIGN_LEFT, parts.ALIGN_CENTER, parts.ALIGN_RIGHT)
    tags += parts.place_all([], _fields(make, parts.line_in, aligns), at + len(BARS))
    placed = [tag for tag in tags if tag.code in (TAG_PLACE_OBJECT_2, TAG_PLACE_OBJECT_3)]
    return ([tag for tag in tags if tag not in placed]
            + [define_sprite(CHAR_PANEL, placed), place_object2(depth, CHAR_PANEL, INSTANCE)])


def _table(name: str, rects) -> str:
    """One C++ table of stage rects."""
    rows = ', '.join('{%d, %d, %d, %d}' % (x + PANEL[0], y + PANEL[1], w, h) for x, y, w, h in rects)
    return f'constexpr int {name}[][4] = {{{rows}}};'


def panel_lines(rect_lines) -> list:
    """The panel's geometry for the plugin; `rect_lines` writes one rect on the stage."""
    origin, needle = PANEL[:2], meter_rect(POINTER_RECT)
    return (rect_lines('SideTab', TAB, origin) + rect_lines('SideRow', ROW, origin)
            + [f'constexpr int kSideTabs = {len(TABS)};', f'constexpr int kSideRows = {ROWS};',
               f'constexpr int kFaces = {len(FACES)};', _table('kLimbBoxes', [scaled(a, s) for _n, a, s in PIECES]),
               _table('kLimbBars', BARS), f'constexpr int kNeedleX = {needle[0] + origin[0]};',
               f'constexpr int kNeedleRun = {round(300 * METER)};'])
