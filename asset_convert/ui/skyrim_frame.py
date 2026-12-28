"""
The frame round a window in Skyrim's look, put together from whole pieces of Skyrim's own menus.

The corners and the line are its message box's; the two dragons over the top line, whose breath runs into it, are
a title ornament of its journal, and so is the rail that parts a window in two. The pieces are drawn large from
their vector shapes, and the lines between them are vector rectangles, so a 4K screen shows them sharp.

See: docs/commentary/morrowind_runtime.md#skyrim-frame
"""

import functools

from PIL import Image, ImageFilter, ImageOps

from asset_convert.sources.skyrim_assets import get_asset_bytes
from asset_convert.ui.svg_paths import fill_mask
from asset_convert.ui.swf import (Swf, define_shape3_bitmap_rects, define_shape3_solid_rects,
                                  place_object2)
from asset_convert.ui.swf_shapes import shape_of_size
from asset_convert.ui.ui_menus import picture_tag

#: Each piece's movie and size there: the message box's frame, the journal's dragons and its double rail.
BOX, DRAGONS, RAIL = ('messagebox', 432.3, 154.8), ('quest_journal', 521.8, 29.5), ('quest_journal', 481.25, 14.85)

#: Pixels drawn per stage pixel.
SHARP = 4

#: The box corner's side in its movie's own pixels, and its size here.
CORNER, BOX_SCALE = 28, 1.6

#: The dragons' size here, how far down them their breath runs, and how far the line reaches under it.
DRAGON_SCALE, BREATH, OVERLAP = 1.3, 0.82, 26

#: The rail's size here, its knot's length, and its two lines' distance from the middle and width.
RAIL_SCALE, KNOT, RAIL_AT, RAIL_W = 1.5, 23, 1.8, 1.35

#: The line's gray, the window's black, and how far the frame stands outside the window it goes round.
LINE_RGB, FILL, OUTSIDE = (153, 153, 153), (0, 0, 0), 22
#: How far outside the frame stands on a menu without the dragons, whose buttons are nearer its corners.
OUTSIDE_SMALL = 30

#: Character ids of the frame: far above every menu's own.
CHAR_FIRST = 2000


@functools.lru_cache(maxsize=None)
def _movie(name: str):
    """A vanilla menu, or None without Skyrim's archives."""
    raw = get_asset_bytes(f'interface/{name}.swf')
    return Swf.parse(raw) if raw else None


@functools.lru_cache(maxsize=None)
def _shape(name: str, width: float, height: float):
    movie = _movie(name)
    return movie and shape_of_size(movie, width, height)


def available() -> bool:
    """Whether every piece is in the player's Skyrim."""
    return all(_shape(*piece) for piece in (BOX, DRAGONS, RAIL))


