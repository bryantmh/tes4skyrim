"""
Oblivion's menu look: the same parts `morrowind_menu_art.MorrowindArt` draws,
composed from Oblivion's own menu textures (`textures\\menus\\shared`), read at
build time from the player's Oblivion install, so nothing of it ships.

Each piece is the texture Oblivion's own prefabs use for it: the parchment
`shared_paper_no_tabs`, the border strips, `shared_button_long_off`, the
`all_general_scrollbar` arrows, track and marker at `vertical_scroll.xml`'s
crops, and the `all_fill_bars` fills at `fill_bar.xml`'s. The text colors are
the menus' own `<red>/<green>/<blue>`: lists and buttons in brown, the level-up
title's blue, the tile hover's orange, the message text's dark red, the
inventory headers' blue, the class menu's dark blue and the quest notice's red.

See: docs/commentary/morrowind_runtime.md#menu-styles
"""

from PIL import Image

from asset_convert.ui.morrowind_menu_art import (HEAD_HEIGHT, SCROLL_END, SCROLL_W,
                                                 MissingArtError)
from asset_convert.ui.ui_menus import to_image

#: Where Oblivion's shared menu textures sit in its archives.
SHARED = chr(92).join(('textures', 'menus', 'shared'))

#: The menus' authored text colors (see the module docstring).
BROWN, TITLE_BLUE, HOVER, MESSAGE = (117, 59, 33), (33, 59, 117), (178, 81, 0), (120, 34, 0)
HEADER_BLUE, DARK_BLUE, RED = (51, 79, 142), (0, 34, 120), (182, 40, 28)

#: The paper's mean color (its middle), standing in where a flat color is needed.
PAPER_RGBA = (245, 235, 211, 255)

