"""Opening game textures: Pillow's `Image.open`, with uncompressed DDS files decoded by numpy.

Pillow decodes those a pixel at a time in Python, 1.2 s for a 1024x1024 texture. The decoder here gives the same bytes.

See: docs/commentary/asset_convert_texture.md#uncompressed-dds-decoder
"""

import numpy as np
from PIL import DdsImagePlugin, Image

open_image = Image.open

#: A channel wider than this many values keeps Pillow's own decoder.
_WIDEST = 1 << 16


def _channel(pixels: np.ndarray, mask: int) -> np.ndarray:
    """The 8-bit values of the `mask` channel, scaled and cut off as Pillow does; 0 without a mask."""
    if not mask:
        return np.zeros(len(pixels), np.uint8)
    shift = (mask & -mask).bit_length() - 1
    top = mask >> shift
    scaled = np.array([int(value / top * 255) for value in range(top + 1)], np.uint8)
    return scaled[(pixels & np.uint32(mask)) >> np.uint32(shift)]


class RgbDecoder(DdsImagePlugin.DdsRgbDecoder):
    """Pillow's decoder for uncompressed DDS pixels, a whole image at a time."""

    def decode(self, buffer) -> tuple:
        """Read the first mip level's pixels from the file and hand Pillow their channels."""
        bits, masks = self.args
        size = bits // 8
        if size not in (1, 2, 3, 4) or any(mask >> ((mask & -mask).bit_length() - 1) >= _WIDEST for mask in masks if mask):
            return super().decode(buffer)
        raw = self.fd.read(self.state.xsize * self.state.ysize * size)
        raw = np.frombuffer(raw, np.uint8, len(raw) // size * size).reshape(-1, size)
        whole = np.zeros((len(raw), 4), np.uint8)
        whole[:, :size] = raw
        pixels = whole.view('<u4').ravel()
        self.set_as_raw(np.stack([_channel(pixels, mask) for mask in masks], axis=1).tobytes())
        return -1, 0


Image.register_decoder('dds_rgb', RgbDecoder)
