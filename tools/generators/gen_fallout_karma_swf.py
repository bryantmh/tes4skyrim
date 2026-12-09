"""Compose Fallout's karma notice movie, Interface/fallout_karma.swf, from the Fallout install's own icons.

RewardKarma queues its notice with a picture (FNV 0x0094fd30): the settings `sKarmaMinorGainedImage`,
`sKarmaMajorGainedImage`, `sKarmaMinorLostImage` and `sKarmaMajorLostImage` name a texture each. The movie holds them as `Icon0` .. `Icon3`
(karma_notice.h's order) beside one `Text` field, all in the sprite `Notice` at the stage's top left, where Skyrim
shows its own notices. It carries no ActionScript: LegacyRuntime sets the text and the one visible icon. The icons are
Bethesda's, so packaging composes the movie from the player's install and the repo never holds a built copy.

See: docs/commentary/tes_runtime_karma.md#notice
"""

import os
import struct
from pathlib import Path

from asset_convert.sources import source_registry
from asset_convert.sources.bsa_extract import get_bsa_files, read_bsa_files
from asset_convert.ui.swf import (Swf, Tag, define_bits_lossless2, define_shape3_bitmap_rects, define_sprite,
                                  pack_rect, place_object2)
from asset_convert.ui.menu_art_fallout import tinted
from asset_convert.ui.ui_menus import premultiplied_argb, to_image
from core.chargen_source import exported_plugins
from tes5_import.base.text_reader import parse_export_file
from tools.generators.gen_morrowind_menu_swf import (ALIGN_LEFT, CHAR_FONT, STAGE_H, STAGE_W, TAG_END,
                                                     TAG_FILE_ATTRIBUTES, TAG_SET_BACKGROUND_COLOR, TAG_SHOW_FRAME,
                                                     TWIP, define_edit_text, import_font)

#: The movie's name under Interface/, as LegacyRuntime loads it.
MOVIE = 'fallout_karma.swf'

#: The settings naming each notice's picture, in the runtime's icon order.
IMAGE_SETTINGS = ('sKarmaMinorGainedImage', 'sKarmaMajorGainedImage', 'sKarmaMinorLostImage', 'sKarmaMajorLostImage')

#: Where the notice sits on the stage, the icon's side, and the text beside it (pixels).
NOTICE_AT = (44, 36)
ICON_PX = 64
TEXT_RECT = (ICON_PX + 10, 18, 700, 36)
TEXT_PX = 22
TEXT_RGB = (255, 255, 255)

#: Character ids: the text, then a bitmap, shape and sprite per icon, then the notice.
_CHAR_TEXT = 20
_CHAR_ICONS = 30
_CHAR_NOTICE = 60


def _image_paths(record_folder: str) -> dict:
    """{setting: texture path} of the picture settings a game's GMST export carries."""
    path = os.path.join(record_folder, 'GMST.txt')
    rows = parse_export_file(path) if os.path.isfile(path) else []
    found = {rec.get('EditorID'): rec.get('DATA.Value', '') for rec in rows}
    return {name: 'textures\\' + found[name].replace('\\\\', '\\') for name in IMAGE_SETTINGS if found.get(name)}


def read_textures(data_dir: Path, plugin: str, wanted: set) -> dict:
    """{lowercase texture path: DDS bytes} of each wanted texture, loose files first, then the plugin's archives."""
    found = {}
    for rel in wanted:
        loose = data_dir / rel.replace('\\', '/')
        if loose.is_file():
            found[rel.lower()] = loose.read_bytes()
    for bsa in get_bsa_files(data_dir, plugin):
        missing = {rel for rel in wanted if rel.lower() not in found}
        if not missing:
            break
        found.update(read_bsa_files(bsa, missing))
    return found


def karma_images(export_root) -> list:
    """The four notice icons as images, from the first exported game whose settings and install have all four;
    [] when none does."""
    for plugin, folder in exported_plugins(export_root).items():
        paths = _image_paths(folder)
        data_dir = source_registry.directory_for(export_root, plugin) if len(paths) == len(IMAGE_SETTINGS) else None
        if not data_dir:
            continue
        data = read_textures(Path(data_dir), plugin, set(paths.values()))
        if all(paths[name].lower() in data for name in IMAGE_SETTINGS):
            return [to_image(data[paths[name].lower()]) for name in IMAGE_SETTINGS]
    return []


def _icon_tags(index: int, image) -> list:
    """Bitmap, shape and sprite of icon `index`, fitted to ICON_PX."""
    bitmap = _CHAR_ICONS + 3 * index
    icon = image.convert('RGBA').resize((ICON_PX, ICON_PX))
    return [define_bits_lossless2(bitmap, ICON_PX, ICON_PX, premultiplied_argb(icon)),
            define_shape3_bitmap_rects(bitmap + 1, [(bitmap, 0, 0, ICON_PX, ICON_PX)]),
            define_sprite(bitmap + 2, [place_object2(depth=1, character_id=bitmap + 1)])]


def karma_notice_movie(images: list, rgb: tuple = TEXT_RGB) -> Swf:
    """The notice movie in Fallout color `rgb`: `Notice` holding `Icon0` .. `Icon3` (one per image, in
    IMAGE_SETTINGS order) and `Text`."""
    tags = [Tag(TAG_FILE_ATTRIBUTES, struct.pack('<I', 0)), Tag(TAG_SET_BACKGROUND_COLOR, bytes([0, 0, 0])),
            import_font(),
            define_edit_text(_CHAR_TEXT, *TEXT_RECT, '', '', font_id=CHAR_FONT, rgb=rgb,
                             height=TEXT_PX * TWIP, align=ALIGN_LEFT)]
    for index, image in enumerate(images):
        tags += _icon_tags(index, tinted(image, rgb))
    parts = [place_object2(depth=1 + i, character_id=_CHAR_ICONS + 3 * i + 2, name=f'Icon{i}')
             for i in range(len(images))]
    parts.append(place_object2(depth=10, character_id=_CHAR_TEXT, name='Text'))
    tags += [define_sprite(_CHAR_NOTICE, parts),
             place_object2(depth=1, character_id=_CHAR_NOTICE, name='Notice', translate=NOTICE_AT),
             Tag(TAG_SHOW_FRAME, b''), Tag(TAG_END, b'')]
    return Swf(version=9, frame_size=pack_rect(0, STAGE_W * TWIP, 0, STAGE_H * TWIP),
               framerate=(24 << 8), framecount=1, tags=tags)
