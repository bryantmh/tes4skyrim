"""Compose Fallout's rad meter movie, Interface/fallout_rads.swf, from the Fallout install's own HUD art.

Fallout 3 and New Vegas author the same `RadiationMeter` (menus/main/hud_main_menu.xml): the bracket
`glow_messages_radiation_seperator_right.dds`, the needle `glow_messages_radiation_seperator_arrow.dds` that
HUDMainMenu::UpdateRadMeter (FNV 0x00774090) slides from x 15 to 315 over 0 .. 1000 rads, "+N" for the rads just
taken right-justified at x 237, and the label at x 245. The movie keeps that layout, in Fallout's units, in the sprite
`Meter`, scaled from Fallout's 960-tall HUD to the stage and placed where HUDMainMenu puts it (the top right corner),
with the art untinted white as Skyrim's HUD is: `Pointer` is the needle, `Gain` and `Label` the texts. It carries no ActionScript: LegacyRuntime sets the texts, the needle and the meter's alpha. The art is
Bethesda's, so packaging composes the movie from the player's install and the repo never holds a built copy.

See: docs/commentary/tes_runtime_radiation.md#meter
"""

import os
import struct
from pathlib import Path

from asset_convert.sources import source_registry
from asset_convert.ui.swf import (Swf, Tag, define_bits_lossless2, define_shape3_bitmap_rects, define_sprite,
                                  pack_rect, place_object2)
from asset_convert.ui.menu_art_fallout import tinted
from asset_convert.ui.ui_menus import premultiplied_argb, to_image
from core.chargen_source import exported_plugins
from tools.generators.gen_fallout_karma_swf import read_textures
from tools.generators.gen_morrowind_menu_swf import (ALIGN_LEFT, ALIGN_RIGHT, CHAR_FONT, STAGE_H, STAGE_W, TAG_END,
                                                     TAG_FILE_ATTRIBUTES, TAG_SET_BACKGROUND_COLOR, TAG_SHOW_FRAME,
                                                     TWIP, define_edit_text, import_font)

#: The movie's name under Interface/, as LegacyRuntime loads it.
MOVIE = 'fallout_rads.swf'

#: The bracket and the needle, as hud_main_menu.xml names them.
BRACKET_TEXTURE = 'textures\\interface\\hud\\glow_messages_radiation_seperator_right.dds'
POINTER_TEXTURE = 'textures\\interface\\hud\\glow_messages_radiation_seperator_arrow.dds'

#: hud_main_menu.xml's RadiationMeter bracket, in its own pixels (x, y, w, h).
BRACKET_RECT = (-135, 0, 567, 120)
#: The needle at 0 rads.
POINTER_RECT = (15, 25, 46, 24)
#: The gain, right-justified to x 237, and the label from x 245, both at y 65.
GAIN_RECT = (237 - 120, 65, 120, 44)
LABEL_RECT = (245, 65, 160, 44)
#: Font 7's line (Baked-in_Monofonto_Large.fnt) for both texts: font 8's 52 includes a glow Skyrim's font lacks.
TEXT_UNITS = 36
TEXT_RGB = (255, 255, 255)

#: The height of Fallout's HUD in its own units.
HUD_UNITS_H = 960
#: The safe zone, iSafeZoneX and iSafeZoneY in Fallout_default.ini.
SAFE_ZONE = 15
#: The meter rect's width and the gap HUDMainMenu leaves right of it.
METER_W, RIGHT_GAP = 367, 20

#: The RADS export that marks a game with radiation.
RADS_EXPORT = 'RADS.txt'

#: Character ids: the two texts, the bracket's bitmap and shape, the needle's bitmap, shape and sprite, the meter.
_CHAR_LABEL, _CHAR_GAIN = 20, 21
_CHAR_BRACKET_BMP, _CHAR_BRACKET = 30, 31
_CHAR_POINTER_BMP, _CHAR_POINTER_SHAPE, _CHAR_POINTER = 40, 41, 42
_CHAR_METER = 60