#: A disabled button's text: Oblivion draws it at alpha 128 (button_long.xml), here brown half over paper.
DISABLED = tuple((BROWN[i] + PAPER_RGBA[i]) // 2 for i in range(3))

#: Text colors keyed like Morrowind.ini's [FontColor], from the menus' own values.
FONT_COLORS = {
    'normal': BROWN, 'normal_over': HOVER, 'normal_pressed': MESSAGE,
    'link': HEADER_BLUE, 'link_over': HOVER, 'link_pressed': DARK_BLUE,
    'answer': RED, 'answer_over': HOVER, 'answer_pressed': MESSAGE,
    'header': TITLE_BLUE, 'notify': MESSAGE, 'disabled': DISABLED,
}

#: all_general_scrollbar.dds crops (vertical_scroll.xml): up arrow, marker, down arrow, track column.
SCROLL_UP, SCROLL_MARKER, SCROLL_DOWN = (0, 0, 20, 32), (0, 32, 20, 74), (0, 98, 20, 128)
SCROLL_TRACK = (32, 0, 52, 128)

#: all_fill_bars.dds fills (fill_bar.xml, by user1: Health 1, Fatigue 2, Magicka 3), keyed by our stat color.
FILLS = {(200, 60, 30): (256, 128, 412, 142), (0, 150, 60): (256, 64, 412, 78), (53, 69, 159): (256, 96, 412, 110)}

#: Numbers over a bar: paper-colored, with a dark brown outline (see `gen_morrowind_stats_swf.bar_number`).
BAR_TEXT = (PAPER_RGBA[:3], (40, 20, 8, 255))

#: The gold rim drawn round a bar's fill, and its dark inner line.
RIM, RIM_SHADE = (196, 160, 96, 255), (70, 45, 20, 255)

def _nearest_fill(rgb: tuple) -> tuple:
    """The fill crop whose stat color is closest to `rgb`."""
    return FILLS[min(FILLS, key=lambda c: sum((c[i] - rgb[i]) ** 2 for i in range(3)))]


def _longest_run(strip):
    """`strip` (a border texture) cut to its longest unbroken run of drawn pixels along its length."""
    across = strip.width >= strip.height
    alpha = strip.getchannel('A')
    length = strip.width if across else strip.height
    drawn = [alpha.crop((i, 0, i + 1, strip.height) if across else (0, i, strip.width, i + 1)).getextrema()[1] > 64
             for i in range(length)]
    best, start = (0, length), None
    for i, on in enumerate(drawn + [False]):
        if on and start is None:
            start = i
        elif not on and start is not None:
            best, start = max(best, (start, i), key=lambda r: r[1] - r[0]), None
    return strip.crop((best[0], 0, best[1], strip.height) if across else (0, best[0], strip.width, best[1]))


def _fit(img, width: int, height: int):
    """`img` resampled to `width` x `height`."""
    return img.resize((max(1, width), max(1, height)), Image.LANCZOS)


class OblivionArt:
    """Oblivion's look, read from one install's textures: parchment windows, gold rules, burnt buttons.

    The same members as `SkyrimArt`. A texture no install holds raises `MissingArtError`.
    See: docs/commentary/morrowind_runtime.md#menu-styles
    """

    style = 'oblivion'
    colors = FONT_COLORS
    background = PAPER_RGBA
    cover = (0, 0, 0, 0)
    track = PAPER_RGBA
    bar_text = BAR_TEXT

    def __init__(self, files, icons):
        """The look over `files` (the FileChain of Oblivion installs), with `icons`."""
        self.files = files
        self.icons = icons
        self._cache = {}

    def _texture(self, name: str, crop=None):
        """`textures\\menus\\shared\\<name>.dds` as RGBA, cropped to `crop` (else to its drawn pixels)."""
        if name not in self._cache:
            data = self.files.read(SHARED + chr(92) + name + '.dds') if self.files else None
            if data is None:
                raise MissingArtError(f'{name}.dds not found -- register an Oblivion install, or the menu cannot '
                                      'be built in its look')
            self._cache[name] = to_image(data).convert('RGBA')
        image = self._cache[name]
        return image.crop(crop or image.getbbox())

    def _rules(self, width: int, height: int, thin: bool):
        """An outline of Oblivion's border strips: the double pair, or the thin `_1` strip on all four sides
        (its own vertical fades in and out along its length)."""
        across = _longest_run(self._texture('shared_border_horizontal_1' if thin else 'all_shared_border_horizontal'))
        down = (across.transpose(Image.ROTATE_90) if thin
                else _longest_run(self._texture('all_shared_border_vertical')))
        layer = Image.new('RGBA', (width, height), (0, 0, 0, 0))
        top = _fit(across, width, across.height)
        layer.alpha_composite(top, (0, 0))
        layer.alpha_composite(top.transpose(Image.FLIP_TOP_BOTTOM), (0, height - across.height))
        left = _fit(down, down.width, height)
        layer.alpha_composite(left, (0, 0))
        layer.alpha_composite(left.transpose(Image.FLIP_LEFT_RIGHT), (width - down.width, 0))
        return layer

    def compose_frame(self, width: int, height: int, fill=None):
        """A window: the parchment stretched to size. Without `fill` (an inner frame) the double border strips."""
        if fill is None:
            return self._rules(width, height, thin=False)
        return _fit(self._texture('shared_paper_no_tabs', (0, 0, 512, 512)), width, height)

    def compose_box(self, width: int, height: int, fill=None):
        """An inset pane: the thin border strips, over the parchment when `fill` is given."""
        panel = (self.compose_frame(width, height, fill) if fill is not None
                 else Image.new('RGBA', (width, height), (0, 0, 0, 0)))
        panel.alpha_composite(self._rules(width, height, thin=True))
        return panel

    def compose_head(self, width: int, height: int = HEAD_HEIGHT):
        """The caption: the thin border strip along its foot, under the title, so no cover is needed."""
        layer = Image.new('RGBA', (width, height), (0, 0, 0, 0))
        rule = _longest_run(self._texture('shared_border_horizontal_1'))
        layer.alpha_composite(_fit(rule, width, rule.height), (0, height - rule.height))
        return layer

    def compose_cap(self, side: str, height: int = HEAD_HEIGHT):
        """Nothing: the caption's rule runs under the title."""
        return Image.new('RGBA', (1, height), (0, 0, 0, 0))

    def compose_button(self, width: int, height: int):
        """A button: `shared_button_long_off`, its burnt-edged parchment plate, stretched to size."""
        return _fit(self._texture('shared_button_long_off', (0, 0, 177, 44)), width, height)

    def _scroll_part(self, crop: tuple, height: int):
        """One all_general_scrollbar piece at the track's width."""
        return _fit(self._texture('all_general_scrollbar', crop), SCROLL_W, height)

    def compose_scrollbar(self, height: int):
        """The scroll track: Oblivion's line column with its barbed arrow at each end."""
        layer = Image.new('RGBA', (SCROLL_W, height), (0, 0, 0, 0))
        layer.alpha_composite(self._scroll_part(SCROLL_TRACK, max(1, height - 2 * SCROLL_END)), (0, SCROLL_END))
        layer.alpha_composite(self._scroll_part(SCROLL_UP, SCROLL_END), (0, 0))
        layer.alpha_composite(self._scroll_part(SCROLL_DOWN, SCROLL_END), (0, height - SCROLL_END))
        return layer

    def compose_thumb(self, width: int, height: int):
        """The twisted-rope marker, stretched to the thumb."""
        return _fit(self._texture('all_general_scrollbar', SCROLL_MARKER), width, height)

    def compose_line(self, width: int):
        """The list rule: the thin border strip in a 2 px strip."""
        return _fit(_longest_run(self._texture('shared_border_horizontal_1')), width, 2)

    def _bar(self, width: int, height: int, crop: tuple, fraction: float):
        """A gold-rimmed track with the `crop` fill (its painted rows only) stretched over `fraction` of it."""
        panel = Image.new('RGBA', (width, height), RIM)
        panel.paste(RIM_SHADE, (1, 1, width - 1, height - 1))
        panel.paste(PAPER_RGBA, (2, 2, width - 2, height - 2))
        filled = round((width - 4) * max(0.0, min(1.0, fraction)))
        if filled > 0:
            fill = self._texture('all_fill_bars', crop)
            panel.alpha_composite(_fit(fill.crop(fill.getbbox()), filled, height - 4), (2, 2))
        return panel

    def compose_stat_bar(self, width: int, height: int, rgb: tuple):
        """A full meter in Oblivion's own fill for the stat (Health's red, Magicka's blue, Fatigue's green)."""
        return self._bar(width, height, _nearest_fill(rgb), 1.0)

    def compose_bar(self, width: int, height: int, fraction: float):
        """The disposition meter: Fatigue's green fill to `fraction`."""
        return self._bar(width, height, FILLS[(0, 150, 60)], fraction)
