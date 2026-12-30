"""Redguard's container formats: ROB archives, palettes, texture banks, WLD land, WORLD.INI.

Ported from TamrielMerge's RgModel.cs and RgTextures.cs (permission granted).
Scenes (.RGM) are in `redguard_scene.py`, models in `redguard_model.py`.

See: docs/commentary/tes4_export_redguard.md#formats
"""

import re
import struct
from dataclasses import dataclass, field

#: A ROB segment of this type names an external .3DC instead of embedding a model.
ROB_EXTERNAL = 512
#: The TEXBSI data encoding that starts with a table of row offsets, frame by frame.
TEXBSI_ANIMATED = 4
WLD_SIZE = 256
#: Redguard units per WLD grid square.
WLD_CELL = 256
_WLD_HEADER = 1184
_WLD_SECTION = 65558
#: WLD height byte (low 7 bits) to height in Redguard units, as the format defines it.
HEIGHT_TABLE = (
    0, 40, 40, 40, 80, 80, 80, 120, 120, 120, 160, 160, 160, 200, 200, 200, 240, 240, 240, 280,
    280, 320, 320, 320, 360, 360, 400, 400, 400, 440, 440, 480, 480, 480, 520, 520, 560, 560, 600, 600,
    600, 640, 640, 680, 680, 720, 720, 760, 760, 800, 800, 840, 840, 880, 880, 920, 920, 960, 1000, 1000,
    1040, 1040, 1080, 1120, 1120, 1160, 1160, 1200, 1240, 1240, 1280, 1320, 1320, 1360, 1400, 1440, 1440, 1480, 1520, 1560,
    1600, 1600, 1640, 1680, 1720, 1760, 1800, 1840, 1880, 1920, 1960, 2000, 2040, 2080, 2120, 2200, 2240, 2280, 2320, 2400,
    2440, 2520, 2560, 2640, 2680, 2760, 2840, 2920, 3000, 3080, 3160, 3240, 3360, 3440, 3560, 3680, 3800, 3960, 4080, 4280,
    4440, 4680, 4920, 5200, 5560, 6040, 6680, 7760,
)


@dataclass
class RobSegment:
    """One ROB entry: its model name, type, and where its data sits in the archive."""
    name: str
    kind: int
    offset: int
    size: int


def load_rob(b: bytes) -> list:
    """The segments of a .ROB archive ("OARC"), or [] when it is not one."""
    if len(b) < 24 or b[:4] != b'OARC':
        return []
    count = struct.unpack_from('<i', b, 8)[0]
    segments, p = [], 20
    for _ in range(count):
        if p + 80 > len(b):
            break
        total = struct.unpack_from('<i', b, p)[0]
        name = b[p + 4:p + 12].split(b'\0')[0].decode('latin1').strip()
        kind = struct.unpack_from('<H', b, p + 12)[0]
        size = struct.unpack_from('<i', b, p + 0x4C)[0]
        segments.append(RobSegment(name, kind, p + 80, size))
        p += total if total > 0 else 80 + size
    return segments


def load_palette(b: bytes) -> list:
    """A .COL palette: 256 (r, g, b) after its 8-byte header."""
    return [tuple(b[8 + i * 3:11 + i * 3]) for i in range(256)]


@dataclass
class BankImage:
    """An 8-bit image of a texture bank: palette indices, 0 transparent."""
    index: int
    width: int
    height: int
    pixels: bytes


def _first_frame(d: bytes, table: int) -> tuple:
    """(width, height, pixels) of an animation's first frame; its rows are (clear count, solid count, pixels) runs."""
    at = table + struct.unpack_from('<I', d, table)[0]
    width, height = struct.unpack_from('<HH', d, at)
    pixels, at = bytearray(), at + 4
    for row in range(height):
        while len(pixels) < (row + 1) * width:
            clear, solid = d[at], d[at + 1]
            pixels += bytes(clear) + d[at + 2:at + 2 + solid]
            at += 2 + solid
    return width, height, bytes(pixels)


def load_texture_bank(d: bytes) -> dict:
    """{image index: BankImage} of a 3dart TEXTURE.### bank, an animation by its first frame; {} when malformed."""
    if len(d) < 0x1B:
        return {}
    images = {}
    for e in range(struct.unpack_from('<H', d, 0)[0]):
        o = 0x1B + e * 20
        if o + 9 > len(d):
            return {}
        record, band_end = struct.unpack_from('<II', d, o + 1)
        if record == 0:
            continue
        if record + 28 > len(d):
            return {}
        data = record + struct.unpack_from('<I', d, record + 14)[0]
        if struct.unpack_from('<H', d, record + 20)[0] > 1:
            width, height, pixels = _first_frame(d, data)
            images[e] = BankImage(e, width, height, pixels)
            continue
        width, height = struct.unpack_from('<HH', d, record + 4)
        stride = 256 if band_end else width
        if not (0 < width <= 1024 and 0 < height <= 1024) or data + (height - 1) * stride + width > len(d):
            return {}
        pixels = b''.join(d[data + y * stride:data + y * stride + width] for y in range(height))
        images[e] = BankImage(e, width, height, pixels)
    return images


