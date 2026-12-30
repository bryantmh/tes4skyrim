"""Uncompressed DDS formats Skyrim cannot read become 32-bit BGRA; a truncated mip chain keeps its whole levels.

Oblivion reads 8-bit luminance (glow maps), 16-bit (X1R5G5B5, A4R4G4B4 normal maps) and 24-bit RGB, and
tolerates a file shorter than its declared mip chain. Skyrim renders L8 red and refuses the rest
("unsupported format", "invalid DDS file"), and a block-compressed one whose sides are not whole 4x4 blocks.
`repair_bytes` fixes one file's bytes as texture_repair
writes it; a repaired file is left alone on the next run.

See: docs/commentary/asset_convert_texture.md#uncompressed-dds-formats
"""

import io
import struct
from typing import NamedTuple

import numpy as np
from PIL import Image

from asset_convert.texture.image_transcode import encode_dds

#: DDS pixel-format flags.
DDPF_ALPHAPIXELS = 0x1
DDPF_FOURCC = 0x4
DDPF_PALETTEINDEXED8 = 0x20
DDPF_RGB = 0x40
DDPF_LUMINANCE = 0x20000

#: DDS header flags.
DDSD_CAPS = 0x1
DDSD_HEIGHT = 0x2
DDSD_WIDTH = 0x4
DDSD_PITCH = 0x8
DDSD_PIXELFORMAT = 0x1000
DDSD_MIPMAPCOUNT = 0x20000
DDSD_LINEARSIZE = 0x80000

#: DDS caps.
DDSCAPS_COMPLEX = 0x8
DDSCAPS_TEXTURE = 0x1000
DDSCAPS_MIPMAP = 0x400000
#: caps2 bits (cube map, volume) whose layout is not one 2D mip chain.
_CAPS2_NOT_2D = 0x200 | 0x200000

#: Bytes per 4x4 block of the block-compressed FourCCs whose chain length is checked.
_BLOCK_BYTES = {b'DXT1': 8, b'DXT2': 16, b'DXT3': 16, b'DXT4': 16, b'DXT5': 16,
                b'ATI1': 8, b'BC4U': 8, b'ATI2': 16, b'BC5U': 16}
#: The block formats PIL decodes, resized to whole blocks when a side is not a multiple of 4.
PIL_BLOCKS = (b'DXT1', b'DXT3', b'DXT5')
#: Uncompressed bit counts Skyrim cannot read; 32-bit BGRA/RGBA it reads as it is.
_FOREIGN_BITS = (8, 16, 24)


# ---------------------------------------------------------------------------
# Header
# ---------------------------------------------------------------------------

class DdsInfo(NamedTuple):
    """The fields of a 2D DDS header these repairs read."""
    width: int
    height: int
    mips: int
    pf_flags: int
    fourcc: bytes
    bits: int
    masks: tuple


def parse_header(hdr: bytes):
    """The DdsInfo of a 128-byte DDS header; None when it is no DDS or no plain 2D texture."""
    if len(hdr) < 128 or hdr[:4] != b'DDS ':
        return None
    if struct.unpack_from('<I', hdr, 112)[0] & _CAPS2_NOT_2D:
        return None
    height, width = struct.unpack_from('<II', hdr, 12)
    mips = struct.unpack_from('<I', hdr, 28)[0]
    pf_flags = struct.unpack_from('<I', hdr, 80)[0]
    fourcc = hdr[84:88] if pf_flags & DDPF_FOURCC else b''
    return DdsInfo(width, height, max(1, mips), pf_flags, fourcc,
                   struct.unpack_from('<I', hdr, 88)[0], struct.unpack_from('<4I', hdr, 92))


def is_foreign(info) -> bool:
    """Whether `info` is an uncompressed RGB or luminance format Skyrim cannot read."""
    if info is None or info.fourcc or info.pf_flags & DDPF_PALETTEINDEXED8:
        return False
    return bool(info.pf_flags & (DDPF_RGB | DDPF_LUMINANCE)) and info.bits in _FOREIGN_BITS