def _drawn(piece: tuple, crop: tuple, scale: float, shadow: float = 0) -> Image.Image:
    """The part `crop` (x, y, w, h, from the shape's corner) of a piece, `scale` times its size, over a black
    `shadow` px wide."""
    (x0, _x1, y0, _y1), paths = _shape(*piece)
    k = scale * SHARP
    size = (round(crop[2] * k), round(crop[3] * k))
    out = Image.new('RGBA', size, (*FILL, 0))
    masks = [(color, fill_mask(path, size, k, (-x0 - crop[0], -y0 - crop[1]))) for color, path in paths]
    if shadow:
        for _color, mask in masks:
            grown = mask.filter(ImageFilter.MaxFilter(2 * round(shadow * SHARP) + 1))
            out.paste((*FILL, 255), (0, 0), grown)
    for color, mask in masks:
        layer = Image.new('RGBA', size, (*color[:3], 0))
        layer.putalpha(mask.point(lambda v, a=color[3]: v * a // 255))
        out.alpha_composite(layer)
    return out


@functools.lru_cache(maxsize=1)
def _corners() -> dict:
    """{name: (image, left?, top?)} of the box's four corners."""
    corner = _drawn(BOX, (0, 0, CORNER, CORNER), BOX_SCALE)
    mirrored = ImageOps.mirror(corner)
    return {'nw': (corner, True, True), 'ne': (mirrored, False, True),
            'sw': (ImageOps.flip(corner), True, False), 'se': (ImageOps.flip(mirrored), False, False)}


def _line(corner: Image.Image) -> tuple:
    """`(middle, width, edge)` in stage px of the line that leaves a north-west `corner` at its right edge; the black
    round it starts at `edge`."""
    column = corner.crop((corner.width - 2, 0, corner.width - 1, corner.height))
    _x0, top, _x1, bottom = column.getchannel('R').point(lambda v: 255 if v > LINE_RGB[0] / 2 else 0).getbbox()
    edge = column.getchannel('A').point(lambda v: 255 if v > 127 else 0).getbbox()[1]
    return (top + bottom) / 2 / SHARP, (bottom - top) / SHARP, edge / SHARP


@functools.lru_cache(maxsize=1)
def _dragon_half() -> tuple:
    """The left dragon, and its width and height in its movie's pixels."""
    (x0, x1, y0, y1), paths = _shape(*DRAGONS)
    middle = (x0 + x1) / 2
    mask = fill_mask(''.join(path for _color, path in paths), (round(x1 - x0), round(y1 - y0)), 1, (-x0, -y0))
    inner = mask.crop((0, 0, round(middle - x0), mask.height)).getbbox()
    return _drawn(DRAGONS, (0, 0, inner[2], y1 - y0), DRAGON_SCALE, 1.5), inner[2], y1 - y0


class _Pieces:
    """The frame's definitions and placements as they are gathered."""

    def __init__(self):
        self.defined, self.placed, self.char = [], [], CHAR_FIRST

    def place(self, char: int) -> None:
        """Place character `char` above what is there."""
        self.placed.append(place_object2(depth=len(self.placed) + 1, character_id=char))

    def rects(self, rects: list, rgb: tuple) -> None:
        """Solid rectangles, a shape each."""
        for rect in rects:
            self.defined.append(define_shape3_solid_rects(self.char, [rect], (*rgb, 255)))
            self.place(self.char)
            self.char += 1

    def image(self, image: Image.Image, x: float, y: float) -> None:
        """A piece drawn SHARP times its stage size, at `x`, `y`."""
        w, h = image.width / SHARP, image.height / SHARP
        self.defined += [picture_tag(self.char, image),
                         define_shape3_bitmap_rects(self.char + 1, [(self.char, x, y, w, h, image.size)])]
        self.place(self.char + 1)
        self.char += 2


def _add_rail(pieces: _Pieces, x: float, top: float, bottom: float) -> None:
    """The upright rail at `x`: a knot with a flat bracket at each end, two lines between."""
    (x0, x1, y0, y1), paths = _shape(*RAIL)
    mask = fill_mask(''.join(path for _color, path in paths), (round(x1 - x0), round(y1 - y0)), 1, (-x0, -y0))
    inner = mask.crop((0, 0, round((x1 - x0) / 2), mask.height)).getbbox()[2]
    knot = _drawn(RAIL, (inner - KNOT, 0, KNOT, y1 - y0), RAIL_SCALE)
    upper, half, length = knot.transpose(Image.ROTATE_90), (y1 - y0) * RAIL_SCALE / 2, KNOT * RAIL_SCALE
    pieces.rects([(x + side * RAIL_AT * RAIL_SCALE - RAIL_W * RAIL_SCALE / 2, top + length - 1, RAIL_W * RAIL_SCALE,
                   bottom - top - 2 * length + 2) for side in (-1, 1)], LINE_RGB)
    pieces.image(upper, x - half, top)
    pieces.image(ImageOps.flip(upper), x - half, bottom - length)


def frame_tags(rect: tuple, divider: float = None, crest: bool = True) -> tuple:
    """`(definitions, placements)` of the frame round window `rect` on the stage, its rail at stage x `divider`."""
    out = OUTSIDE if crest else OUTSIDE_SMALL
    x, y, w, h = rect[0] - out, rect[1] - out, rect[2] + 2 * out, rect[3] + 2 * out
    corners, side = _corners(), CORNER * BOX_SCALE
    at, thick, edge = _line(corners['nw'][0])
    pieces, middle, half = _Pieces(), x + w / 2, thick / 2
    pieces.rects([(x + edge, y + edge, w - 2 * edge, h - 2 * edge)], FILL)
    dragon, wide, high = _dragon_half() if crest else (None, 0, 0)
    gap = wide * DRAGON_SCALE - OVERLAP if crest else 0
    span = w - 2 * side + 2
    top = [(x + side - 1, y + at - half, span / 2 - gap, thick), (middle + gap, y + at - half, span / 2 - gap, thick)]
    pieces.rects(top + [(x + side - 1, y + h - at - half, span, thick), (x + at - half, y + side - 1, thick, h - 2 * side + 2),
                        (x + w - at - half, y + side - 1, thick, h - 2 * side + 2)], LINE_RGB)
    for image, left, upper in corners.values():
        pieces.image(image, x if left else x + w - side, y if upper else y + h - side)
    if divider:
        _add_rail(pieces, divider, y + at + half, y + h - at - half)
    if crest:
        up = y + at - high * BREATH * DRAGON_SCALE
        pieces.image(dragon, middle - wide * DRAGON_SCALE, up)
        pieces.image(ImageOps.mirror(dragon), middle, up)
    return pieces.defined, pieces.placed
