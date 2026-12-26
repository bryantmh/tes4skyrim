"""The numpy decoder of uncompressed DDS files gives Pillow's own pixels. See: docs/commentary/asset_convert_texture.md"""

import io
import struct

import numpy as np
import pytest
from PIL import DdsImagePlugin, Image

from asset_convert.texture import dds_rgb

FORMATS = {
    'BGRA8': (32, (0xFF0000, 0xFF00, 0xFF, 0xFF000000)),
    'BGRX8': (32, (0xFF0000, 0xFF00, 0xFF)),
    'BGR8': (24, (0xFF0000, 0xFF00, 0xFF)),
    'B5G6R5': (16, (0xF800, 0x7E0, 0x1F)),
    'A1R5G5B5': (16, (0x7C00, 0x3E0, 0x1F, 0x8000)),
    'A4R4G4B4': (16, (0xF00, 0xF0, 0xF, 0xF000)),
    'no green': (32, (0xFF0000, 0, 0xFF, 0xFF000000)),
    'A2R10G10B10': (32, (0x3FF00000, 0xFFC00, 0x3FF, 0xC0000000)),
}


def _dds(bits: int, masks: tuple, wide: int = 40, high: int = 28, seed: int = 5) -> bytes:
    """An uncompressed DDS of random pixels."""
    flags = 0x40 | (len(masks) == 4)
    header = struct.pack('<4s7I44x', b'DDS ', 124, 0x1007, high, wide, wide * bits // 8, 0, 1)
    header += struct.pack('<4I', 32, flags, 0, bits) + struct.pack('<4I', *(*masks, 0)[:4])
    header += struct.pack('<5I', 0x1000, 0, 0, 0, 0)
    return header + np.random.default_rng(seed).integers(0, 256, wide * high * bits // 8, np.uint8).tobytes()


def _pixels(data: bytes, decoder) -> tuple:
    """(mode, pixels) of a DDS through one decoder class."""
    kept = Image.DECODERS['dds_rgb']
    Image.register_decoder('dds_rgb', decoder)
    try:
        image = dds_rgb.open_image(io.BytesIO(data))
        return image.mode, image.tobytes()
    finally:
        Image.DECODERS['dds_rgb'] = kept


@pytest.mark.parametrize('name', FORMATS)
def test_every_format_decodes_to_pillows_pixels(name):
    """Channel order, padding, narrow channels and an absent one."""
    data = _dds(*FORMATS[name])
    assert _pixels(data, dds_rgb.RgbDecoder) == _pixels(data, DdsImagePlugin.DdsRgbDecoder)


def test_a_cut_off_file_fails_as_it_does_in_pillow():
    """A missing last row is an error, not a picture with garbage in it."""
    data = _dds(*FORMATS['BGRA8'])[:-100]
    for decoder in (dds_rgb.RgbDecoder, DdsImagePlugin.DdsRgbDecoder):
        with pytest.raises(ValueError):
            _pixels(data, decoder)


def test_importing_the_module_replaces_the_slow_decoder():
    """Any later `Image.open` in the process uses the fast one."""
    assert Image.DECODERS['dds_rgb'] is dds_rgb.RgbDecoder