def level_dims(width: int, height: int, count: int) -> list:
    """Every mip level's (width, height), largest first, stopping at 1x1."""
    dims = [(width, height)]
    while len(dims) < count and dims[-1] != (1, 1):
        w, h = dims[-1]
        dims.append((max(1, w // 2), max(1, h // 2)))
    return dims


def _level_bytes(info: DdsInfo, w: int, h: int) -> int:
    """Bytes one `w` x `h` level of `info`'s format takes."""
    if info.fourcc:
        return max(1, (w + 3) // 4) * max(1, (h + 3) // 4) * _BLOCK_BYTES[info.fourcc]
    return w * h * info.bits // 8


def whole_levels(info: DdsInfo, body_len: int) -> list:
    """The byte size of each leading mip level `body_len` bytes hold completely."""
    sizes, used = [], 0
    for w, h in level_dims(info.width, info.height, info.mips):
        size = _level_bytes(info, w, h)
        if used + size > body_len:
            break
        sizes.append(size)
        used += size
    return sizes


def _set_levels(hdr: bytearray, levels: int) -> None:
    """Declare `levels` mip levels in `hdr`, with the flags and caps that count implies."""
    flags = struct.unpack_from('<I', hdr, 8)[0] & ~DDSD_MIPMAPCOUNT
    struct.pack_into('<I', hdr, 8, flags | (DDSD_MIPMAPCOUNT if levels > 1 else 0))
    struct.pack_into('<I', hdr, 28, levels)
    caps = struct.unpack_from('<I', hdr, 108)[0] & ~(DDSCAPS_COMPLEX | DDSCAPS_MIPMAP)
    struct.pack_into('<I', hdr, 108,
                     caps | DDSCAPS_TEXTURE | ((DDSCAPS_COMPLEX | DDSCAPS_MIPMAP) if levels > 1 else 0))


def _bgra_header(hdr: bytes, width: int, levels: int) -> bytes:
    """`hdr` re-declared as uncompressed 32-bit BGRA with `levels` mip levels."""
    out = bytearray(hdr[:128])
    struct.pack_into('<I', out, 8, DDSD_CAPS | DDSD_HEIGHT | DDSD_WIDTH | DDSD_PIXELFORMAT | DDSD_PITCH)
    struct.pack_into('<I', out, 20, width * 4)
    struct.pack_into('<II', out, 76, 32, DDPF_RGB | DDPF_ALPHAPIXELS)
    out[84:88] = b'\0\0\0\0'
    struct.pack_into('<5I', out, 88, 32, 0x00FF0000, 0x0000FF00, 0x000000FF, 0xFF000000)
    _set_levels(out, levels)
    return bytes(out)


# ---------------------------------------------------------------------------
# Pixels
# ---------------------------------------------------------------------------

def _pixels(body: bytes, bits: int) -> np.ndarray:
    """Each little-endian pixel of `body` as a uint32."""
    raw = np.frombuffer(body, np.uint8).reshape(-1, bits // 8).astype(np.uint32)
    return sum(raw[:, i] << np.uint32(8 * i) for i in range(bits // 8))


def _channel(px: np.ndarray, mask: int, absent: int) -> np.ndarray:
    """The `mask` channel of `px` scaled to 0-255, rounding; `absent` everywhere when `mask` is 0."""
    if not mask:
        return np.full(px.shape, absent, np.uint8)
    shift = (mask & -mask).bit_length() - 1
    top = mask >> shift
    vals = (px >> np.uint32(shift)) & np.uint32(top)
    return ((vals * 255 + top // 2) // top).astype(np.uint8)


def decode_bgra(body: bytes, info: DdsInfo) -> bytes:
    """`body` (whole pixels of `info`'s format) as BGRA8 bytes; luminance fills R, G and B alike."""
    px = _pixels(body, info.bits)
    r_mask, g_mask, b_mask, a_mask = info.masks
    red = _channel(px, r_mask, 0)
    lum = info.pf_flags & DDPF_LUMINANCE
    green = red if lum else _channel(px, g_mask, 0)
    blue = red if lum else _channel(px, b_mask, 0)
    alpha = _channel(px, a_mask if info.pf_flags & DDPF_ALPHAPIXELS else 0, 0xFF)
    return np.stack([blue, green, red, alpha], axis=1).tobytes()


# ---------------------------------------------------------------------------
# Repairs
# ---------------------------------------------------------------------------

def repair_bytes(data: bytes) -> tuple:
    """(repaired bytes, 'transcoded' | 'trimmed') of one DDS; (data, None) when nothing is to do or not even
    level 0 is whole."""
    info = parse_header(data[:128])
    if info is None or (not info.fourcc and not info.bits) or (info.fourcc and info.fourcc not in _BLOCK_BYTES):
        return data, None
    foreign = is_foreign(info)
    declared = len(level_dims(info.width, info.height, info.mips))
    sizes = whole_levels(info, len(data) - 128)
    partial = info.fourcc in PIL_BLOCKS and (info.width % 4 or info.height % 4)
    if not sizes or (not foreign and not partial and len(sizes) == declared):
        return data, None
    body = data[128:128 + sum(sizes)]
    if partial:
        return encode_dds(Image.open(io.BytesIO(data)), coverage=False), 'transcoded'
    if foreign:
        return _bgra_header(data, info.width, len(sizes)) + decode_bgra(body, info), 'transcoded'
    hdr = bytearray(data[:128])
    _set_levels(hdr, len(sizes))
    return bytes(hdr) + body, 'trimmed'
