"""
Skyrim's own menu lettering, Futura Condensed, read from the player's `Interface/fonts_en.swf` as `define_font2`
glyphs for the Skyrim look. Never committed: it only lands in the generated movies.

See: docs/commentary/morrowind_runtime.md#skyrim-font
"""

import functools
import struct

from asset_convert.sources.skyrim_assets import get_asset_bytes
from asset_convert.ui.swf import FONT_EM, BitReader, Swf
from asset_convert.ui.swf_shapes import edge_record

#: The movie, the face its `$EverywhereMediumFont` names, and DefineFont3's tag code.
MOVIE, FACE = 'interface/fonts_en.swf', b'Futura Condensed'
TAG_FONT = 75
#: How much larger than its em it is written, so its narrow letters stand as tall as the other looks' faces.
SCALE = 1.12
#: The room between two lines of wrapped text.
LEADING = FONT_EM // 8
#: DefineFont3 flags read here.
LAYOUT, WIDE_OFFSETS, BOLD = 0x80, 0x08, 0x01


def _turned(start: tuple, edges: list) -> tuple:
    """A contour of `(start, control or None, end)` edges the other way round, scaled, as `define_font2` takes it: its
    ink lies on the other side of the pen from Skyrim's."""
    def at(point: tuple) -> tuple:
        return round(point[0] * SCALE), round(point[1] * SCALE)
    return at(start), [('q', *at(control), *at(first)) if control else ('l', *at(first))
                       for first, control, _end in reversed(edges)]


def _contours(shape: bytes) -> list:
    """A glyph SHAPE's closed contours, `[(start, [('l', x, y) or ('q', cx, cy, x, y)])]`."""
    bits = BitReader(shape, 0)
    fill_bits, line_bits = bits.ub(4), bits.ub(4)
    at, out = (0, 0), []
    while True:
        if bits.ub(1):
            edge = edge_record(bits, at)
            at = edge[2]
            out[-1].append(edge)
            continue
        flags = bits.ub(5)
        if not flags:
            return [_turned(edges[-1][2], edges) for edges in out if edges]
        if flags & 1:
            n = bits.ub(5)
            at = (bits.sb(n), bits.sb(n))
            out.append([])
        bits.ub(fill_bits * (bool(flags & 2) + bool(flags & 4)) + line_bits * bool(flags & 8))


def _capital(glyphs: list) -> int:
    """The height of a capital H."""
    contours = next(contours for code, _advance, contours in glyphs if code == ord('H'))
    return -min(point[1] for start, edges in contours for point in (start, *(edge[-2:] for edge in edges)))


def read_font(data: bytes) -> tuple:
    """`(glyphs, ascent, descent, leading)` of a DefineFont3's body with 16-bit codes and a layout. Its line is one em
    with the capitals in the middle: Skyrim's own, a fifth taller, sets every row's text low."""
    flags, at = data[2], 5 + data[4]
    count, = struct.unpack_from('<H', data, at)
    table, code = at + 2, 'I' if flags & WIDE_OFFSETS else 'H'
    offsets = struct.unpack_from(f'<{count + 1}{code}', data, table)
    codes_at = table + offsets[count]
    codes = struct.unpack_from(f'<{count}H', data, codes_at)
    advances = struct.unpack_from(f'<{count}h', data, codes_at + 2 * count + 6)
    glyphs = [(c, round(advance * SCALE), _contours(data[table + first:table + last]))
              for c, advance, first, last in zip(codes, advances, offsets, offsets[1:])]
    glyphs.sort(key=lambda glyph: glyph[0])
    ascent = (FONT_EM + _capital(glyphs)) // 2
    return glyphs, ascent, FONT_EM - ascent, LEADING


def _named(tag) -> bool:
    """Whether `tag` is FACE's regular cut."""
    data = tag.data
    return tag.code == TAG_FONT and data[5:5 + data[4]].rstrip(b'\0') == FACE and not data[2] & BOLD and data[2] & LAYOUT


@functools.lru_cache(maxsize=None)
def skyrim_font():
    """Futura's glyphs, or None without Skyrim's archives. Read once per run."""
    raw = get_asset_bytes(MOVIE)
    found = next(filter(_named, Swf.parse(raw).tags), None) if raw else None
    return read_font(found.data) if found else None


def filled(font, spare: tuple):
    """`font` with `spare`'s glyph for every code it lacks, so a language it has no letters for still shows."""
    if not font:
        return None
    glyphs, *metrics = font
    known = {glyph[0] for glyph in glyphs}
    return (sorted([*glyphs, *(glyph for glyph in spare[0] if glyph[0] not in known)], key=lambda glyph: glyph[0]), *metrics)
