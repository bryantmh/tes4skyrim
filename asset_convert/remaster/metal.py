"""How metal is drawn for Skyrim: dark paint, and a painted surrounding it reflects in its own color.

Skyrim adds the picture a surface reflects as it is, so metal of a color needs a picture of that color.
See: docs/commentary/asset_convert_remaster.md#metal
"""
from functools import lru_cache

import numpy as np

from asset_convert.texture.image_transcode import encode_cube

#: How bright metal is painted: what it shows is mostly what it reflects.
PAINT = 0.32
#: How bright metal is painted whose color the reflection does not have.
OWN_PAINT = 0.7
#: How fast metals of different color on one material turn its reflection gray.
MIXED = 4.0
#: How bright the reflection is drawn, and how glossy and strong the lamps' highlights are.
REFLECTION, GLOSS, HIGHLIGHT = 1.05, 90.0, 1.5
#: The highlight of what is not metal beside it, as a share of metal's.
OTHER_HIGHLIGHT = 0.3
#: Pixels a side of the reflected picture's six faces.
FACE = 32
#: How bright the surroundings are from straight down to straight up, by the height of the direction looked in.
HEIGHTS, LIGHT = (-1.0, -0.35, -0.05, 0.12, 0.4, 1.0), (0.05, 0.10, 0.30, 0.95, 0.34, 0.28)
#: Windows of light: the direction, how narrow, how bright.
WINDOWS = (((0.6, 0.5, 0.62), 14.0, 0.75), ((-0.7, 0.2, 0.68), 18.0, 0.6), ((0.1, -0.75, 0.65), 10.0, 0.5))
#: For each face of a cube map, which way its middle, its right and its bottom lie.
FACES = (((1, 0, 0), (0, 0, -1), (0, -1, 0)), ((-1, 0, 0), (0, 0, 1), (0, -1, 0)),
         ((0, 1, 0), (1, 0, 0), (0, 0, 1)), ((0, -1, 0), (1, 0, 0), (0, 0, -1)),
         ((0, 0, 1), (1, 0, 0), (0, -1, 0)), ((0, 0, -1), (-1, 0, 0), (0, -1, 0)))


def tint_of(color: np.ndarray, metal: np.ndarray) -> tuple:
    """The color, its strongest channel 1, that the `metal` of 0 to 1 in `color` [h, w, 3+] of 0 to 255 reflects in: its own
    where it is one metal, and the grayer the more its bright parts differ."""
    rgb = color[..., :3].astype(np.float32) / 255
    weight = metal * rgb.max(2) ** 2
    if not weight.any():
        return (1.0,) * 3
    mean = np.average(rgb, axis=(0, 1), weights=weight)
    mean = mean / mean.max()
    apart = min(float(np.average(unlike(rgb, mean), weights=weight)) * MIXED, 1)
    return tuple(float(c) for c in mean + (1 - mean) * apart)


def unlike(color: np.ndarray, tint) -> np.ndarray:
    """How far each hue of `color` [h, w, 3] is from `tint`, 0 to 1."""
    return np.abs(color / np.maximum(color.max(2, keepdims=True), 1e-3) - np.asarray(tint, np.float32)).max(2)


def painted(color: np.ndarray, rough: np.ndarray, metal: np.ndarray, tint: tuple) -> tuple:
    """(what `color` is multiplied by, how much is reflected) by the `tint` of the reflection."""
    own = np.clip(unlike(color, tint) * 2, 0, 1)
    paint = 1 - (1 - PAINT - (OWN_PAINT - PAINT) * own) * metal
    return paint[..., None], metal * color.max(2) / 255 * np.clip(1.2 - rough, 0, 1) * (1 - 0.6 * own)


def shine_of(rough: np.ndarray, metal: np.ndarray) -> np.ndarray:
    """How strong the highlight is, 0 to 1."""
    return (1 - rough) ** 1.5 * (OTHER_HIGHLIGHT + (1 - OTHER_HIGHLIGHT) * metal)


@lru_cache(1)
def surroundings() -> tuple:
    """The six gray faces [FACE, FACE] of 0 to 1 that metal reflects."""
    across = (np.arange(FACE) + 0.5) / FACE * 2 - 1
    out = []
    for middle, right, bottom in np.asarray(FACES, np.float32):
        to = middle + across[None, :, None] * right + across[:, None, None] * bottom
        to = to / np.linalg.norm(to, axis=2, keepdims=True)
        light = np.interp(to[..., 2], HEIGHTS, LIGHT)
        for way, narrow, bright in WINDOWS:
            light = light + bright * np.exp(narrow * (to @ (np.asarray(way) / np.linalg.norm(way)) - 1))
        out.append(np.clip(light, 0, 1))
    return tuple(out)


def cube_map(tint: tuple) -> bytes:
    """The DDS of the surroundings in the color `tint`."""
    return encode_cube([(face[..., None] * np.asarray(tint) * 255).round().astype(np.uint8) for face in surroundings()])
