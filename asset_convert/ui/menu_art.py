"""
Which look the runtime's menus are built in, and whose icons they carry.

Two choices, made apart:

- the LOOK: `morrowind` (Morrowind's own frame art) or `skyrim` (drawn here,
  needing nothing);
- the ICONS: `morrowind` (`icons\\k`, `textures\\levelup`, the gold coin) or
  `oblivion` (`textures\\menus`).

The packager builds every pair (`buildable`) and the player switches between
them in the MCM; the choice here is the one they start with.

Both come from the registered GAME INSTALLS (`source_registry.directories`,
never imported mods), each indexed once for the file that marks its art --
whatever the plugin is called, so Arktwend's Data Files supply Morrowind's and
Nehrim's supply Oblivion's. A choice left unset, or naming art no install
has, falls to what is there: Morrowind's when found, else the other. The
choices are `menuStyle` and `menuIcons` in conversion_config.json.

See: docs/commentary/morrowind_runtime.md#menu-styles
"""

import functools
from pathlib import Path

from PIL import Image, ImageDraw

from asset_convert.sources import source_registry
from asset_convert.ui.game_files import FileChain, GameFiles, install_has
from asset_convert.ui import morrowind_menu_art, oblivion_menu_art
from asset_convert.ui.menu_art_fallout import (TINTS, FalloutArt, FalloutIcons, fallout_font, fallout_sources,
                                               has_fallout_art)
from asset_convert.ui.morrowind_menu_art import (FRAME, TEXTURES, MorrowindArt,
                                                 MorrowindIcons)
from asset_convert.ui.oblivion_menu_art import OblivionArt
from asset_convert.ui.pictures import PICTURE, fit_picture
from asset_convert.ui import skyrim_icons
from asset_convert.ui.skyrim_font import filled, skyrim_font
from asset_convert.ui.skyrim_menu_art import SkyrimArt
from asset_convert.ui.ttf_glyphs import mystic_cards
from asset_convert.ui.ui_menus import to_image
from script_convert.message_menus import birthsign_key

#: conversion_config.json keys for the two choices, and the values each takes.
MENU_STYLE_KEY, MENU_ICONS_KEY = 'menuStyle', 'menuIcons'
#: Whether a new character is asked for a class and a birthsign: 'on' (the default) or 'off'.
CHARGEN_MENUS_KEY, CHARGEN_OFF = 'chargenMenus', 'off'
STYLE_MORROWIND, STYLE_SKYRIM, STYLE_OBLIVION = 'morrowind', 'skyrim', 'oblivion'
STYLE_FALLOUT_GREEN, STYLE_FALLOUT_AMBER, STYLE_FALLOUT_WHITE = 'fallout_green', 'fallout_amber', 'fallout_white'
FALLOUT_STYLES = (STYLE_FALLOUT_GREEN, STYLE_FALLOUT_AMBER, STYLE_FALLOUT_WHITE)
STYLES = (STYLE_MORROWIND, STYLE_OBLIVION, STYLE_SKYRIM) + FALLOUT_STYLES
ICONS_MORROWIND, ICONS_OBLIVION, ICONS_FALLOUT = 'morrowind', 'oblivion', 'fallout'
ICONS_SKYRIM, ICONS_SKYRIM_BLUE = 'skyrim', 'skyrim_blue'
ICON_SETS = (ICONS_MORROWIND, ICONS_OBLIVION, ICONS_FALLOUT, ICONS_SKYRIM, ICONS_SKYRIM_BLUE)

#: The look and icons of the game whose land the player is in, and the number the runtime knows it by.
AUTOMATIC, AUTOMATIC_INDEX = 'automatic', 16

#: The looks made of a game's own art, by the art they need; the others are drawn.
STYLE_NEEDS = {STYLE_MORROWIND: ICONS_MORROWIND, STYLE_OBLIVION: ICONS_OBLIVION}

#: The file that marks each game's menu art in an install.
MORROWIND_MARK = TEXTURES + chr(92) + FRAME['top'] + '.dds'
OBLIVION_MARK = chr(92).join(('textures', 'menus', 'level_up', 'attributes_icons',
                              'attributes_icon_strength.dds'))

#: Oblivion's attribute icons (textures\menus\level_up\attributes_icons), in TES3 order.
OB_ATTRIBUTES = ('strength', 'intelligence', 'willpower', 'agility', 'speed',
                 'endurance', 'personality', 'luck')

#: The level-up picture's own size (Morrowind's 256x128), which Oblivion's tall paintings are fitted into.
CLASS_PIXELS = (256, 128)

#: A drawn coin for a build with no game's gold icon: gold, 32 px.
COIN_PIXELS = 32
COIN_RGBA = (214, 170, 60, 255)


