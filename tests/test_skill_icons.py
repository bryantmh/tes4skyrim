"""Every icon set has every icon the menus show: the eight attributes and the coin.

See: docs/plans/character_sheet.md#icon-sets
"""

import pytest
from PIL import Image

from asset_convert.ui.menu_art import OblivionIcons, art_sources
from asset_convert.ui.menu_art_fallout import TINTS, FalloutIcons, fallout_sources, tinted
from asset_convert.ui.morrowind_menu_art import MorrowindIcons

EXPORT_ROOT = 'export'


@pytest.mark.parametrize('game', ['morrowind', 'oblivion', 'fallout'])
def test_every_icon_set_has_every_icon(game):
    """Nine icons per set: 8 attributes and the coin."""
    morrowind, oblivion = art_sources(EXPORT_ROOT)
    files = {'morrowind': morrowind, 'oblivion': oblivion, 'fallout': fallout_sources(EXPORT_ROOT)}[game]
    if not files:
        pytest.skip(f'no {game} install registered')
    icons = {'morrowind': MorrowindIcons, 'oblivion': OblivionIcons, 'fallout': FalloutIcons}[game](files)
    assert [i for i in range(8) if icons.attribute(i) is None] == [] and icons.coin() is not None


def test_fallout_pictures_take_the_chosen_colour():
    """A white pixel becomes the colour; transparency is kept."""
    white = Image.new('RGBA', (2, 1), (255, 255, 255, 255))
    white.putpixel((1, 0), (255, 255, 255, 0))
    out = tinted(white, TINTS['amber'])
    assert out.getpixel((0, 0)) == (255, 182, 66, 255) and out.getpixel((1, 0))[3] == 0
