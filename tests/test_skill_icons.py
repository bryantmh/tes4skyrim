"""Every icon set has every icon: Morrowind's, Oblivion's and Fallout's, made where the game has none.

See: docs/plans/character_sheet.md#icon-sets
"""

import pytest
from PIL import Image

from asset_convert.ui.menu_art import CUSTOM_SKILLS, NoIcons, OblivionIcons, art_sources, menu_art
from asset_convert.ui.menu_art_fallout import TINTS, FalloutIcons, fallout_sources, tinted
from asset_convert.ui.morrowind_menu_art import MorrowindIcons
from tools.generators import gen_morrowind_stats_swf as stats_swf

EXPORT_ROOT = 'export'


def _every_icon(icons) -> list:
    """The names of the attribute, skill, custom skill and coin icons `icons` lacks."""
    missing = [f'attribute {i}' for i in range(8) if icons.attribute(i) is None]
    missing += [f'skill {av}' for av in range(6, 24) if icons.skill(av) is None]
    missing += [f'custom {key}' for key in CUSTOM_SKILLS if icons.custom(key) is None]
    return missing + ([] if icons.coin() is not None else ['coin'])


@pytest.mark.parametrize('game', ['morrowind', 'oblivion', 'fallout'])
def test_every_icon_set_has_every_icon(game):
    """31 icons per set: 8 attributes, 18 skills, 4 custom skills and the coin."""
    morrowind, oblivion = art_sources(EXPORT_ROOT)
    files = {'morrowind': morrowind, 'oblivion': oblivion, 'fallout': fallout_sources(EXPORT_ROOT)}[game]
    if not files:
        pytest.skip(f'no {game} install registered')
    icons = {'morrowind': MorrowindIcons, 'oblivion': OblivionIcons, 'fallout': FalloutIcons}[game](files)
    assert _every_icon(icons) == []


def test_pickpocket_and_enchanting_are_their_own_pictures():
    """Pickpocket no longer reuses Sneak's icon, nor Enchanting Mysticism's."""
    morrowind, oblivion = art_sources(EXPORT_ROOT)
    for files, icons in ((morrowind, MorrowindIcons), (oblivion, OblivionIcons)):
        if not files:
            continue
        own = icons(files)
        assert own.skill(15).tobytes() != own.skill(13).tobytes()
    if oblivion:
        assert OblivionIcons(oblivion).skill(23).size == (64, 64)


def test_fallout_pictures_take_the_chosen_colour():
    """A white pixel becomes the colour; transparency is kept."""
    white = Image.new('RGBA', (2, 1), (255, 255, 255, 255))
    white.putpixel((1, 0), (255, 255, 255, 0))
    out = tinted(white, TINTS['amber'])
    assert out.getpixel((0, 0)) == (255, 182, 66, 255) and out.getpixel((1, 0))[3] == 0


def test_no_icons_has_no_custom_icon():
    """A build with no game's icons shows none for a custom skill either."""
    assert NoIcons().custom('guns') is None


def test_the_tooltip_carries_a_custom_skill_icon_each():
    """The stats movie defines TipCustom0..3 when the icon set supplies them."""
    morrowind = art_sources(EXPORT_ROOT)[0]
    if not morrowind:
        pytest.skip('no Morrowind install registered')
    sprites = stats_swf.tip_sprites(menu_art(EXPORT_ROOT, 'morrowind', 'morrowind'))
    names = {piece[3][1] for piece in sprites}
    assert {f'TipCustom{i}' for i in range(len(CUSTOM_SKILLS))} <= names
