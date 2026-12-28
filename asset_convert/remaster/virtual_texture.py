"""Pixels of Unreal's virtual textures: large sheets saved as square tiles, each with a border from its neighbors.

See: docs/commentary/asset_convert_remaster.md#layers
"""
import struct
from pathlib import Path

import numpy as np

from asset_convert.remaster.game_files import FORMATS, decoded

#: A tile saved as it is, one of the ways a chunk keeps them.
RAW = 4
#: A tile address that holds no tile.
NO_TILE = 0xFFFFFFFF
#: Bytes of a chunk's hash, and of the record of where its data lies.
HASH, BULK_RECORD = 20, 4


class _Reader:
    """Little-endian numbers read one after the other."""

    def __init__(self, data: bytes, at: int):
        """Read `data` from offset `at`."""
        self.data, self.at = data, at

    def number(self) -> int:
        """The next unsigned number."""
        self.at += 4
        return struct.unpack_from('<I', self.data, self.at - 4)[0]

    def numbers(self) -> list:
        """The next counted list of unsigned numbers."""
        return [self.number() for _ in range(self.number())]

    def text(self) -> str:
        """The next counted string."""
        size = self.number()
        self.at += size
        return self.data[self.at - size:self.at - 1].decode()


class VirtualTexture:
    """One virtual texture: its `blocks` across and down (whole uv squares), and its finest saved `size` in pixels."""

    def __init__(self, file: Path):
        """Read the layout of the texture package `file`; raises ValueError when it is not a virtual texture of one layer
        saved plainly."""
        data = file.with_suffix('.uexp').read_bytes()
        read = _Reader(data, _after_format(data))
        read.number()
        if read.number() or read.number() != 1 or read.number() != 1 or read.number() != 1:
            raise ValueError('not a virtual texture of one layer')
        self.blocks = read.number(), read.number()
        self.tile, self.border = read.number(), read.number()
        self.tile_bytes = read.numbers()[-1]
        self.mips = read.number()
        self.size = read.number(), read.number()
        self.chunk_of, self.starts = read.numbers(), read.numbers()
        self.places = [self._places(read) for _ in range(read.number())]
        for _ in range(3):
            read.numbers()
        self.kind = read.text()
        read.at += 16
        self.chunks = self._chunks(read)
        self.bulk = file.with_suffix('.ubulk')
        if self.kind not in FORMATS or sum(size for _, size in self.chunks) > self.bulk.stat().st_size:
            raise ValueError('a virtual texture saved in a way not read')

    @staticmethod
    def _places(read: _Reader) -> tuple:
        """(first address, tile number) lists of one mip's runs of tiles."""
        for _ in range(3):
            read.number()
        return read.numbers(), read.numbers()

    @staticmethod
    def _chunks(read: _Reader) -> list:
        """[(offset in the bulk file, bytes)] of the chunks, saved one after the other."""
        out, at = [], 0
        for _ in range(read.number()):
            read.at += HASH
            size = read.number()
            read.number()
            way = read.data[read.at]
            read.at += 1
            read.number()
            read.at += BULK_RECORD
            if way != RAW:
                raise ValueError('a virtual texture packed in a way not read')
            out.append((at, size))
            at += size
        return out

    def window(self, mip: int, left: int, top: int, right: int, bottom: int) -> np.ndarray:
        """RGBA bytes of the pixels [top:bottom, left:right] of `mip`, widened to whole tiles, and their left and top."""
        first, last = (left // self.tile, top // self.tile), ((right - 1) // self.tile, (bottom - 1) // self.tile)
        out = np.zeros(((last[1] - first[1] + 1) * self.tile, (last[0] - first[0] + 1) * self.tile, 4), np.uint8)
        with open(self.bulk, 'rb') as bulk:
            for y in range(first[1], last[1] + 1):
                for x in range(first[0], last[0] + 1):
                    pixels = self._tile(bulk, mip, x, y)
                    if pixels is not None:
                        row, column = (y - first[1]) * self.tile, (x - first[0]) * self.tile
                        out[row:row + self.tile, column:column + self.tile] = pixels
        return out, first[0] * self.tile, first[1] * self.tile

    def _tile(self, bulk, mip: int, x: int, y: int):
        """RGBA of the tile at `x`, `y` of `mip` without its border, None where none is saved."""
        address = sum(((x >> i & 1) | (y >> i & 1) << 1) << 2 * i for i in range(16))
        firsts, numbers = self.places[mip]
        run = int(np.searchsorted(firsts, address, 'right')) - 1
        if run < 0 or numbers[run] == NO_TILE:
            return None
        whole = self.tile + 2 * self.border
        bulk.seek(self.chunks[self.chunk_of[mip]][0] + self.starts[mip] + (numbers[run] + address - firsts[run]) * self.tile_bytes)
        pixels = decoded(self.kind, whole, whole, bulk.read(self.tile_bytes))
        return pixels[self.border:-self.border, self.border:-self.border]


def is_virtual(file: Path) -> bool:
    """Whether the texture package `file` is saved as a virtual texture: no pixels of its own, then the sign of one."""
    data = file.with_suffix('.uexp').read_bytes()
    return struct.unpack_from('<2I', data, _after_format(data) + 4) == (0, 1)


def _after_format(data: bytes) -> int:
    """The offset after the name of the format in a texture's saved bytes."""
    return data.index(b'\0', data.index(b'PF_')) + 1
