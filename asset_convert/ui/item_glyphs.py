"""Our own white-on-transparent symbols for armor pieces Skyrim has no icon for.

Each symbol is drawn on a 100-unit square at 4x and scaled down to ICON_PX.
Left and right pieces are one drawing, mirrored for the right side, with an L
or R mark in the lower corner. These are original art, committed as code.

See: docs/commentary/asset_convert_ui_item_icons.md#movies
"""

from PIL import Image, ImageDraw

from asset_convert.ui.item_icons import ICON_PX

#: Supersampling factor the symbols are drawn at.
_SCALE = 4

_WHITE = (255, 255, 255, 255)
_CLEAR = (0, 0, 0, 0)


# ---------------------------------------------------------------------------
#  Drawing helpers
# ---------------------------------------------------------------------------

def _canvas():
    """(image, draw, unit) for a fresh supersampled symbol."""
    image = Image.new('RGBA', (ICON_PX * _SCALE,) * 2, _CLEAR)
    return image, ImageDraw.Draw(image), ICON_PX * _SCALE / 100.0


def _poly(draw, unit: float, points, fill=_WHITE):
    """Fill a polygon given in 100-unit coordinates."""
    draw.polygon([(x * unit, y * unit) for x, y in points], fill=fill)


def _line(draw, unit: float, points, width: float, fill=_CLEAR):
    """A polyline in 100-unit coordinates; clear by default, to cut a seam."""
    draw.line([(x * unit, y * unit) for x, y in points], fill=fill,
              width=max(1, round(width * unit)), joint='curve')


def _ellipse(draw, unit: float, box, fill=_WHITE):
    """Fill an ellipse given by its 100-unit bounding box."""
    draw.ellipse([v * unit for v in box], fill=fill)


def _finish(image) -> Image.Image:
    """The supersampled drawing at ICON_PX."""
    return image.resize((ICON_PX, ICON_PX), Image.LANCZOS)


def _side_mark(draw, unit: float, right: bool):
    """An L (left) or R (right) in the lower outside corner."""
    x = 80 if right else 6
    if not right:
        _poly(draw, unit, [(x, 78), (x + 4, 78), (x + 4, 91), (x + 12, 91), (x + 12, 95), (x, 95)])
        return
    _poly(draw, unit, [(x, 78), (x + 4, 78), (x + 4, 95), (x, 95)])
    draw.arc([x * unit, 78 * unit, (x + 13) * unit, 88 * unit], 270, 90, fill=_WHITE,
             width=round(4 * unit))
    _poly(draw, unit, [(x + 4, 78), (x + 7, 78), (x + 7, 82), (x + 4, 82)])
    _poly(draw, unit, [(x + 4, 84), (x + 7, 84), (x + 7, 88), (x + 4, 88)])
    _poly(draw, unit, [(x + 6, 87), (x + 10, 87), (x + 14, 95), (x + 10, 95)])


def _sided(draw_left) -> dict:
    """{'left', 'right'} images from one left-hand drawing, mirrored for the right."""
    image, draw, unit = _canvas()
    draw_left(draw, unit)
    right = image.transpose(Image.FLIP_LEFT_RIGHT)
    _side_mark(draw, unit, False)
    _side_mark(ImageDraw.Draw(right), unit, True)
    return {'left': _finish(image), 'right': _finish(right)}


# ---------------------------------------------------------------------------
#  The pieces (left-hand versions)
# ---------------------------------------------------------------------------

def _pauldron(draw, unit: float):
    """A domed shoulder cop over three lames that curve around the arm, seen from the front."""
    _ellipse(draw, unit, (14, 12, 86, 66))
    _poly(draw, unit, [(14, 39), (86, 39), (80, 56), (20, 56)])
    for top in (50, 62, 74):
        _poly(draw, unit, [(18 + (top - 50) / 3, top), (82 - (top - 50) / 4, top - 4),
                           (78 - (top - 50) / 4, top + 9), (22 + (top - 50) / 3, top + 13)])
        _line(draw, unit, [(16 + (top - 50) / 3, top - 1), (84 - (top - 50) / 4, top - 5)], 2.2)
    _line(draw, unit, [(30, 24), (50, 18), (70, 24)], 2.2)