# ---------------------------------------------------------------------------
# The installs' art
# ---------------------------------------------------------------------------

@functools.lru_cache(maxsize=None)
def art_sources(export_root: str) -> tuple:
    """`(Morrowind art, Oblivion art)`: a FileChain each over the registered
    installs that hold that game's menu art, in registry order. Read once per run."""
    morrowind, oblivion = [], []
    for row in source_registry.directories(str(export_root)):
        if not Path(row['path']).is_dir():
            continue
        files = GameFiles(row['path'])
        if files.has(MORROWIND_MARK):
            morrowind.append(files)
        if files.has(OBLIVION_MARK):
            oblivion.append(files)
    return FileChain(morrowind), FileChain(oblivion)


def effect_icons(export_root, paths: dict) -> dict:
    """`{key: image}` for each magic effect icon (`{key: install path}`) an install
    holds: Morrowind's under `icons\\`, Oblivion's under `textures\\menus\\icons\\`."""
    chains = art_sources(str(export_root))
    out = {}
    for key, path in paths.items():
        data = next((d for d in (chain.read(path) for chain in chains) if d), None)
        if data:
            out[key] = to_image(data)
    return out


@functools.lru_cache(maxsize=None)
def _available(export_root: str) -> tuple:
    """(Morrowind art installed, Oblivion art installed) over the registered installs. Read once per run."""
    dirs = [row['path'] for row in source_registry.directories(export_root) if Path(row['path']).is_dir()]
    return (any(install_has(d, MORROWIND_MARK) for d in dirs), any(install_has(d, OBLIVION_MARK) for d in dirs))


def available(export_root) -> dict:
    """{icon set: whether an install supplies its art}."""
    morrowind, oblivion = _available(str(export_root))
    skyrim = skyrim_icons.available()
    return {ICONS_MORROWIND: morrowind, ICONS_OBLIVION: oblivion, ICONS_FALLOUT: has_fallout_art(export_root),
            ICONS_SKYRIM: skyrim, ICONS_SKYRIM_BLUE: skyrim}


# ---------------------------------------------------------------------------
# Oblivion's icons, and none
# ---------------------------------------------------------------------------

def _drawn_coin():
    """A plain gold disc."""
    image = Image.new('RGBA', (COIN_PIXELS, COIN_PIXELS), (0, 0, 0, 0))
    ImageDraw.Draw(image).ellipse((2, 2, COIN_PIXELS - 3, COIN_PIXELS - 3),
                                  fill=COIN_RGBA, outline=(120, 90, 20, 255))
    return image


def sign_pictures(files, folder: str) -> dict:
    """{sign key: picture fitted into the class picture's shape} for every texture in `folder`."""
    out = {}
    for path in sorted(files.under(folder)):
        data = files.read(path) if path.endswith('.dds') else None
        if data:
            out.setdefault(birthsign_key(path), fit_picture(to_image(data), CLASS_PIXELS))
    return out


#: Nehrim's own four birthsigns, painted as cards with a German title across the top of each: the share cut off.
NEHRIM_CARDS = ('krieger', 'magier', 'paladin', 'schurke')
CARD_FOLDER = chr(92).join(('textures', 'menus', 'birthsign'))
CARD_TITLE = 0.15


def nehrim_cards(files) -> dict:
    """{sign key: card without its title} of Nehrim's signs, which every icon set shows; {} without Nehrim."""
    out = {}
    for key in NEHRIM_CARDS:
        data = files.read(CARD_FOLDER + chr(92) + f'birthsign_the {key}.dds')
        if data:
            card = to_image(data)
            card = card.crop(card.getbbox())
            out[key] = fit_picture(card.crop((0, round(card.height * CARD_TITLE), *card.size)), PICTURE)
    return out


class OblivionIcons:
    """Icons from Oblivion-format menu art (`textures\\menus`); None where it has none."""

    def __init__(self, files):
        self.files = files

    def _load(self, *parts: str):
        """One texture under textures\\menus, or None."""
        data = self.files.read(chr(92).join(('textures', 'menus') + parts))
        return to_image(data) if data else None

    def attribute(self, index: int):
        """Attribute `index`'s icon (TES3 order)."""
        return self._load('level_up', 'attributes_icons',
                          f'attributes_icon_{OB_ATTRIBUTES[index]}.dds')

    def class_image(self, name: str):
        """The class painting for `name`, fitted whole into the level-up picture's shape."""
        image = self._load('level_up', 'class_creation', f'class_creation_{name}.dds')
        return fit_picture(image, CLASS_PIXELS) if image else None

    def coin(self):
        """The gold icon, or a drawn coin."""
        return self._load('icons', 'clutter', 'icongold.dds') or _drawn_coin()

    def birthsigns(self) -> dict:
        """{sign key: painting} for every sign an install paints."""
        return {key: image for key, image in sign_pictures(self.files, CARD_FOLDER).items() if key not in NEHRIM_CARDS}


