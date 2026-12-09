"""
Morrowind-style icons for the skills Morrowind has no icon for (Pickpocket, and
the custom Guns, Explosives and Science), made at build time.

Only each glyph's outline ships (`asset_convert/generated/skill_icons/morrowind`,
an 8x mask from `tools/generators/gen_skill_icons.py`). The stone ground and the
ink come from the player's own Morrowind icons of the same specialization: a
glyph pixel of one icon is filled from another's stone at that spot, and the ink
is those icons' commonest dark color. The mask is reduced to 32 px, a pixel more
than about half covered inked fully and a partly covered one inked at 60%, as
Morrowind's own strokes are.

See: docs/plans/character_sheet.md#icon-sets
"""

import functools
from pathlib import Path

from PIL import Image

from asset_convert.ui.morrowind_menu_art import ICONS, MissingArtError, load

#: The shipped outline masks, 8x (256 px).
GLYPHS = Path(__file__).resolve().parents[1] / 'generated' / 'skill_icons' / 'morrowind'

#: Icon size, and the glyph box inside the frame.
SIZE = 32

#: Morrowind's own icons of each specialization, under icons\k: the grounds and ink are rebuilt from them.
SPECIALIZATIONS = {
    'combat': ('combat_armor', 'combat_athletics', 'combat_longblade', 'combat_spear', 'combat_block',
               'combat_axe', 'combat_blunt', 'combat_heavyarmor', 'combat_mediumarmor'),
    'magic': ('magic_alchemy', 'magic_destruction', 'magic_enchant', 'magic_unarmored', 'magic_alteration',
              'magic_illusion', 'magic_conjuration', 'magic_mysticism', 'magic_restoration'),
    'stealth': ('stealth_sneak', 'stealth_security', 'stealth_marksman', 'stealth_mercantile',
                'stealth_handtohand', 'stealth_acrobatics', 'stealth_shortblade', 'stealth_speechcraft',
                'stealth_lightarmor'),
}

#: Brightness below which an icon pixel is glyph, not stone; and the ink's.
STONE_FLOOR = 70
INK_CEILING = 45

#: Coverage of a 32 px pixel below which it stays stone, and above which it is inked fully.
COVER_MIN = 0.22
COVER_FULL = 0.55
PARTIAL_INK = 0.6


def _lum(p) -> float:
    """Perceived brightness of an RGB pixel."""
    return 0.299 * p[0] + 0.587 * p[1] + 0.114 * p[2]


def _references(files, spec: str) -> list:
    """The installed icons of `spec`, RGB."""
    out = []
    for name in SPECIALIZATIONS[spec]:
        try:
            out.append(load(files, 'k' + chr(92) + name, ICONS).convert('RGB'))
        except MissingArtError:
            continue
    return out


def _ink(icons: list) -> tuple:
    """The commonest dark interior color of `icons`: the glyph ink."""
    counts = {}
    for image in icons:
        for y in range(4, SIZE - 4):
            for x in range(4, SIZE - 4):
                p = image.getpixel((x, y))
                if _lum(p) < INK_CEILING:
                    counts[p] = counts.get(p, 0) + 1
    return max(sorted(counts), key=counts.get)


def _ground(icons: list) -> Image.Image:
    """A glyph-free ground: the least-inked icon, each glyph pixel filled from another icon's stone there."""
    def inked(image):
        return sum(_lum(image.getpixel((x, y))) < STONE_FLOOR for y in range(4, 28) for x in range(4, 28))
    order = sorted(icons, key=inked)
    out = order[0].copy()
    for y in range(3, SIZE - 3):
        for x in range(3, SIZE - 3):
            if _lum(out.getpixel((x, y))) >= STONE_FLOOR:
                continue
            stone = next((p for p in (i.getpixel((x, y)) for i in order[1:]) if _lum(p) >= STONE_FLOOR), None)
            if stone:
                out.putpixel((x, y), stone)
    return out


@functools.lru_cache(maxsize=None)
def _setting(files, spec: str) -> tuple:
    """(ground, ink) for `spec` from `files`, or None when the install has none of its icons."""
    icons = _references(files, spec)
    return (_ground(icons), _ink(icons)) if icons else None


def made_icon(files, name: str):
    """The 32 px icon `name` (`<specialization>_<skill>`), or None without the install's icons or the glyph."""
    path = GLYPHS / f'{name}.png'
    setting = _setting(files, name.split('_', 1)[0]) if path.is_file() else None
    if setting is None:
        return None
    ground, ink = setting
    cover = Image.open(path).convert('L').resize((SIZE, SIZE), Image.BOX)
    out = ground.copy()
    for y in range(SIZE):
        for x in range(SIZE):
            c = cover.getpixel((x, y)) / 255.0
            if c < COVER_MIN:
                continue
            k = 1.0 if c > COVER_FULL else PARTIAL_INK
            p = out.getpixel((x, y))
            out.putpixel((x, y), tuple(round(p[i] * (1 - k) + ink[i] * k) for i in range(3)))
    return out.convert('RGBA')
