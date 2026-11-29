"""SkyUI item icons: keyword choice from authored data, and the movies we ship."""

import pytest
from PIL import Image

from asset_convert.ui import swf
from asset_convert.ui.item_glyphs import glyphs
from asset_convert.ui.item_icons import (ICON_PX, TYPE_LABELS, icon_keyword, icon_movie,
                                         script_movie)
from tes5_import.record_types import item_ui_keywords as ui
from tes5_import.record_types.world_falloutnv import register_fallout_source


@pytest.fixture
def fallout():
    """Mark the run as a Fallout source for one test."""
    register_fallout_source({'TERM': [{}]})
    yield
    register_fallout_source({})


def _labels(raw: bytes) -> list:
    """Every frame label in a movie."""
    return [t.data[:-1].decode() for t in swf.Swf.parse(raw).tags if t.code == swf.TAG_FRAME_LABEL]


@pytest.mark.parametrize('rec, sig, key', [
    ({'Signature': 'ARMO', 'MorrowindWearableType': '2'}, 'ARMO', 'LeftPauldron'),
    ({'Signature': 'ARMO', 'MorrowindWearableType': '7'}, 'ARMO', 'RightGauntlet'),
    ({'Signature': 'CLOT', 'MorrowindWearableType': '6'}, 'CLOT', 'LeftGlove'),
    ({'Signature': 'ARMO', 'MorrowindWearableType': '1'}, 'ARMO', None),
    ({'BMDT.BipedFlags': str(1 << 3)}, 'ARMO', 'Greaves'),
    ({'BMDT.BipedFlags': str(1 << 3)}, 'CLOT', 'Pants'),
    ({'BMDT.BipedFlags': str((1 << 2) | (1 << 3))}, 'CLOT', None),
])
def test_elder_scrolls_type_keys(rec, sig, key):
    """Morrowind types and Oblivion's lower-body-only pieces get a type; whole-body pieces do not."""
    register_fallout_source({})
    assert ui.type_key(rec, sig, False) == key


def test_fallout_guns_and_ammo(fallout):
    """A gun's label comes from its anim type, ammo is Ammo, and melee keeps Skyrim's own."""
    assert ui.type_key({'DNAM.FalloutAnimType': '3'}, 'WEAP', True) == 'Pistol'
    assert ui.type_key({'DNAM.FalloutAnimType': '6'}, 'WEAP', True) == 'AutomaticRifle'
    assert ui.type_key({'DNAM.FalloutAnimType': '1'}, 'WEAP', True) is None
    assert ui.type_key({}, 'AMMO', True) == 'Ammo'
    assert all(key in TYPE_LABELS for key in ui.GUN_TYPES.values())


def test_pipboy_frame_names(fallout):
    """A picture's frame is its path below pipboyimages, keyword-safe, from ICON or Male.Icon."""
    rec = {'Male.Icon': 'Interface\\\\Icons\\\\PipboyImages\\\\Apparel\\\\Leather Armor.dds'}
    assert ui.picture_frame(ui.picture_path(rec)) == 'apparel_leather_armor'


class _Writer:
    """Records the KYWDs written and mints sequential FormIDs."""

    def __init__(self):
        self.written = []

    def derive_formid(self, _site, key):
        """A FormID per key."""
        return 0x800 + len(self.written)

    def add_record(self, sig, data):
        """Remember a written record."""
        self.written.append((sig, data))


def test_prepare_writes_each_keyword_once():
    """Two Morrowind left pauldrons share one type and one icon keyword."""
    register_fallout_source({})
    recs = [{'FormID': f'0000{n}', 'Signature': 'ARMO', 'MorrowindWearableType': '2'} for n in (10, 11)]
    writer = _Writer()
    assert ui.prepare({'ARMO': recs}, writer, None, 'Morrowind.esm', {}) == 2
    assert ui.item_keywords(recs[0]) == ui.item_keywords(recs[1]) == [0x800, 0x801]
    assert b'TESRT_Icon_TESRuntime__LeftPauldron' in writer.written[1][1]


def test_missing_picture_keeps_skyui_icon(fallout):
    """A Fallout item whose picture was not found gets its type but no icon keyword."""
    rec = {'FormID': '00000020', 'DNAM.FalloutAnimType': '3', 'ICON': 'Interface\\\\Icons\\\\PipboyImages\\\\Weapons\\\\x.dds'}
    writer = _Writer()
    ui.prepare({'WEAP': [rec], 'TERM': [{}]}, writer, None, 'FalloutNV.esm', {})
    assert len(ui.item_keywords(rec)) == 1
    ui.prepare({'WEAP': [rec], 'TERM': [{}]}, _Writer(), None, 'FalloutNV.esm', {'weapons_x': None})
    assert len(ui.item_keywords(rec)) == 2


def test_icon_movie_frames():
    """An icon movie stops on an empty first frame and labels one frame per picture."""
    pictures = {'b': Image.new('RGBA', (256, 256), (255, 255, 255, 200)),
                'a': Image.new('RGBA', (64, 32), (255, 255, 255, 255))}
    movie = swf.Swf.parse(icon_movie(pictures))
    assert movie.framecount == 3
    assert _labels(icon_movie(pictures)) == ['a', 'b']


def test_every_drawn_symbol_has_a_label():
    """Each drawn symbol is a type the hook names, white on transparent, at icon size."""
    drawn = glyphs()
    assert set(drawn) <= set(TYPE_LABELS)
    for image in drawn.values():
        assert image.size == (ICON_PX, ICON_PX)
        assert image.getextrema()[0] == (0, 255) and image.getextrema()[3][1] == 255


def test_script_movie_names_the_skyui_classes():
    """The hook script wraps SkyUI's icon setter and list entry and reads our keyword prefixes."""
    body = b''.join(t.data for t in swf.Swf.parse(script_movie()).tags if t.code == swf.TAG_DO_ACTION)
    for name in (b'InventoryIconSetter', b'InventoryListEntry', b'TESRT_Type_', b'TESRT_Icon_', b'Left Shoulder'):
        assert name in body
    assert icon_keyword('FalloutNV', 'weapons_x') == 'TESRT_Icon_FalloutNV__weapons_x'
