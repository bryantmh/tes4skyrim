"""The waveform beside the character sheet's radio stations: Fallout's wave between two tick meters, or a flat line.

It is Fallout's own art from the player's install, laid out as `menus/main/map_menu.xml` has it, in the look's color.
The wave is a strip under a mask; the plugin slides the strip. Without a Fallout install there is none of it.

See: docs/commentary/tes_runtime_side_panel.md#waveform
"""

from functools import lru_cache

from PIL import Image

from asset_convert.ui.menu_art import icon_tint
from asset_convert.ui.menu_art_fallout import tinted
from asset_convert.ui.swf import define_shape3_bitmap_rects, define_shape3_solid_rects, define_sprite, place_object2
from asset_convert.ui.ui_menus import picture_tag
from tools.generators.sheet_doll import interface_art

#: map_menu.xml's MM_WaveformRect: its side, the base line's middle and length, and the edge cropped off a meter.
SIDE, BASE_Y, BASE_W, CROP = 350, 167, 345, 2

#: wave.dds: its width, the share of it radiowave.nif shows at once, its base line, and the rows that hold any wave.
WAVE_W, SHOWN, WAVE_BASE, WAVE_H = 1024, 128, 122, 176

#: The side it has on the sheet, and the scale from map_menu.xml's.
SIZE = 300
SCALE = SIZE / SIDE

#: The strip's scale across and down: the shown share spans the base line, the highest wave reaches the box's top.
ACROSS, DOWN = BASE_W * SCALE / SHOWN, BASE_Y * SCALE / WAVE_BASE

#: The pictures it is made of, under textures/interface.
TEXTURES = ('radio wave/wave', 'shared/meter/tickmark_horiz', 'shared/meter/tickmark_vert')

#: The sprite and its strip, as the plugin names them, and where the strip rests (radiowave.nif's Forward clip).
SPRITE, STRIP, REST = 'Wave', 'Strip', 0.516


@lru_cache(maxsize=1)
def wave_art() -> dict:
    """The waveform's pictures by texture name, or {} without a Fallout."""
    return interface_art(TEXTURES)


def _meters(art: dict, rgb: tuple) -> Image.Image:
    """The tick meters along the box's foot and right side."""
    across, down = (tinted(art[name], rgb) for name in TEXTURES[1:])
    across, down = across.crop((0, CROP, *across.size)), down.crop((CROP, 0, *down.size))
    box, wide = Image.new('RGBA', (SIZE, SIZE), (0, 0, 0, 0)), round(down.width * SCALE)
    box.alpha_composite(across.resize((SIZE, wide)), (0, SIZE - wide))
    box.alpha_composite(down.resize((wide, SIZE)), (SIZE - wide, 0))
    return box


def pictures(style: str) -> list:
    """`(name, image, rect)` of the meters and the flat line, in the box's space; [] without a Fallout."""
    art, rgb = wave_art(), icon_tint(style)
    if not art:
        return []
    line = Image.new('RGBA', (round(BASE_W * SCALE), 2), (*rgb, 255))
    return [('WaveMeter', _meters(art, rgb), (0, 0, SIZE, SIZE)),
            ('WaveLine', line, (0, round(BASE_Y * SCALE) - 1, *line.size))]


def wave_tags(char: int, style: str, at: tuple, depth: int) -> list:
    """The moving wave, its box's corner at `at` on the stage, in characters from `char`; [] without a Fallout."""
    if not wave_art():
        return []
    wave = tinted(wave_art()[TEXTURES[0]], icon_tint(style)).crop((0, 0, WAVE_W, WAVE_H))
    strip = Image.new('RGBA', (WAVE_W + SHOWN, WAVE_H), (0, 0, 0, 0))
    strip.paste(wave, (0, 0))
    strip.paste(wave.crop((0, 0, SHOWN, WAVE_H)), (WAVE_W, 0))
    size = (strip.width * ACROSS, WAVE_H * DOWN)
    return [picture_tag(char, strip), define_shape3_bitmap_rects(char + 1, [(char, 0, 0, *size, strip.size)]),
            define_sprite(char + 2, [place_object2(depth=1, character_id=char + 1)]),
            define_shape3_solid_rects(char + 3, [(0, 0, round(BASE_W * SCALE), SIZE)], (0, 0, 0, 255)),
            define_sprite(char + 4, [place_object2(depth=1, character_id=char + 3, clip_depth=2),
                                     place_object2(depth=2, character_id=char + 2, name=STRIP,
                                                   translate=(-REST * WAVE_W * ACROSS, 0))]),
            place_object2(depth=depth, character_id=char + 4, name=SPRITE, translate=at)]


def layout_lines(at: tuple) -> list:
    """The waveform's geometry for the plugin, its box's corner at `at` on the stage."""
    return [f'constexpr int kWaveX = {at[0]};', f'constexpr double kWaveTextureW = {WAVE_W * ACROSS:.3f};']