def load_texbsi(d: bytes) -> dict:
    """{image index: BankImage} of an fxart TEXBSI.### bank, an animation by its first frame.

    See: docs/commentary/tes4_export_redguard.md#texbsi
    """
    images, at = {}, 0
    while at + 13 <= len(d) and d[at]:
        index = int(d[at + 3:at + 6])
        end = at + 13 + struct.unpack_from('<I', d, at + 9)[0]
        parts = _texbsi_parts(d[at + 13:end])
        header, data = parts[b'BHDR'], parts[b'DATA']
        width, height = struct.unpack_from('<HH', header, 4)
        rows = range(0, width * height, width)
        if struct.unpack_from('<H', header, 24)[0] == TEXBSI_ANIMATED:
            rows = struct.unpack_from(f'<{height}I', data)
        images[index] = BankImage(index, width, height, b''.join(data[o:o + width] for o in rows))
        at = end
    return images


def _texbsi_parts(d: bytes) -> dict:
    """{tag: payload} of one TEXBSI image's subrecords; their sizes are big-endian."""
    parts, at = {}, 0
    while at + 8 <= len(d) and d[at:at + 4] != b'END ':
        size = struct.unpack_from('>I', d, at + 4)[0]
        parts[d[at:at + 4]] = d[at + 8:at + 8 + size]
        at += 8 + size
    return parts


@dataclass
class World:
    """A .WLD heightmap: per grid point a height byte and a terrain tile byte."""
    height: list
    texture: list

    def height_at(self, x: int, z: int) -> int:
        """Height (up, Redguard units) at grid point (x, z), clamped to the map."""
        x, z = min(max(x, 0), WLD_SIZE - 1), min(max(z, 0), WLD_SIZE - 1)
        return HEIGHT_TABLE[self.height[z * WLD_SIZE + x] & 0x7F]


def load_world(b: bytes):
    """A .WLD file as four 128 x 128 quarters joined into 256 x 256 maps; None when short."""
    if len(b) < _WLD_HEADER + 4 * _WLD_SECTION:
        return None
    height, texture = bytearray(WLD_SIZE * WLD_SIZE), bytearray(WLD_SIZE * WLD_SIZE)
    for s in range(4):
        section = _WLD_HEADER + s * _WLD_SECTION + 22
        ox, oz = (s % 2) * 128, (s // 2) * 128
        for z in range(128):
            row = (oz + z) * WLD_SIZE + ox
            height[row:row + 128] = b[section + z * 128:section + z * 128 + 128]
            texture[row:row + 128] = b[section + 2 * 16384 + z * 128:section + 2 * 16384 + z * 128 + 128]
    return World(height, texture)


@dataclass
class MapEntry:
    """One WORLD.INI map id: its scene, optional terrain, palette and settings."""
    map_id: int
    scene: str
    world: str
    palette: str
    settings: dict = field(default_factory=dict)


@dataclass
class WorldIni:
    """WORLD.INI: maps by id and where a new game starts."""
    maps: dict
    start_world: int
    start_marker: int


_ENTRY = re.compile(r'^world_(\w+)\[(\d+)\]$')


def _stem(path: str) -> str:
    """A path's file name without extension, upper case."""
    return re.split(r'[\\/]', path)[-1].rsplit('.', 1)[0].upper()


def load_world_ini(text: str) -> WorldIni:
    """Parse WORLD.INI's `world_<key>[id] = value` lines and the start settings."""
    by_id, start = {}, {}
    for raw in text.splitlines():
        line = raw.split(';')[0].strip()
        if '=' not in line:
            continue
        key, value = (s.strip() for s in line.split('=', 1))
        key = key.lower()
        if key in ('start_world', 'start_marker'):
            start[key] = int(value)
        m = _ENTRY.match(key)
        if m:
            by_id.setdefault(int(m.group(2)), {})[m.group(1)] = value
    maps = {i: MapEntry(i, _stem(d['map']), _stem(d['world']) if 'world' in d else '',
                        _stem(d['palette']) if 'palette' in d else 'REDGUARD', d)
            for i, d in by_id.items() if 'map' in d}
    return WorldIni(maps, start.get('start_world', 0), start.get('start_marker', 0))
