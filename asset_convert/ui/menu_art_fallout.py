"""
Fallout's icon set: the Vault Boy pictures, read from the player's Fallout 3 or
New Vegas install and tinted in the chosen Fallout color.

Fallout has pictures for its own SPECIAL and skills only; every other icon the
sheet needs is a Vault Boy picture from a perk, weapon, apparel or item, each
one shipped by both games (checked against Fallout 3's `Fallout - Textures.bsa`
and New Vegas's `Fallout - Textures2.bsa`). Nothing here is committed.

The colors: Fallout 3's HUD and Pip-Boy green is Fallout_default.ini's
iSystemColorHUDMain*; New Vegas's amber is FalloutNV.exe's SystemColorManager
default for HUDMain and Pipboy (fnv_decomp interfacemanager.cpp); white is neutral.

See: docs/plans/character_sheet.md#icon-sets
"""

import functools
from pathlib import Path

from PIL import Image, ImageDraw

from asset_convert.sources import source_registry
from asset_convert.ui.fallout_font import load as load_font
from asset_convert.ui.game_files import FileChain, GameFiles, install_has
from asset_convert.ui.morrowind_menu_art import HEAD_HEIGHT, SCROLL_END, SCROLL_W
from asset_convert.ui.pictures import PICTURE, fit_picture
from asset_convert.ui.ui_menus import to_image

#: Fallout's archives, BSA version 104.
FALLOUT_BSA = 104

#: Where Fallout's pictures live, and the one that marks an install holding them.
ICONS = 'textures' + chr(92) + 'interface' + chr(92) + 'icons'
MARK = 'pipboyimages/s.p.e.c.i.a.l/special_strength'

#: Each Fallout color: Fallout 3's green, New Vegas's amber, and a neutral white.
TINTS = {'green': (26, 255, 128), 'amber': (255, 182, 66), 'white': (255, 255, 255)}

#: Both games' HUDAlt, the warning red, for the answer color.
HUD_ALT = (255, 67, 42)

#: The look's window black, its frame's corner radius, a meter segment's width and the gap between segments.
BACKGROUND = (0, 0, 0, 250)
RADIUS = 6
SEGMENT, GAP = 6, 2

#: How far a stat meter's own color is darkened under its number.
STAT_DIM = 0.3

#: How far a lit meter segment is darkened, so the meter's number in the full color reads over it.
LIT_DIM = 0.55

#: Each attribute's picture, TES3 order.
ATTRIBUTES = ('pipboyimages/s.p.e.c.i.a.l/special_strength', 'pipboyimages/s.p.e.c.i.a.l/special_intelligence',
              'pipboyimages/perks/perk_intense training', 'pipboyimages/s.p.e.c.i.a.l/special_agility',
              'pipboyimages/derived statistics/actions_points', 'pipboyimages/s.p.e.c.i.a.l/special_endurance',
              'pipboyimages/s.p.e.c.i.a.l/special_charisma', 'pipboyimages/s.p.e.c.i.a.l/special_luck')

#: The level-up coin: the Nuka-Cola cap.
COIN = 'pipboyimages/items/items_nuka_cola_cap'

#: Fallout has no classes or birthsigns: a perk's Vault Boy stands for each, all of them in both games' archives.
PERK = 'pipboyimages/perks/perk_'
CLASS_PERKS = {
    'acrobat': 'paralyzing palm', 'agent': 'mysterious stranger', 'archer': 'sniper', 'assassin': 'ninja',
    'barbarian': 'nerd rage!', 'bard': 'child at heart', 'battlemage': 'ms04strength', 'crusader': 'lawbringer',
    'healer': 'chemist', 'knight': 'action boy', 'mage': 'comprehension', 'monk': 'iron fist',
    'nightblade': 'night_person', 'pilgrim': 'strong back', 'rogue': 'scoundrel', 'scout': 'explorer',
    'sorcerer': 'ms04perception', 'spellsword': 'pyromaniac', 'thief': 'thief', 'warrior': 'toughness',
    'witchhunter': 'contract killer'}
SIGN_PERKS = {
    'apprentice': 'educated', 'atronach': 'cyborg', 'lady': 'black_widow', 'lord': 'dream crusher', 'lover': 'lady_killer',
    'mage': 'solar powered', 'ritual': 'life giver', 'serpent': 'animal friend', 'shadow': 'grim_reaper',
    'steed': 'silent running', 'thief': 'scrounger', 'tower': 'infiltrator', 'warrior': 'size_matters'}


# ---------------------------------------------------------------------------
# The Fallout icons
# ---------------------------------------------------------------------------

def _path(rel: str) -> str:
    """`rel` (forward slashes, no extension) as its stored path under the icons folder, or a DLC's own."""
    folder = 'textures' if '/interface/icons/' in rel else ICONS
    return folder + chr(92) + rel.replace('/', chr(92)) + '.dds'


