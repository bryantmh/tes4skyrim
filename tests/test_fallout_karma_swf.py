"""Fallout's karma notice movie: its four icons and text field, and where the icons come from.

See: docs/commentary/tes_runtime_karma.md#notice
"""

from PIL import Image

from asset_convert.ui import swf
from tools.generators.gen_fallout_karma_swf import IMAGE_SETTINGS, _image_paths, karma_notice_movie


def test_the_movie_names_the_notice_its_four_icons_and_its_text():
    """LegacyRuntime finds `_root.Notice`, `Icon0` .. `Icon3` and `Text` by name."""
    images = [Image.new('RGBA', (128, 128), (255, 255, 255, 255 - 40 * i)) for i in range(4)]
    raw = karma_notice_movie(images).serialize(compress=False)
    for name in (b'Notice\x00', b'Icon0\x00', b'Icon3\x00', b'Text\x00'):
        assert name in raw
    bitmaps = [t for t in swf.Swf.parse(raw).tags if t.code == swf.TAG_DEFINE_BITS_LOSSLESS_2]
    assert len(bitmaps) == 4


def test_the_icon_paths_come_from_the_games_settings(tmp_path):
    """Each `sKarma*Image` GMST names a texture under textures\\; a game missing one is listed without it."""
    rows = [f'---RECORD_BEGIN---\nSignature=GMST\nFormID=0000{i}\nEditorID={name}\n'
            f'DATA.Value=Interface\\\\Icons\\\\karma{i}.dds\n---RECORD_END---\n'
            for i, name in enumerate(IMAGE_SETTINGS[:3])]
    (tmp_path / 'GMST.txt').write_text(''.join(rows), encoding='utf-8')
    paths = _image_paths(str(tmp_path))
    assert sorted(paths) == sorted(IMAGE_SETTINGS[:3])
    assert paths[IMAGE_SETTINGS[0]] == 'textures\\Interface\\Icons\\karma0.dds'