def _gauntlet(draw, unit: float):
    """An armored hand, fingers up, with a flared cuff and plated fingers."""
    _poly(draw, unit, [(28, 94), (72, 94), (66, 70), (34, 70)])
    _line(draw, unit, [(31, 82), (69, 82)], 2.2)
    _poly(draw, unit, [(32, 72), (68, 72), (70, 46), (30, 46)])
    for x, top in ((31, 14), (41, 8), (51, 10), (61, 18)):
        _poly(draw, unit, [(x, 48), (x + 9, 48), (x + 9, top + 4), (x + 4.5, top), (x, top + 4)])
        for y in (top + 14, top + 24):
            if y < 46:
                _line(draw, unit, [(x, y), (x + 9, y)], 1.8)
    _poly(draw, unit, [(30, 64), (30, 50), (12, 36), (8, 42), (22, 60)])
    _line(draw, unit, [(32, 47), (69, 47)], 2.2)


def _bracer(draw, unit: float):
    """A tapered forearm guard, wrist down, with two bands."""
    _poly(draw, unit, [(26, 8), (74, 8), (66, 92), (34, 92)])
    for y, half in ((26, 22.5), (70, 18.5)):
        _line(draw, unit, [(50 - half - 2, y), (50 + half + 2, y)], 2.4)
        _line(draw, unit, [(50 - half - 2, y + 6), (50 + half + 2, y + 6)], 2.4)
    _line(draw, unit, [(50, 36), (50, 62)], 2.0)


def _glove(draw, unit: float):
    """A plain hand, fingers up, with a short cuff."""
    _poly(draw, unit, [(32, 94), (68, 94), (67, 74), (33, 74)])
    _line(draw, unit, [(32, 78), (68, 78)], 2.0)
    _ellipse(draw, unit, (30, 40, 70, 78))
    for x, top in ((31, 16), (41, 10), (51, 12), (61, 20)):
        _ellipse(draw, unit, (x, top, x + 9, top + 12))
        _poly(draw, unit, [(x, top + 6), (x + 9, top + 6), (x + 9, 50), (x, 50)])
    _poly(draw, unit, [(32, 66), (32, 52), (14, 38), (9, 44), (24, 64)])


# ---------------------------------------------------------------------------
#  The pieces (unsided)
# ---------------------------------------------------------------------------

def _greaves() -> Image.Image:
    """Plated tassets over two legs with knee cops."""
    image, draw, unit = _canvas()
    _poly(draw, unit, [(22, 6), (78, 6), (80, 24), (20, 24)])
    _line(draw, unit, [(21, 15), (79, 15)], 2.2)
    _line(draw, unit, [(50, 6), (50, 24)], 2.2)
    for x in (22, 54):
        _poly(draw, unit, [(x, 26), (x + 24, 26), (x + 22, 58), (x + 2, 58)])
        _ellipse(draw, unit, (x - 1, 52, x + 25, 68))
        _poly(draw, unit, [(x + 2, 66), (x + 22, 66), (x + 20, 94), (x + 4, 94)])
        _line(draw, unit, [(x + 3, 80), (x + 21, 80)], 1.8)
    return _finish(image)


def _pants() -> Image.Image:
    """Trousers: a waistband over two legs."""
    image, draw, unit = _canvas()
    _poly(draw, unit, [(24, 6), (76, 6), (76, 16), (24, 16)])
    _poly(draw, unit, [(24, 18), (76, 18), (80, 94), (55, 94), (50, 40), (45, 94), (20, 94)])
    _line(draw, unit, [(50, 18), (50, 40)], 1.6)
    return _finish(image)


def _skirt() -> Image.Image:
    """A flared skirt under a waistband, with pleats."""
    image, draw, unit = _canvas()
    _poly(draw, unit, [(30, 8), (70, 8), (70, 18), (30, 18)])
    _poly(draw, unit, [(30, 20), (70, 20), (88, 90), (12, 90)])
    for x in (34, 50, 66):
        _line(draw, unit, [(x + (x - 50) * 0.05, 24), (x + (x - 50) * 0.6, 88)], 1.8)
    return _finish(image)


def glyphs() -> dict:
    """{type key: image} for every drawn symbol."""
    out = {'Greaves': _greaves(), 'Pants': _pants(), 'Skirt': _skirt()}
    for name, draw_left in (('Pauldron', _pauldron), ('Gauntlet', _gauntlet),
                            ('Bracer', _bracer), ('Glove', _glove)):
        pair = _sided(draw_left)
        out['Left' + name], out['Right' + name] = pair['left'], pair['right']
    return out
