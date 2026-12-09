"""
Which look the runtime's menus are built in, and whose icons they carry.

Two choices, made apart:

- the LOOK: `morrowind` (Morrowind's own frame art) or `skyrim` (drawn here,
  needing nothing);
- the ICONS: `morrowind` (`icons\\k`, `textures\\levelup`, the gold coin) or
  `oblivion` (`textures\\menus`).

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
from asset_convert.ui.skyrim_menu_art import SkyrimArt
from asset_convert.ui.ui_menus import to_image
from script_convert.message_menus import birthsign_key

#: conversion_config.json keys for the two choices, and the values each takes.
MENU_STYLE_KEY, MENU_ICONS_KEY = 'menuStyle', 'menuIcons'
STYLE_MORROWIND, STYLE_SKYRIM, STYLE_OBLIVION = 'morrowind', 'skyrim', 'oblivion'
STYLE_FALLOUT_GREEN, STYLE_FALLOUT_AMBER, STYLE_FALLOUT_WHITE = 'fallout_green', 'fallout_amber', 'fallout_white'
FALLOUT_STYLES = (STYLE_FALLOUT_GREEN, STYLE_FALLOUT_AMBER, STYLE_FALLOUT_WHITE)
STYLES = (STYLE_MORROWIND, STYLE_OBLIVION, STYLE_SKYRIM) + FALLOUT_STYLES
ICONS_MORROWIND, ICONS_OBLIVION, ICONS_FALLOUT = 'morrowind', 'oblivion', 'fallout'
ICON_SETS = (ICONS_MORROWIND, ICONS_OBLIVION, ICONS_FALLOUT)

#: The file that marks each game's menu art in an install.
MORROWIND_MARK = TEXTURES + chr(92) + FRAME['top'] + '.dds'
OBLIVION_MARK = chr(92).join(('textures', 'menus', 'level_up', 'attributes_icons',
                              'attributes_icon_strength.dds'))

#: Oblivion's attribute icons (textures\menus\level_up\attributes_icons), in TES3 order.
OB_ATTRIBUTES = ('strength', 'intelligence', 'willpower', 'agility', 'speed',
                 'endurance', 'personality', 'luck')

#: Each Skyrim skill (actor value 6..23) as Oblivion pictures it (textures\menus\class\attributes).
OB_SKILLS = {6: 'blade', 7: 'blunt', 8: 'marksman', 9: 'block', 10: 'armorer',
             11: 'heavy_armor', 12: 'light_armor', 13: 'sneak', 14: 'security',
             15: 'sneak', 16: 'alchemy', 17: 'speechcraft', 18: 'alteration',
             19: 'conjuration', 20: 'destruction', 21: 'illusion',
             22: 'restoration', 23: 'mysticism'}

#: The custom skills, in custom_skills.cpp's order: their tooltip icons are TipCustom0..3.
CUSTOM_SKILLS = ('guns', 'explosives', 'science', 'unarmored')

#: Oblivion-style pictures for skills Oblivion has none for; nothing in them is Oblivion's, so they ship.
SHIPPED_OBLIVION = Path(__file__).resolve().parents[1] / 'generated' / 'skill_icons' / 'oblivion'
OB_MADE_SKILLS = {15: 'pickpocket', 23: 'enchanting'}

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
    """`{'morrowind': bool, 'oblivion': bool, 'fallout': bool}`: whose menu art an install supplies."""
    morrowind, oblivion = _available(str(export_root))
    return {ICONS_MORROWIND: morrowind, ICONS_OBLIVION: oblivion, ICONS_FALLOUT: has_fallout_art(export_root)}


# ---------------------------------------------------------------------------
# Oblivion's icons, and none
# ---------------------------------------------------------------------------

def _drawn_coin():
    """A plain gold disc."""
    image = Image.new('RGBA', (COIN_PIXELS, COIN_PIXELS), (0, 0, 0, 0))
    ImageDraw.Draw(image).ellipse((2, 2, COIN_PIXELS - 3, COIN_PIXELS - 3),
                                  fill=COIN_RGBA, outline=(120, 90, 20, 255))
    return image


def fit_picture(image, size: tuple):
    """`image`'s painted part, whole, centered in a transparent `size`."""
    painted = image.crop(image.getbbox() or (0, 0, *image.size))
    scale = min(size[0] / painted.width, size[1] / painted.height)
    painted = painted.resize((max(1, round(painted.width * scale)),
                              max(1, round(painted.height * scale))), Image.LANCZOS)
    out = Image.new('RGBA', size, (0, 0, 0, 0))
    out.alpha_composite(painted, ((size[0] - painted.width) // 2,
                                  (size[1] - painted.height) // 2))
    return out


def sign_pictures(files, folder: str) -> dict:
    """{sign key: picture fitted into the class picture's shape} for every texture in `folder`."""
    out = {}
    for path in sorted(files.under(folder)):
        data = files.read(path) if path.endswith('.dds') else None
        if data:
            out.setdefault(birthsign_key(path), fit_picture(to_image(data), CLASS_PIXELS))
    return out


def shipped_oblivion(name: str):
    """The shipped Oblivion-style picture `name`, RGBA, or None."""
    path = SHIPPED_OBLIVION / f'load_image_{name}_small.png'
    return Image.open(path).convert('RGBA') if path.is_file() else None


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

    def skill(self, av: int):
        """Skyrim skill `av`'s picture: a shipped one where Oblivion has none, else its nearest Oblivion skill's."""
        if av in OB_MADE_SKILLS:
            return shipped_oblivion(OB_MADE_SKILLS[av])
        return self._load('class', 'attributes', f'load_image_{OB_SKILLS[av]}_small.dds')

    def custom(self, key: str):
        """Custom skill `key`'s shipped picture, or None."""
        return shipped_oblivion(key)

    def class_image(self, name: str):
        """The class painting for `name`, fitted whole into the level-up picture's shape."""
        image = self._load('level_up', 'class_creation', f'class_creation_{name}.dds')
        return fit_picture(image, CLASS_PIXELS) if image else None

    def coin(self):
        """The gold icon, or a drawn coin."""
        return self._load('icons', 'clutter', 'icongold.dds') or _drawn_coin()

    def birthsigns(self) -> dict:
        """{sign key: painting} for every sign an install paints."""
        return sign_pictures(self.files, chr(92).join(('textures', 'menus', 'birthsign')))


class NoIcons:
    """No install supplies icons: none, and a drawn coin."""

    def attribute(self, _index: int):
        """None."""
        return None

    def skill(self, _av: int):
        """None."""
        return None

    def custom(self, _key: str):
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

def resolve(export_root, style=None, icons=None) -> tuple:
    """`(style, icons)` as built: an unset style is Morrowind's when its art is
    installed, else Skyrim's; unset or missing icons are Morrowind's, else
    Oblivion's, else Fallout's, else None."""
    have = available(export_root)
    if style not in STYLES:
        style = STYLE_MORROWIND if have[ICONS_MORROWIND] else STYLE_SKYRIM
    if icons not in ICON_SETS or not have[icons]:
        icons = next((name for name in ICON_SETS if have[name]), None)
    return style, icons


def menu_art(export_root, style=None, icons=None):
    """The art object for the chosen look and icons. A Morrowind look with no
    install holding its art raises `MissingArtError` at the first texture."""
    style, icons = resolve(export_root, style, icons)
    morrowind, oblivion = art_sources(str(export_root))
    tint = fallout_tint(style)
    icon_set = (MorrowindIcons(morrowind) if icons == ICONS_MORROWIND
                else OblivionIcons(oblivion) if icons == ICONS_OBLIVION
                else FalloutIcons(fallout_sources(str(export_root)), icon_tint(style)) if icons == ICONS_FALLOUT
                else NoIcons())
    if style == STYLE_MORROWIND:
        return MorrowindArt(morrowind, icon_set)
    if style == STYLE_OBLIVION:
        return OblivionArt(oblivion, icon_set)
    if style in FALLOUT_STYLES:
        return FalloutArt(tint, icon_set, fallout_font(str(export_root)))
    return SkyrimArt(icon_set)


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