@functools.lru_cache(maxsize=None)
def fallout_font(export_root: str):
    """Monofonto's glyphs from the registered Fallout installs, or None. Read once per run."""
    return load_font(fallout_sources(str(export_root)))


@functools.lru_cache(maxsize=None)
def fallout_sources(export_root: str) -> FileChain:
    """The registered installs holding Fallout's pictures, in registry order. Read once per run."""
    dirs = [row['path'] for row in source_registry.directories(str(export_root)) if Path(row['path']).is_dir()]
    return FileChain([GameFiles(d, FALLOUT_BSA) for d in dirs if install_has(d, _path(MARK))])


def has_fallout_art(export_root) -> bool:
    """Whether a registered install holds Fallout's pictures."""
    return bool(fallout_sources(str(export_root)))


def tinted(image: Image.Image, rgb: tuple) -> Image.Image:
    """A white-on-transparent picture in color `rgb`."""
    r, g, b, a = image.convert('RGBA').split()
    return Image.merge('RGBA', tuple(c.point(lambda v, k=k: v * k // 255) for c, k in zip((r, g, b), rgb)) + (a,))


class FalloutIcons:
    """Fallout's pictures for every attribute, and its coin, in one color."""

    def __init__(self, files, rgb: tuple = TINTS['white']):
        """Read the pictures from `files`; each is drawn in `rgb`."""
        self.files = files
        self.rgb = rgb

    def picture(self, rel: str):
        """One picture, tinted, or None."""
        data = self.files.read(_path(rel))
        return tinted(to_image(data), self.rgb) if data else None

    def attribute(self, index: int):
        """Attribute `index`'s picture (TES3 order)."""
        return self.picture(ATTRIBUTES[index])

    def perk(self, name: str):
        """One perk's Vault Boy fitted into the class picture's shape, or None."""
        image = self.picture(PERK + name)
        return fit_picture(image, PICTURE) if image else None

    def class_image(self, name: str):
        """The Vault Boy that stands for class `name`, or None."""
        return self.perk(CLASS_PERKS[name]) if name in CLASS_PERKS else None

    def coin(self):
        """The Nuka-Cola cap, cropped to its painted part so it fills the coin's square."""
        image = self.picture(COIN)
        return image.crop(image.getchannel('A').getbbox() or (0, 0, *image.size)) if image else None

    def birthsigns(self) -> dict:
        """{sign key: the Vault Boy that stands for it}."""
        found = {key: self.perk(name) for key, name in SIGN_PERKS.items()}
        return {key: image for key, image in found.items() if image}


# ---------------------------------------------------------------------------
# The Fallout look
# ---------------------------------------------------------------------------

def _mix(a: tuple, b: tuple, t: float) -> tuple:
    """`a` toward `b` by `t`."""
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


def font_colors(rgb: tuple) -> dict:
    """The text colors in `rgb`, keyed like Morrowind.ini's [FontColor]: the color, brighter when
    hovered or pressed, a whiter link, HUDAlt's red for answers, and a dim disabled."""
    white, black = (255, 255, 255), (0, 0, 0)
    return {'normal': _mix(rgb, black, 0.15), 'normal_over': _mix(rgb, white, 0.35),
            'normal_pressed': _mix(rgb, white, 0.6), 'link': _mix(rgb, white, 0.25),
            'link_over': _mix(rgb, white, 0.5), 'link_pressed': _mix(rgb, white, 0.7),
            'answer': HUD_ALT, 'answer_over': _mix(HUD_ALT, white, 0.35),
            'answer_pressed': _mix(HUD_ALT, white, 0.6), 'header': _mix(rgb, white, 0.2),
            'notify': rgb, 'disabled': _mix(rgb, black, 0.55)}


class FalloutArt:
    """Fallout's look in one color: rounded Pip-Boy frames, outlined panes and buttons, segmented meters.

    Drawn, not read, so it needs no install; the same members as `SkyrimArt`.
    See: docs/plans/character_sheet.md#icon-sets
    """

    def __init__(self, tint: str, icons, font=None):
        """The look in Fallout color `tint` (white when unknown), with `icons` and `font` (Monofonto's
        `define_font2` glyphs; None keeps the shared face)."""
        self.tint = tint if tint in TINTS else 'white'
        self.rgb = TINTS[self.tint]
        self.style = f'fallout_{self.tint}'
        self.colors = font_colors(self.rgb)
        self.background = BACKGROUND
        self.cover = BACKGROUND
        self.icons = icons
        self.font = font

    def _ink(self, alpha: int) -> tuple:
        """The color at `alpha`."""
        return (*self.rgb, alpha)

    def compose_frame(self, width: int, height: int, fill=None):
        """A window: a rounded 2 px outline round the fill; without `fill` a faint rounded outline."""
        panel = Image.new('RGBA', (width, height), (0, 0, 0, 0))
        draw = ImageDraw.Draw(panel)
        draw.rounded_rectangle((0, 0, width - 1, height - 1), RADIUS, fill=fill,
                               outline=self._ink(230 if fill else 90), width=2 if fill else 1)
        return panel

    def compose_box(self, width: int, height: int, fill=None):
        """An inset pane: a faint rounded outline."""
        panel = Image.new('RGBA', (width, height), (0, 0, 0, 0))
        ImageDraw.Draw(panel).rounded_rectangle((0, 0, width - 1, height - 1), RADIUS // 2, fill=fill,
                                                outline=self._ink(140))
        return panel

    def compose_head(self, width: int, height: int = HEAD_HEIGHT):
        """The caption: one 2 px rule the plugin's cover parts round the title."""
        layer = Image.new('RGBA', (width, height), (0, 0, 0, 0))
        ImageDraw.Draw(layer).line((0, height // 2, width - 1, height // 2), fill=self._ink(230), width=2)
        return layer

    def compose_cap(self, side: str, height: int = HEAD_HEIGHT):
        """Nothing: the caption rule stops at the title's gap."""
        return Image.new('RGBA', (1, height), (0, 0, 0, 0))

    def compose_button(self, width: int, height: int):
        """A button: a dark plate in a rounded outline."""
        panel = Image.new('RGBA', (width, height), (0, 0, 0, 0))
        ImageDraw.Draw(panel).rounded_rectangle((0, 0, width - 1, height - 1), RADIUS // 2,
                                                fill=(0, 0, 0, 150), outline=self._ink(200))
        return panel

    def compose_scrollbar(self, height: int):
        """A 2 px track with a solid arrow at each end."""
        layer = Image.new('RGBA', (SCROLL_W, height), (0, 0, 0, 0))
        draw, mid, arrow = ImageDraw.Draw(layer), SCROLL_W // 2, 4
        draw.line((mid, SCROLL_END, mid, height - SCROLL_END), fill=self._ink(140), width=2)
        top, bottom = SCROLL_END // 2 - arrow // 2, height - SCROLL_END // 2 + arrow // 2
        draw.polygon([(mid - arrow, top + arrow), (mid + arrow, top + arrow), (mid, top)], fill=self._ink(230))
        draw.polygon([(mid - arrow, bottom - arrow), (mid + arrow, bottom - arrow), (mid, bottom)],
                     fill=self._ink(230))
        return layer

    def compose_thumb(self, width: int, height: int):
        """A solid block in the color, centered on the track."""
        layer = Image.new('RGBA', (width, height), (0, 0, 0, 0))
        left = (width - 6) // 2
        ImageDraw.Draw(layer).rectangle((left, 0, left + 5, height - 1), fill=self._ink(210))
        return layer

    def compose_line(self, width: int):
        """The list rule: a faint 1 px line in a 2 px strip."""
        layer = Image.new('RGBA', (width, 2), (0, 0, 0, 0))
        ImageDraw.Draw(layer).line((0, 0, width - 1, 0), fill=self._ink(110))
        return layer

    def _segments(self, width: int, height: int, filled: int, lit: tuple):
        """An outlined meter, its first `filled` pixels lit in `lit` segments, as Fallout's HUD meters."""
        panel = Image.new('RGBA', (width, height), (0, 0, 0, 200))
        draw = ImageDraw.Draw(panel)
        draw.rectangle((0, 0, width - 1, height - 1), outline=self._ink(200))
        for x in range(2, 2 + max(0, filled), SEGMENT + GAP):
            draw.rectangle((x, 2, min(x + SEGMENT, 2 + filled) - 1, height - 3), fill=(*lit, 255))
        return panel

    def compose_stat_bar(self, width: int, height: int, rgb: tuple):
        """A full meter: a solid fill in the stat's own color (Health red, Magicka blue, Fatigue green), a
        little darkened so the number in the look's color reads over it, in the look's outline."""
        panel = Image.new('RGBA', (width, height), (0, 0, 0, 200))
        draw = ImageDraw.Draw(panel)
        draw.rectangle((0, 0, width - 1, height - 1), outline=self._ink(200))
        draw.rectangle((2, 2, width - 3, height - 3), fill=(*_mix(rgb, (0, 0, 0), STAT_DIM), 255))
        return panel

    def compose_bar(self, width: int, height: int, fraction: float):
        """The disposition meter lit to `fraction`."""
        filled = max(0, min(width - 4, round((width - 4) * fraction)))
        return self._segments(width, height, filled, _mix(self.rgb, (0, 0, 0), LIT_DIM))

