"""The stones that the masonry pages draw, (left, right, top, bottom) in texels, closed up so that they fill the pages.

See: docs/commentary/assets_redguard_visual_overhaul.md#traced
"""
from functools import cache

import numpy as np

from overhaul_build import source_image

#: The stones of 131_0 and 131_2.
BLOCKS = ((0, 69, 0, 27), (0, 69, 27, 74), (0, 45, 74, 99), (45, 69, 74, 128), (0, 18, 99, 128), (18, 45, 99, 128), (69, 128, 6, 78), (69, 128, 78, 134))
#: Those of 90_0 and 180_0 inside the page, and those that run over its edge, and so turn the corners.
STONES = ((61, 117, 13, 68), (61, 117, 68, 187), (28, 61, 97, 187), (28, 117, 187, 239), (40, 94, 239, 256))
CORNERS = ((117, 189, 13, 97), (117, 156, 97, 167), (117, 156, 167, 239), (94, 168, 239, 256))
#: 90_0 and 180_0, with the narrow course along their top.
WALL = (*STONES, *CORNERS, (28, 92, 0, 13), (92, 156, 0, 13))
#: The same on its side, as 90_1 has it, and 90_2 with the stone cut in two where the paint ends.
ON_SIDE = tuple((256 - bottom, 256 - top, left, right) for left, right, top, bottom in WALL)
FLAKED = (*(one for one in ON_SIDE if one != (69, 159, 28, 61)), (69, 118, 28, 61), (118, 159, 28, 61))
RED = ((28, 61, -3, 73), (61, 115, -3, 73), (28, 115, 73, 125), (115, 156, -3, 51), (115, 156, 51, 125))
SLABS = ((0, 62, -28, 36), (0, 62, 36, 100), (62, 128, 4, 68), (62, 128, 68, 132))
#: {page: its stones}.
LAID = {"131_0": BLOCKS, "131_2": BLOCKS, "180_0": WALL, "180_2": RED, "90_0": WALL, "90_1": ON_SIDE, "90_2": FLAKED, "90_5": SLABS, "88_0": SLABS}


#: How much of the difference between two stones' colors is kept where blocks are carved in plain stone.
KEEP = .7


@cache
def shares(page):
    """((n, 3) color of each stone of a page as a share of the brightest, (3,) that brightest as a share of the page's mean)."""
    pixels = np.asarray(source_image(page).convert("RGB"), float)
    tall, wide = pixels.shape[:2]
    stones = np.array([pixels[np.ix_(np.arange(top, bottom) % tall, np.arange(left, right) % wide)].mean((0, 1)) for left, right, top, bottom in LAID[page]])
    stones = 1 + KEEP * (stones / pixels.mean((0, 1)) - 1)
    return stones / stones.max(0), stones.max(0)


def layouts(chosen):
    """{page: (its size, its stones)} of the `chosen` pages."""
    return {page: (source_image(page).size, LAID[page]) for page in chosen}
