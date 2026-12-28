"""The tables of a cooked Unreal Engine 5.3 package, as `retoc to-legacy` writes it: .uasset header and .uexp data."""
import struct
from pathlib import Path

#: What every package starts with.
PACKAGE_TAG = 0x9E2A83C1
#: The package flag of a cook without editor data, which leaves out the localization id.
NO_EDITOR_DATA = 0x80000000


class _Reader:
    """Values read one after another from bytes."""

    def __init__(self, data: bytes, at: int = 0):
        """Start at offset `at`."""
        self.data, self.at = data, at

    def unpack(self, fmt: str):
        """The value (or tuple of values) of the struct format `fmt`."""
        values = struct.unpack_from(fmt, self.data, self.at)
        self.at += struct.calcsize(fmt)
        return values if len(values) > 1 else values[0]

    def string(self) -> str:
        """A string saved with its length: negative for UTF-16."""
        length = self.unpack('<i')
        size, codec = (-2 * length, 'utf-16-le') if length < 0 else (length, 'latin-1')
        text = self.data[self.at:self.at + size].decode(codec)
        self.at += size
        return text.rstrip('\0')


class Package:
    """One package: its `names`, `imports` as (name, outer index) and `exports` as (name, size, offset)."""

    def __init__(self, header: Path):
        """Read the header `header` and the export data beside it."""
        raw = header.read_bytes()
        self.title = header.stem.lower()
        self.data = header.with_suffix('.uexp').read_bytes()
        r = _Reader(raw)
        if r.unpack('<I') != PACKAGE_TAG:
            raise ValueError(f'{header} is not a package')
        r.at += 4 * 5
        custom_versions = r.unpack('<i')
        r.at += 20 * custom_versions
        self.header_size = r.unpack('<i')
        r.string()
        flags = r.unpack('<I')
        name_count, name_offset = r.unpack('<ii')
        r.at += 8
        if not flags & NO_EDITOR_DATA:
            r.string()
        r.at += 8
        export_count, export_offset, import_count, import_offset = r.unpack('<iiii')
        self.names = self._names(_Reader(raw, name_offset), name_count)
        self.imports = self._imports(_Reader(raw, import_offset), import_count)
        self.exports = self._exports(_Reader(raw, export_offset), export_count)

    @staticmethod
    def _names(r: _Reader, count: int) -> list:
        """The name table: each a string and its hash."""
        out = []
        for _ in range(count):
            out.append(r.string())
            r.at += 4
        return out

    def _name(self, r: _Reader) -> str:
        """A reference to the name table, with its number suffix."""
        index, number = r.unpack('<ii')
        return self.names[index] + (f'_{number - 1}' if number else '')

    def _imports(self, r: _Reader, count: int) -> list:
        """The import table."""
        out = []
        for _ in range(count):
            r.at += 16
            outer = r.unpack('<i')
            out.append((self._name(r), outer))
            r.at += 4
        return out

    def _exports(self, r: _Reader, count: int) -> list:
        """The export table."""
        out = []
        for _ in range(count):
            r.at += 16
            name = self._name(r)
            r.at += 4
            out.append((name, *r.unpack('<qq')))
            r.at += 4 * 13
        return out

    def imported(self, number: int) -> str:
        """The game package, below Content, holding the object the saved reference `number` names; '' for none."""
        outer = self.imports[-number - 1][1] if -len(self.imports) <= number < 0 else 0
        return self.imports[-outer - 1][0].removeprefix('/Game/') if outer else ''

    def export(self, index: int) -> bytes:
        """The saved bytes of the export at `index`."""
        _, size, offset = self.exports[index]
        return self.data[offset - self.header_size:][:size]

    def body(self) -> bytes:
        """The saved bytes of the export the package is named after: its mesh or its material."""
        return self.export(next(i for i, e in enumerate(self.exports) if e[0].lower() == self.title))


def unversioned(body: bytes, at: int) -> tuple:
    """(property numbers saved at `at`, those of them that are zero and so left out, the offset after)."""
    found, may_be_zero, number, last = [], [], 0, False
    while not last:
        bits = struct.unpack_from('<H', body, at)[0]
        at += 2
        number += bits & 0x7f
        run = range(number, number + (bits >> 9))
        number += len(run)
        found += run
        may_be_zero += run if bits & 0x80 else []
        last = bool(bits & 0x100)
    count = len(may_be_zero)
    size = 0 if not count else 1 if count <= 8 else 2 if count <= 16 else 4 * -(-count // 32)
    mask = int.from_bytes(body[at:at + size], 'little')
    return found, {n for i, n in enumerate(may_be_zero) if mask >> i & 1}, at + size