class NoIcons:
    """No install supplies icons: none, and a drawn coin."""

    def __init__(self):
        """No signs' cards either."""
        self.cards = {}

    def attribute(self, _index: int):
        """None."""
        return None

    def class_image(self, _name: str):
        """None."""
        return None

    def coin(self):
        """A drawn coin."""
        return _drawn_coin()

    def birthsigns(self) -> dict:
        """None."""
        return {}


# ---------------------------------------------------------------------------
# The choice
# ---------------------------------------------------------------------------

def buildable(export_root) -> tuple:
    """`(looks, icon sets)` the registered installs can supply, in STYLES' and ICON_SETS' order."""
    have = available(export_root)
    return (tuple(s for s in STYLES if s not in STYLE_NEEDS or have[STYLE_NEEDS[s]]),
            tuple(name for name in ICON_SETS if have[name]))


def menu_index(names: tuple, name) -> int:
    """The number the runtime reads for `name` of STYLES or ICON_SETS, or for AUTOMATIC; 0 for none."""
    return AUTOMATIC_INDEX if name == AUTOMATIC else names.index(name) if name else 0


def forget_installs() -> None:
    """Drop what was read of the registered installs, whose list changed while the program runs."""
    for read in (art_sources, _available, fallout_sources, fallout_font):
        read.cache_clear()


def resolve(export_root, style=None, icons=None) -> tuple:
    """`(style, icons)` the menus start with: what is unset or has no art is AUTOMATIC, or the only one there is."""
    styles, sets = buildable(export_root)
    if style not in (*styles, AUTOMATIC):
        style = AUTOMATIC if len(styles) > 1 else styles[0]
    if icons not in (*sets, AUTOMATIC):
        icons = AUTOMATIC if len(sets) > 1 else next(iter(sets), None)
    return style, icons


def drawn(export_root, style=None, icons=None) -> tuple:
    """`(style, icons)` one set of movies is drawn in. AUTOMATIC is Skyrim's, as in any place no converted game made; an
    unset or missing style is Morrowind's when its art is installed, else Skyrim's; such icons are the first there are."""
    styles, sets = buildable(export_root)
    if style == AUTOMATIC or style not in styles:
        style = STYLE_MORROWIND if style != AUTOMATIC and STYLE_MORROWIND in styles else STYLE_SKYRIM
    icons = ICONS_SKYRIM if icons == AUTOMATIC else icons
    return style, icons if icons in sets else next(iter(sets), None)


def menu_art(export_root, style=None, icons=None):
    """The art object for the look and icons `drawn` settles on."""
    style, icons = drawn(export_root, style, icons)
    morrowind, oblivion = art_sources(str(export_root))
    tint = fallout_tint(style)
    icon_set = (MorrowindIcons(morrowind) if icons == ICONS_MORROWIND
                else OblivionIcons(oblivion) if icons == ICONS_OBLIVION
                else FalloutIcons(fallout_sources(str(export_root)), icon_tint(style)) if icons == ICONS_FALLOUT
                else skyrim_icons.icon_set(icons == ICONS_SKYRIM_BLUE) if icons in (ICONS_SKYRIM, ICONS_SKYRIM_BLUE)
                else NoIcons())
    icon_set.cards = nehrim_cards(oblivion)
    if style == STYLE_MORROWIND:
        return MorrowindArt(morrowind, icon_set)
    if style == STYLE_OBLIVION:
        return OblivionArt(oblivion, icon_set)
    if style in FALLOUT_STYLES:
        return FalloutArt(tint, icon_set, fallout_font(str(export_root)))
    return SkyrimArt(icon_set, filled(skyrim_font(), mystic_cards()))


def icon_tint(style) -> tuple:
    """The color Fallout's one-color pictures take in `style`: a Fallout look's own, else the look's text color
    (Morrowind's gold, Oblivion's brown, Skyrim's white)."""
    if style == STYLE_MORROWIND:
        return morrowind_menu_art.FONT_COLORS['normal']
    if style == STYLE_OBLIVION:
        return oblivion_menu_art.FONT_COLORS['normal']
    return TINTS[fallout_tint(style)] if style in FALLOUT_STYLES else TINTS['white']


def fallout_tint(style) -> str:
    """The Fallout color a look names ('green', 'amber' or 'white'); white for any other look."""
    return style.split('_', 1)[1] if style in FALLOUT_STYLES else 'white'
