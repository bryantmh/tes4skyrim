"""The Vault Boy of the character sheet's Condition page: his limbs whole and broken, his faces and each limb's bar.

He is Fallout's own art from the player's install, laid out as `menus/main/stats_menu.xml` has him, in the look's
color. Without a Fallout install the sheet has no such pictures, and no page asks for them. Before a Fallout is
converted, one that is only installed supplies them, for the window's preview.

See: docs/commentary/tes_runtime_side_panel.md#limbs
"""

import os
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw

from asset_convert.sources import source_registry
from asset_convert.ui.menu_art import icon_tint
from asset_convert.ui.menu_art_fallout import fallout_sources, tinted
from asset_convert.ui.ui_menus import to_image
from core.chargen_source import exported_plugins
from output_layout import DATA_ROOT
from tools.generators.gen_fallout_karma_swf import read_textures
from tools.generators.gen_fallout_rads_swf import RADS_EXPORT

#: His head's place from the figure's corner, and the figure's size.
HEAD_AT, SIZE = (138, 18), (354, 304)

#: stats_menu.xml's pieces in limb order: texture, place from the head's corner, and the part of the texture shown.
PIECES = (('head', (0, 0), (85, 92)), ('torso', (-14, 86), (102, 128)), ('left_arm', (76, 86), (100, 52)),
          ('right_arm', (-102, 81), (96, 54)), ('left_leg', (33, 172), (72, 112)), ('right_leg', (-51, 169), (84, 112)))

#: The order the pieces stand in, back to front.
BACK_TO_FRONT = (1, 0, 2, 3, 4, 5)

#: His faces by health lost (0 to 4), and while a drug works (10); placed inside the head.
FACES, FACE_AT, FACE_SIZE = (0, 1, 2, 3, 4, 10), (15, 30), (48, 64)

#: Each limb's bar from the head's corner, a bar's size, and the width of the word that replaces it.
BARS, BAR_SIZE, CRIPPLED_W = ((2, -15), (-2, 122), (125, 65), (-120, 60), (90, 212), (-132, 212)), (80, 10), 100


def scaled(at: tuple, size: tuple) -> tuple:
    """A stats_menu.xml rect, from the head's corner, as a rect from the figure's."""
    return (HEAD_AT[0] + at[0], HEAD_AT[1] + at[1], *size)


def _texture(name: str) -> str:
    return f'textures/interface/{name}.dds'.replace('/', chr(92))


def interface_art(names) -> dict:
    """{name: image} of pictures under textures/interface, from the first converted Fallout game whose install has them
    all, else from an installed one, or {}."""
    root = DATA_ROOT / 'export'
    for plugin, folder in exported_plugins(root).items():
        if not os.path.isfile(os.path.join(folder, RADS_EXPORT)):
            continue
        found = read_textures(Path(source_registry.directory_for(root, plugin)), plugin, {_texture(n) for n in names})
        if len(found) == len(names):
            break
    else:
        found = {_texture(n): fallout_sources(str(root)).read(_texture(n)) for n in names}
    return {n: to_image(found[_texture(n)]).convert('RGBA') for n in names} if all(found.values()) else {}


@lru_cache(maxsize=1)
def vault_boy() -> dict:
    """{texture stem: image} of the stats screen, or {} without a Fallout."""
    names = [n for piece, _at, _size in PIECES for n in (piece, f'{piece}_broken')] + [f'face_{i:02d}' for i in FACES]
    return {name.split('/')[-1]: image for name, image in interface_art([f'stats/{n}' for n in names]).items()}


def _bar(rgb: tuple) -> Image.Image:
    """A limb's bar, full: Fallout's plain one in a thin frame."""
    w, h = BAR_SIZE
    bar = Image.new('RGBA', BAR_SIZE, (0, 0, 0, 255))
    draw = ImageDraw.Draw(bar)
    draw.rectangle((0, 0, w - 1, h - 1), outline=(*rgb, 255))
    draw.rectangle((2, 2, w - 3, h - 3), fill=(*rgb, 255))
    return bar


def pictures(style: str) -> list:
    """`(name, image, rect)` of every picture, back to front, in look `style`'s color; [] without Fallout."""
    art, rgb, out = vault_boy(), icon_tint(style), []
    if not art:
        return out
    for i in BACK_TO_FRONT:
        stem, at, size = PIECES[i]
        for name, texture in ((f'Whole{i}', stem), (f'Broken{i}', f'{stem}_broken')):
            out.append((name, tinted(art[texture].crop((0, 0, *size)), rgb), scaled(at, size)))
        if i == 0:
            out += [(f'Face{n}', tinted(art[f'face_{face:02d}'].crop((0, 0, *FACE_SIZE)), rgb), scaled(FACE_AT, FACE_SIZE))
                    for n, face in enumerate(FACES)]
    return out + [(f'Bar{i}', _bar(rgb), scaled(at, BAR_SIZE)) for i, at in enumerate(BARS)]


def bar_rects(at: tuple) -> list:
    """Each limb's bar, his corner at `at`."""
    return [(x + at[0], y + at[1], w, h) for x, y, w, h in (scaled(a, BAR_SIZE) for a in BARS)]


def crippled_rects() -> list:
    """Where each limb says it is crippled, in place of its bar."""
    return [scaled((x - (CRIPPLED_W - BAR_SIZE[0]) // 2, y - 7), (CRIPPLED_W, 24)) for x, y in BARS]


def _table(name: str, rects: list, at: tuple) -> str:
    """One C++ table of stage rects."""
    rows = ', '.join('{%d, %d, %d, %d}' % (x + at[0], y + at[1], w, h) for x, y, w, h in rects)
    return f'constexpr int {name}[][4] = {{{rows}}};'


def layout_lines(at: tuple) -> list:
    """The figure's geometry for the plugin, his corner at `at` on the stage."""
    return [f'constexpr int kFaces = {len(FACES)};', f'constexpr int kDollW = {SIZE[0]};',
            _table('kLimbBoxes', [scaled(a, s) for _n, a, s in PIECES], at),
            _table('kLimbBars', [scaled(a, BAR_SIZE) for a in BARS], at)]
