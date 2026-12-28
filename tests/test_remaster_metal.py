"""Metal reflects in its own color, and one of two metals on a material shows its own paint."""
import io
import struct

import numpy as np
from PIL import Image

from asset_convert.remaster import metal

GOLD, STEEL = (200, 150, 50), (160, 160, 160)


def page(*colors) -> np.ndarray:
    """One row of pixels of `colors`."""
    return np.array([colors], np.float32)


def test_one_metal_reflects_in_its_own_color():
    """Gold's reflection is gold, and what is not metal does not count."""
    assert np.allclose(metal.tint_of(page(GOLD, STEEL), np.array([[1.0, 0.0]])), (1, 0.75, 0.25), atol=0.01)


def test_two_metals_reflect_gray_and_the_colored_one_is_painted():
    """Steel beside gold stays gray and reflects more; the gold keeps more paint."""
    color, both = page(GOLD, STEEL), np.ones((1, 2))
    tint = metal.tint_of(color, both)
    assert min(tint) > 0.95
    paint, mirror = metal.painted(color, np.full((1, 2), 0.3), both, tint)
    assert paint[0, 0, 0] > paint[0, 1, 0] and mirror[0, 1] > mirror[0, 0]


def test_what_is_not_metal_keeps_its_paint_and_reflects_nothing():
    """Wood on a material with metal is drawn as before."""
    paint, mirror = metal.painted(page(GOLD), np.zeros((1, 1)), np.zeros((1, 1)), (1.0, 1.0, 1.0))
    assert paint[0, 0, 0] == 1 and mirror[0, 0] == 0


def test_sky_is_above_and_the_cube_map_is_whole():
    """Direct3D's third pair of faces is up, then down; all six have every mip level."""
    faces = metal.surroundings()
    assert faces[4].mean() > 2 * faces[5].mean()
    data = metal.cube_map((1.0, 0.5, 0.2))
    assert struct.unpack_from('<4I', data, 108)[:2] == (0x401008, 0xFE00) and len(data) == 128 + 6 * 696
    first = np.asarray(Image.open(io.BytesIO(data)).convert('RGB')).astype(float)
    assert first[..., 0].mean() > first[..., 1].mean() > first[..., 2].mean()
