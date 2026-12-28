"""
Draw SVG path data (M, L, H, V, C, Q and Z, absolute) as smooth brightness masks.

The menus' vector art, drawn here or read from Skyrim's own movies (`swf_shapes`), is kept as path data and
drawn at whatever size a menu needs.
"""

import re

from PIL import Image, ImageChops, ImageDraw

#: Steps a curve is flattened into, and how many times larger a mask is drawn before it is scaled down.
STEPS, SMOOTH = 12, 4

_TOKEN = re.compile(r'[MLHVCQZ]|-?\d*\.?\d+(?:e-?\d+)?')
_ARGS = {'M': 2, 'L': 2, 'H': 1, 'V': 1, 'C': 6, 'Q': 4, 'Z': 0}


def _curve(points: list) -> list:
    """A quadratic or cubic Bezier's points after its first."""
    out = []
    for step in range(1, STEPS + 1):
        t, row = step / STEPS, points
        while len(row) > 1:
            row = [(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t) for a, b in zip(row, row[1:])]
        out.append(row[0])
    return out


def _end(op: str, values: list, at: tuple) -> list:
    """What a command adds to a contour that stands at `at`."""
    if op in 'CQ':
        return _curve([at] + list(zip(values[::2], values[1::2])))
    if op == 'H':
        return [(values[0], at[1])]
    return [(at[0], values[0])] if op == 'V' else [tuple(values)]


def contours(data: str) -> list:
    """`(points, closed)` of each contour in path `data`, curves flattened."""
    out, tokens, i, op = [], _TOKEN.findall(data), 0, ''
    while i < len(tokens):
        if tokens[i].isalpha():
            op, i = tokens[i], i + 1
            if op == 'Z':
                points = out[-1][0]
                out[-1] = (points + points[:1], True)
                continue
        values, i = [float(v) for v in tokens[i:i + _ARGS[op]]], i + _ARGS[op]
        if op == 'M':
            out.append(([tuple(values)], False))
            op = 'L'
        else:
            out[-1][0].extend(_end(op, values, out[-1][0][-1]))
    return out


def _placed(points: list, scale: float, shift: tuple) -> list:
    """`points` on the enlarged mask."""
    k = scale * SMOOTH
    return [((x + shift[0]) * k, (y + shift[1]) * k) for x, y in points]


def stroke_mask(data: str, size: tuple, scale: float, width: float) -> Image.Image:
    """Path `data` drawn with round-ended lines `width` wide (in path units) on a `size` mask, `scale` px a unit."""
    mask = Image.new('L', (size[0] * SMOOTH, size[1] * SMOOTH), 0)
    draw, r = ImageDraw.Draw(mask), width * scale * SMOOTH / 2
    for points, _closed in contours(data):
        placed = _placed(points, scale, (0, 0))
        draw.line(placed, fill=255, width=max(1, round(2 * r)))
        for x, y in placed:
            draw.ellipse((x - r, y - r, x + r, y + r), fill=255)
    return mask.resize(size, Image.LANCZOS)


def fill_mask(data: str, size: tuple, scale: float, shift: tuple = (0, 0)) -> Image.Image:
    """Path `data` filled by the even-odd rule, moved by `shift` path units first."""
    big = (size[0] * SMOOTH, size[1] * SMOOTH)
    mask = Image.new('1', big, 0)
    for points, _closed in contours(data):
        if len(points) > 2:
            one = Image.new('1', big, 0)
            ImageDraw.Draw(one).polygon(_placed(points, scale, shift), fill=1)
            mask = ImageChops.logical_xor(mask, one)
    return mask.convert('L').resize(size, Image.LANCZOS)
