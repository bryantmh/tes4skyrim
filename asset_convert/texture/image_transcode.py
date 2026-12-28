"""Transcode shipped .tga/.bmp textures into the .dds the meshes name.

See: docs/commentary/asset_convert_texture.md#loose-tgabmp-textures
"""

import io

import numpy as np
from PIL import Image

from asset_convert.texture.dds_codec import (dds_header, encode_bc4_channel,
                                             encode_dxt1_quality)

#: Alpha below this counts as authored transparency, so the DDS needs DXT5.
OPAQUE_ALPHA = 250
#: The header's two capability words of a cube map with all six faces and mip levels.
CUBE_CAPS = (0x401008).to_bytes(4, 'little') + (0xFE00).to_bytes(4, 'little')


def _pad_to_blocks(arr):
    """An (h,w,c) image padded up to a multiple of 4 in both axes."""
    h, w = arr.shape[:2]
    ph, pw = (h + 3) & ~3, (w + 3) & ~3
    if (ph, pw) == (h, w):
        return arr
    out = np.zeros((ph, pw, arr.shape[2]), np.uint8)
    out[:h, :w] = arr
    return out


def _encode_mip(rgba, with_alpha):
    """One mip level as DXT1 or DXT5 block bytes.

    A DXT5 block is the BC4 alpha block followed by an unmodified DXT1 color
    block, so both halves come from the encoders dds_codec already has.
    """
    padded = _pad_to_blocks(rgba)
    color = encode_dxt1_quality(padded[:, :, :3])
    if not with_alpha:
        return color
    alpha = encode_bc4_channel(padded[:, :, 3])
    color = np.frombuffer(color, np.uint8).reshape(-1, 8)
    return np.concatenate([alpha, color], axis=1).tobytes()


def _rect_header(w, h, linear_size, mip_count, fourcc):
    """`dds_header` with dwWidth, the fourth word after the magic, patched."""
    hdr = bytearray(dds_header(h, linear_size, fourcc, mip_count))
    hdr[16:20] = int(w).to_bytes(4, 'little')
    return bytes(hdr)


def _halved(img: Image.Image, coverage: bool) -> Image.Image:
    """The next mip level; color is weighted by alpha only when alpha is `coverage`."""
    size = max(1, img.size[0] // 2), max(1, img.size[1] // 2)
    if coverage:
        return img.resize(size, Image.LANCZOS)
    return Image.merge('RGBA', [band.resize(size, Image.LANCZOS) for band in img.split()])


def encode_dds(img: Image.Image, coverage: bool = True) -> bytes:
    """DXT1/DXT5 DDS bytes with a full mip chain, from any PIL image.

    DXT5 is chosen only when the alpha channel carries real transparency; an
    opaque or alpha-less source halves in size as DXT1. A side that is not a
    multiple of 4 is resampled up to one, as Skyrim's D3D11 rejects such a
    block-compressed texture. `coverage` is False when alpha is data, not opacity
    (a normal map's shine), so color stays unweighted. See: docs/commentary/asset_convert_texture.md#loose-tgabmp-textures
    """
    rgba = img.convert('RGBA')
    size = tuple((side + 3) & ~3 for side in rgba.size)
    if size != rgba.size:
        rgba = rgba.resize(size, Image.LANCZOS)
    with_alpha = bool(
        (np.asarray(rgba, dtype=np.uint8)[:, :, 3] < OPAQUE_ALPHA).any())

    mips = []
    w, h = rgba.size
    cur = rgba
    while True:
        mips.append(_encode_mip(np.asarray(cur, dtype=np.uint8), with_alpha))
        if cur.size == (1, 1):
            break
        cur = _halved(cur, coverage)

    return _joined(w, h, mips, with_alpha)


def _joined(w, h, blocks, with_alpha):
    """DDS bytes of encoded mip levels, largest first."""
    fourcc = b'DXT5' if with_alpha else b'DXT1'
    return _rect_header(w, h, len(blocks[0]), len(blocks), fourcc) + b''.join(blocks)


def encode_mips(levels) -> bytes:
    """DXT5 DDS bytes of ready-made RGBA mip levels (h, w, 4), largest first."""
    h, w = levels[0].shape[:2]
    return _joined(w, h, [_encode_mip(level, True) for level in levels], True)


def encode_cube(faces) -> bytes:
    """DXT1 DDS bytes of a cube map with full mip chains, from its six square RGB faces in Direct3D's order."""
    side, blocks = len(faces[0]), b''
    count = side.bit_length()
    for face in faces:
        for level in range(count):
            size = max(side >> level, 1)
            image = Image.fromarray(face).convert('RGBA').resize((size, size), Image.BOX)
            blocks += _encode_mip(np.asarray(image, dtype=np.uint8), False)
    header = bytearray(_rect_header(side, side, side * side // 2, count, b'DXT1'))
    header[108:116] = CUBE_CAPS
    return bytes(header) + blocks


def transcode_bytes(data: bytes, name: str) -> 'bytes | None':
    """The DDS of the .tga/.bmp bytes `data`; None, reported under `name`, when it cannot be decoded."""
    try:
        with Image.open(io.BytesIO(data)) as img:
            return encode_dds(img, not name.lower().rsplit('.', 1)[0].endswith('_n'))
    except Exception as exc:
        print(f"    {name}: {exc}")
        return None
