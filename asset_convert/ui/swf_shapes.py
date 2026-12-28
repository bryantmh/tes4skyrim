"""
Read the filled vector shapes of a Flash movie as path data (`svg_paths` draws it).

Only what Skyrim's own menus use: DefineShape 1 to 4 with solid or gradient fills (a gradient by its middle
stop). Lines and bitmap fills are read past and left out.
"""

from asset_convert.ui.swf import TWIPS, BitReader

#: Tag code -> DefineShape version.
VERSIONS = {2: 1, 22: 2, 32: 3, 83: 4}


def _byte(bits: BitReader) -> int:
    """The next whole byte."""
    bits.align()
    return bits.ub(8)


def _u16(bits: BitReader) -> int:
    """The next little-endian word."""
    return _byte(bits) | _byte(bits) << 8


def _bounds(bits: BitReader) -> tuple:
    """A RECT as `(x0, x1, y0, y1)` in pixels."""
    bits.align()
    n = bits.ub(5)
    out = tuple(bits.sb(n) / TWIPS for _ in range(4))
    bits.align()
    return out


def _color(bits: BitReader, alpha: bool) -> tuple:
    """An RGB or RGBA record."""
    return tuple(_byte(bits) for _ in range(3)) + (_byte(bits) if alpha else 255,)


def _gradient(bits: BitReader, version: int) -> tuple:
    """A gradient's middle color."""
    bits.align()
    bits.skip_matrix()
    stops = [(_byte(bits), _color(bits, version >= 3)) for _ in range(_byte(bits) & 15)]
    return stops[len(stops) // 2][1]


def _fills(bits: BitReader, version: int) -> list:
    """A FILLSTYLEARRAY as colors; None for a bitmap."""
    count, out = _byte(bits), []
    if count == 255 and version >= 2:
        count = _u16(bits)
    for _ in range(count):
        kind = _byte(bits)
        if kind == 0:
            out.append(_color(bits, version >= 3))
        elif kind in (0x10, 0x12, 0x13):
            out.append(_gradient(bits, version))
            if kind == 0x13:
                _u16(bits)
        else:
            _u16(bits)
            bits.skip_matrix()
            out.append(None)
    return out


def _skip_lines(bits: BitReader, version: int) -> None:
    """Past a LINESTYLEARRAY."""
    count = _byte(bits)
    if count == 255:
        count = _u16(bits)
    for _ in range(count):
        _u16(bits)
        if version < 4:
            _color(bits, version >= 3)
            continue
        flags = _u16(bits)
        if flags >> 4 & 3 == 2:
            _u16(bits)
        if flags & 8 and _byte(bits):
            _gradient(bits, 4)
        else:
            _color(bits, True)


def edge_record(bits: BitReader, at: tuple) -> tuple:
    """An edge record from `at`: `(start, control or None, end)` in twips."""
    x, y = at
    straight, n = bits.ub(1), bits.ub(4) + 2
    if not straight:
        control = (x + bits.sb(n), y + bits.sb(n))
        return at, control, (control[0] + bits.sb(n), control[1] + bits.sb(n))
    if bits.ub(1):
        return at, None, (x + bits.sb(n), y + bits.sb(n))
    return (at, None, (x, y + bits.sb(n))) if bits.ub(1) else (at, None, (x + bits.sb(n), y))


def _path(edges: list) -> str:
    """Edges joined end to start as path data."""
    starts, used, out = {}, set(), []
    for i, edge in enumerate(edges):
        starts.setdefault(edge[0], []).append(i)

    def text(point: tuple) -> str:
        return f'{point[0] / TWIPS:g} {point[1] / TWIPS:g}'
    for first in range(len(edges)):
        if first in used:
            continue
        out.append('M' + text(edges[first][0]))
        at = first
        while at is not None:
            used.add(at)
            _start, control, end = edges[at]
            out.append(f'Q{text(control)} {text(end)}' if control else 'L' + text(end))
            at = next((i for i in starts.get(end, ()) if i not in used), None)
    return ''.join(out)


class _Records:
    """The walk through a shape's records, filing each edge under the fills on its two sides."""

    def __init__(self, bits: BitReader, version: int):
        self.bits, self.version, self.found = bits, version, []
        self.styles()

    def styles(self) -> None:
        """Take up a new pair of style arrays."""
        self.fills, self.edges, self.sides = _fills(self.bits, self.version), {}, [0, 0]
        _skip_lines(self.bits, self.version)
        self.bits.align()
        self.fill_bits, self.line_bits = self.bits.ub(4), self.bits.ub(4)

    def flush(self) -> None:
        """Turn the edges filed so far into `(color, path)`."""
        self.found += [(self.fills[i - 1], _path(edges)) for i, edges in self.edges.items() if self.fills[i - 1]]

    def change(self, flags: int, at: tuple) -> tuple:
        """A style change record; where the pen stands after it."""
        bits = self.bits
        if flags & 1:
            n = bits.ub(5)
            at = (bits.sb(n), bits.sb(n))
        for side, flag in ((0, 2), (1, 4)):
            if flags & flag:
                self.sides[side] = bits.ub(self.fill_bits)
        if flags & 8:
            bits.ub(self.line_bits)
        if flags & 16:
            self.flush()
            self.styles()
        return at

    def walk(self) -> list:
        """Every `(color, path)`."""
        at = (0, 0)
        while True:
            if self.bits.ub(1):
                start, control, at = edge_record(self.bits, at)
                if self.sides[1]:
                    self.edges.setdefault(self.sides[1], []).append((start, control, at))
                if self.sides[0]:
                    self.edges.setdefault(self.sides[0], []).append((at, control, start))
                continue
            flags = self.bits.ub(5)
            if not flags:
                self.flush()
                return self.found
            at = self.change(flags, at)


def shape_of_size(movie, width: float, height: float) -> tuple:
    """`((x0, x1, y0, y1), [(color, path)])` of the first shape in `movie` (a parsed `Swf`) about `width` by
    `height` px, or None. By size, since a shape's number differs between releases of a menu."""
    for tag in movie.tags:
        version = VERSIONS.get(tag.code)
        if not version:
            continue
        bits = BitReader(tag.data, 2)
        x0, x1, y0, y1 = _bounds(bits)
        if abs(x1 - x0 - width) > 1 or abs(y1 - y0 - height) > 1:
            continue
        if version == 4:
            _bounds(bits)
            _byte(bits)
        return (x0, x1, y0, y1), _Records(bits, version).walk()
    return None