def rads_art(export_root) -> tuple:
    """(bracket, needle) images from the first exported game with radiation whose install has both, loose files
    before archives; None when none does."""
    for plugin, folder in exported_plugins(export_root).items():
        data_dir = source_registry.directory_for(export_root, plugin) if os.path.isfile(
            os.path.join(folder, RADS_EXPORT)) else None
        data = read_textures(Path(data_dir), plugin, {BRACKET_TEXTURE, POINTER_TEXTURE}) if data_dir else {}
        if BRACKET_TEXTURE in data and POINTER_TEXTURE in data:
            return to_image(data[BRACKET_TEXTURE]), to_image(data[POINTER_TEXTURE])
    return None


def _picture(bitmap: int, image, rect: tuple) -> list:
    """Bitmap and shape of `image` drawn at `rect`'s size, the shape's origin at its top left."""
    _, _, w, h = rect
    art = image.convert('RGBA').resize((w, h))
    return [define_bits_lossless2(bitmap, w, h, premultiplied_argb(art)),
            define_shape3_bitmap_rects(bitmap + 1, [(bitmap, 0, 0, w, h)])]


def meter_placement() -> tuple:
    """((x, y), scale) of `Meter` on the stage: HUDMainMenu's `width - 2 safe - 367 - 20`, `2 safe` in Fallout units."""
    scale = STAGE_H / HUD_UNITS_H
    width = STAGE_W / scale
    return ((width - 2 * SAFE_ZONE - METER_W - RIGHT_GAP) * scale, 2 * SAFE_ZONE * scale), scale


def _text(char: int, rect: tuple, align: int, rgb: tuple) -> Tag:
    """One of the meter's text fields in `rgb`, set by the runtime through its instance."""
    return define_edit_text(char, *rect, '', '', font_id=CHAR_FONT, rgb=rgb, height=TEXT_UNITS * TWIP, align=align)


def rads_meter_movie(bracket, pointer, rgb: tuple = TEXT_RGB) -> Swf:
    """The meter movie in Fallout color `rgb`: `Meter` holding the bracket, `Pointer`, `Gain` and `Label`."""
    at, scale = meter_placement()
    tags = [Tag(TAG_FILE_ATTRIBUTES, struct.pack('<I', 0)), Tag(TAG_SET_BACKGROUND_COLOR, bytes([0, 0, 0])),
            import_font(), _text(_CHAR_GAIN, GAIN_RECT, ALIGN_RIGHT, rgb),
            _text(_CHAR_LABEL, LABEL_RECT, ALIGN_LEFT, rgb),
            *_picture(_CHAR_BRACKET_BMP, tinted(bracket, rgb), BRACKET_RECT),
            *_picture(_CHAR_POINTER_BMP, tinted(pointer, rgb), POINTER_RECT),
            define_sprite(_CHAR_POINTER, [place_object2(depth=1, character_id=_CHAR_POINTER_SHAPE)])]
    parts = [place_object2(depth=1, character_id=_CHAR_BRACKET, translate=BRACKET_RECT[:2]),
             place_object2(depth=2, character_id=_CHAR_POINTER, name='Pointer', translate=POINTER_RECT[:2]),
             place_object2(depth=3, character_id=_CHAR_GAIN, name='Gain'),
             place_object2(depth=4, character_id=_CHAR_LABEL, name='Label')]
    tags += [define_sprite(_CHAR_METER, parts),
             place_object2(depth=1, character_id=_CHAR_METER, name='Meter', translate=at, scale=scale),
             Tag(TAG_SHOW_FRAME, b''), Tag(TAG_END, b'')]
    return Swf(version=9, frame_size=pack_rect(0, STAGE_W * TWIP, 0, STAGE_H * TWIP),
               framerate=(24 << 8), framecount=1, tags=tags)
