"""The pictures of the island's rock: a scanned cliff of layered sandstone, and the face of one of its beds.

See: docs/commentary/assets_redguard_visual_overhaul.md#sandstone
"""
import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter

from asset_convert.texture.image_transcode import encode_dds
from scans import haven_maps
from tes4_export.redguard_swap_far import SHADE
from tes4_export.redguard_swap_strata import FAR, FLAT, FOLDER, SIDE

#: Poly Haven's scans (CC0) of the two.
SCANS = {SIDE: "cliff_side", FLAT: "sandstone_cracks"}
#: The mean colors: the island's sand, warmer on upright faces, which the island's shade turns green.
COLOR = {SIDE: np.array((188.0, 126.0, 76.0)), FLAT: np.array((168.0, 125.0, 84.0))}
#: The most green for a red, and blue for a green, that dry sandstone has.
WARM = .74
#: How much of a scan's own hues stays, how strong its light and dark is, and texels its broad shadows are evened over.
HUE, CONTRAST, BROAD = {SIDE: .5, FLAT: .3}, {SIDE: 1.15, FLAT: 1.0}, 260
#: The gloss of dry stone, and the side of the distant picture.
GLOSS, DISTANT = .12, 512


def page(stem):
    """(color 0..255, normal 0..255) of one scan, evenly lit and in the island's color."""
    color, normal, hollow = haven_maps(SCANS[stem], ("Diffuse", "nor_dx", "AO"))
    light = color.mean(-1)
    color = color / np.maximum(gaussian_filter(light, BROAD, mode="wrap")[..., None], 1)
    light = color.mean(-1, keepdims=True)
    tone = color / color.mean((0, 1)) * HUE[stem] + light / light.mean() * (1 - HUE[stem])
    tone = np.maximum(1 + (tone - 1) * CONTRAST[stem], .05) * (.45 + .55 * hollow / 255)
    red, green, blue = np.moveaxis(tone / tone.mean((0, 1)) * COLOR[stem], -1, 0)
    green = np.minimum(green, red * WARM)
    return np.dstack([red, green, np.minimum(blue, green * WARM)]), normal


def dds(array):
    """DDS bytes of a (h, w, 3) color or a (h, w, 4) normal map with its gloss, 0..255."""
    pixels = np.clip(array, 0, 255).round().astype(np.uint8)
    return encode_dds(Image.fromarray(pixels, "RGBA" if pixels.shape[2] == 4 else "RGB"), coverage=False)


def pictures():
    """{path: DDS} of the two materials and of the distant one, darker because distant meshes keep no vertex colors."""
    out = {}
    for stem in SCANS:
        color, normal = page(stem)
        packed = np.dstack([normal, np.full(normal.shape[:2], GLOSS * 255)])
        out |= {FOLDER / f"{stem}.dds": dds(color), FOLDER / f"{stem}_n.dds": dds(packed)}
        if stem == SIDE:
            step = len(color) // DISTANT
            small = [part.reshape(DISTANT, step, DISTANT, step, -1).mean((1, 3)) for part in (color * SHADE, packed)]
            out |= {FOLDER / f"{FAR}.dds": dds(small[0]), FOLDER / f"{FAR}_n.dds": dds(small[1])}
    return out
