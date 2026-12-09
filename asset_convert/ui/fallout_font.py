"""
Fallout's Monofonto, read from the player's Fallout 3 or New Vegas install, as
SWF `DefineFont2` glyphs for the Fallout menu looks.

🛑 NOT COMMITTED. Like Morrowind's font it is read at build time and only ever
lands in the generated movie.

A `.fnt` is FalloutNV.exe's `FontData` (fnv_decomp include/FontData.h): float
baseline, int texture count, 8 x 36-byte texture names (int, char[32]), then 256
x 56-byte letters (int texture, 4 UV corners, width, height, leading edge,
spacing, top edge). `Font::AddCharacterToShape` places a letter: the pen moves
by its leading edge, the quad spans its width, its top sits `top edge` above the
baseline and its bottom `height` below that, and the pen then moves by width
plus spacing (none when the width is 0). The loader swaps the space's width and
spacing. A `.tex` atlas is int width, int height, then RGBA rows.

Each glyph becomes one rectangle contour per run of lit pixels, so it renders
as the bitmap it is, at the font's own em: the baseline-to-baseline pitch.

See: docs/plans/character_sheet.md#icon-sets
"""

import struct

from asset_convert.ui.swf import FONT_EM

#: The fonts folder, and Fallout's UI face: sFontFile_2, Monofonto_Large.
FONTS = 'textures' + chr(92) + 'fonts' + chr(92)
UI_FONT = 'monofonto_large'

#: The header (baseline, texture count, 8 texture names) and one letter record.
HEADER = 8 + 8 * 36
LETTER = 56

#: Alpha at and above which an atlas pixel is part of its glyph.
LIT = 128

#: The first printable code; the space, which only advances, is the one blank glyph kept.
FIRST_CODE = 32
SPACE = 32


def _letters(raw: bytes) -> list:
    """`[(code, u0, v0, width, height, leading, spacing, top)]` for every letter, the space's swap applied."""
    out = []
    for code in range(256):
        at = HEADER + code * LETTER
        u0, v0 = struct.unpack_from('<2f', raw, at + 4)
        width, height, leading, spacing, top = struct.unpack_from('<5f', raw, at + 36)
        if code == SPACE:
            width, spacing = spacing, width
        out.append((code, u0, v0, width, height, leading, spacing, top))
    return out


def _runs(atlas, x0: int, y0: int, width: int, height: int) -> list:
    """`[(row, first, last)]`: each row's runs of lit pixels inside the glyph's atlas rect."""
    runs = []
    for j in range(height):
        start = None
        for i in range(width + 1):
            lit = i < width and atlas[(y0 + j, x0 + i)] >= LIT
            if lit and start is None:
                start = i
            elif not lit and start is not None:
                runs.append((j, start, i))
                start = None
    return runs


def _contours(runs: list, leading: float, top: float, scale: float) -> list:
    """One closed rectangle contour per run, in FONT_EM units with Y down from the baseline."""
    out = []
    for j, first, last in runs:
        x0, x1 = round((leading + first) * scale), round((leading + last) * scale)
        y0, y1 = round((j - top) * scale), round((j + 1 - top) * scale)
        out.append(((x0, y0), [('l', x1, y0), ('l', x1, y1), ('l', x0, y1), ('l', x0, y0)]))
    return out


def _atlas(data: bytes) -> tuple:
    """(width, height, {(y, x): alpha}) of a `.tex` atlas."""
    width, height = struct.unpack_from('<2I', data, 0)
    alpha = data[8 + 3::4]
    return width, height, {(y, x): alpha[y * width + x] for y in range(height) for x in range(width)}


def load(files, name: str = UI_FONT):
    """`(glyphs, ascent, descent, leading)` for `define_font2`, from the installs in `files`; None without the font."""
    raw = files.read(FONTS + name + '.fnt') if files else None
    if not raw or len(raw) < HEADER + 256 * LETTER:
        return None
    baseline, count = struct.unpack_from('<fi', raw, 0)
    texture = raw[8 + 4:8 + 36].split(b'\0')[0].decode('ascii', 'replace')
    tex = files.read(FONTS + texture.lower() + '.tex') if count else None
    if not tex:
        return None
    tex_w, tex_h, atlas = _atlas(tex)
    scale = FONT_EM / baseline
    glyphs, ascent, descent = [], 0.0, 0.0
    for code, u0, v0, width, height, leading, spacing, top in _letters(raw):
        if code < FIRST_CODE or (width <= 0 and code != SPACE):
            continue
        runs = _runs(atlas, round(u0 * tex_w), round(v0 * tex_h), round(width), round(height)) if width else []
        advance = round((leading + width + (spacing if width > 0 else 0)) * scale)
        glyphs.append((code, advance, _contours(runs, leading, top, scale)))
        ascent, descent = max(ascent, top), max(descent, height - top)
    return glyphs, round(ascent * scale), round(descent * scale), max(0, round((baseline - ascent - descent) * scale))
