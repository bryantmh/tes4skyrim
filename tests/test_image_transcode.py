"""encode_dds writes block-compressed textures Skyrim's D3D11 accepts."""
import struct

import numpy as np
from PIL import Image

from asset_convert.texture.image_transcode import encode_dds


def _dims(data: bytes) -> tuple:
    """(width, height) from a DDS header."""
    height, width = struct.unpack_from('<2I', data, 12)
    return width, height


def test_sides_round_up_to_whole_blocks():
    """A side that is not a multiple of 4 is resampled up to one; aligned sizes are kept."""
    for size, want in (((219, 96), (220, 96)), ((44, 63), (44, 64)), ((1, 1), (4, 4)), ((64, 32), (64, 32))):
        img = Image.fromarray(np.full((size[1], size[0], 4), 200, np.uint8), 'RGBA')
        assert _dims(encode_dds(img)) == want


def test_a_normal_maps_color_does_not_fade_with_its_shine():
    """Alpha that is data leaves every mip's color as it was; weighted by it, a matte normal map turned to noise."""
    flat = Image.new('RGBA', (16, 16), (128, 128, 255, 1))
    data = encode_dds(flat, coverage=False)
    last = np.frombuffer(data[-16:], '<u2')[4]
    assert (last >> 11, last & 31) == (16, 31)
