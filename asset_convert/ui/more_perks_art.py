"""The pictures of the More Perks skies: a constellation, and a telescope's view of space.

The sky is made from NASA's James Webb Space Telescope image "Cosmic Cliffs in the Carina Nebula" (credit: NASA, ESA,
CSA, STScI; free to use with that credit). The Steed is a vector trace of Oblivion's birthsign engraving.

See: docs/plans/more_perks.md#domes
"""

import json
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

#: The near-infrared (NIRCam) picture's top, in its published colors.
SKY_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'more_perks_sky.jpg')

#: The space the Steed and its stars are drawn in, and its size on the stage.
FIGURE_W, FIGURE_H, FIGURE_SCALE = 640, 495, 1.2

#: The Steed in that space: strokes (`edge`, `line`), and filled outlines each with its holes (`hair`, `hatch`).
STEED_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'more_perks_steed.json')

#: How strong (0-255) and how wide (stage pixels; 0 for the filled shapes) each part is drawn, and the line color.
STEED_PARTS = {'hatch': (42, 0), 'hair': (100, 0), 'line': (120, 1.3), 'edge': (195, 1.7)}
STEED_RGB = (170, 215, 255)

#: How many times larger it is drawn before it is scaled down smooth.
SMOOTH = 3


def steed_part(shapes: list, strength: int, width: float) -> np.ndarray:
    """One part of the Steed at its stage size, as brightness."""
    k = FIGURE_SCALE * SMOOTH
    mask = Image.new('L', (int(FIGURE_W * k), int(FIGURE_H * k)), 0)
    draw = ImageDraw.Draw(mask)
    for shape in shapes:
        for i, points in enumerate([shape] if width else shape):
            line = [(x * k, y * k) for x, y in points]
            if width:
                draw.line(line, fill=strength, width=round(width * SMOOTH), joint='curve')
            elif len(line) > 2:
                draw.polygon(line, fill=0 if i else strength)
    return np.asarray(mask.resize((int(FIGURE_W * FIGURE_SCALE), int(FIGURE_H * FIGURE_SCALE)), Image.LANCZOS), float)


def steed() -> Image.Image:
    """The Steed at its stage size: glowing lines and shading on nothing."""
    with open(STEED_FILE, encoding='ascii') as fh:
        parts = json.load(fh)
    light = np.maximum.reduce([steed_part(parts[name], *look) for name, look in STEED_PARTS.items()])
    line = Image.fromarray(light.astype('uint8'))
    glow = sum(share * np.asarray(line.filter(ImageFilter.GaussianBlur(radius)), float)
               for radius, share in ((3, .8), (14, 1.1)))
    image = Image.new('RGBA', line.size, (*STEED_RGB, 0))
    image.putalpha(Image.fromarray(np.clip(light + glow, 0, 255).astype('uint8')))
    return image


def sky() -> Image.Image:
    """The telescope picture."""
    return Image.open(SKY_FILE).convert('RGBA')
