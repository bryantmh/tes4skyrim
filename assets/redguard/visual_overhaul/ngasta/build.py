"""Build N'Gasta's crouching stone giant and its turning head, their painted muscles and headdress sculpted for real."""
from functools import lru_cache, partial
from pathlib import Path
import sys

import numpy as np
from scipy.ndimage import gaussian_filter, map_coordinates
from scipy.spatial import cKDTree

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from cage_sculpt import smoothstep
from overhaul_build import ARCHIVE, model_references, source_image
from refine import read_shell
from skins import source_pixels
from statue import Statue, run

#: Page texels blurred away as dither, and the widest form a page's light still counts as shape rather than shade.
DITHER, WIDEST = 1.3, 15.0
#: Neighboring samples blended at each clay point, so relief runs on across the pages' seams.
BLENDED = 12


@lru_cache(None)
def page_relief(page):
    """The painted light of `page` as height, about -1..1: lit forms stand out and shadowed lines sink."""
    light = source_pixels(source_image(page, "necro")).mean(-1)
    form = gaussian_filter(light, DITHER, mode="nearest") - gaussian_filter(light, WIDEST, mode="nearest")
    return np.tanh(form / (2.2 * form.std() + 1e-6))


@lru_cache(None)
def painted(name, spacing):
    """(tree of places on the source `name`, about `spacing` units apart, and the painted height at each)."""
    shell = read_shell(next(iter(model_references(ARCHIVE, [name]).values())))
    places, heights = [], []
    for corners, uv, page in zip(shell.points[shell.faces], shell.uv, shell.page):
        longest = max(np.linalg.norm(corners - np.roll(corners, 1, 0), axis=1))
        count = int(np.ceil(longest / spacing)) + 1
        i, j = np.nonzero(np.add.outer(np.arange(count + 1), np.arange(count + 1)) <= count)
        share = np.column_stack([i, j, count - i - j]) / count
        places.append(share @ corners)
        heights.append(at_page(page, share @ uv) if page.startswith("464_") else np.zeros(len(share)))
    return cKDTree(np.concatenate(places)), np.concatenate(heights)


def at_page(page, uv):
    """The height of `page` at each `uv`."""
    relief = page_relief(page)
    place = np.mod(uv[:, ::-1], 1) * relief.shape - .5
    return map_coordinates(relief, place.T, order=1, mode="grid-wrap")


def relief_at(name, spacing, points):
    """The painted height at `points`, blended from the nearest places of the source."""
    tree, heights = painted(name, spacing)
    gap, near = tree.query(points, k=BLENDED)
    share = np.exp(-((gap - gap[:, :1]) / (1.6 * spacing)) ** 2)
    return (share * heights[near]).sum(1) / share.sum(1)


def carved(brush, name, spacing, depth, beads=(), hands=False):
    """Raise and sink the clay by what the source paints, then weather it.

    `beads` are the headdress's round studs; `hands` works the giant's open hands, too thin for relief, finger by finger.
    """
    fade = smoothstep(0, 1.5 * depth, brush.depth(brush.points) + 1.6 * depth)
    if hands:
        out = np.abs(brush.points[:, 0])
        fade *= smoothstep(470, 380, out) * smoothstep(-500, -430, brush.points[:, 2])
        fingers(brush.fold(0))
    brush.swell(depth * relief_at(name, spacing, brush.points) * fade)
    for center, radius in beads:
        for side in (1, -1):
            brush.ball((side * center[0], *center[1:]), (radius,) * 3, k=.25 * radius)
    calm = .25 if hands else 1.0
    brush.rough(.10 * depth * calm, 5.0 * depth, 3)
    brush.rough(.05 * depth * calm, 1.2 * depth, 6)


def fingers(brush):
    """Four fingers bent back flat under the load, a thumb toward the face, and the palm they spring from."""
    for along in np.linspace(12, 76, 4):
        brush.tube([(462, along, 276), (490, along, 295), (512, along, 304), (534, along + 1, 302)], (15, 12, 11, 8.5), k=5)
    brush.tube([(462, 4, 236), (480, -18, 240), (482, -38, 254), (482, -58, 266)], (18, 14, 11.5, 8), k=9)
    brush.ball((458, 46, 238), (30, 45, 48), k=14)


def mossy(name, spacing, points):
    """Moss and grime gather in the sunken lines."""
    sunk = smoothstep(.1, -.6, relief_at(name, spacing, points))
    return np.column_stack([.18 + .6 * sunk, 0 * sunk, .25 * sunk])


#: The studs along the tall headdress, where page 464_1 paints them: (place, radius).
STUDS = (((21, -262, 292), 9), ((29, -205, 263), 10), ((38, -150, 235), 10), ((46, -88, 202), 11))
STONE = {"paint": "palegreen", "cube": None, "glossiness": 20.0, "specular": .35}
STATUES = {
    "ncstatue": Statue((partial(carved, name="ncstatue", spacing=5.0, depth=11.0, hands=True),), partial(mossy, "ncstatue", 5.0),
                       rounding=9.0, size=1.4, triangles=26000, texture=4096, reach=110.0, **STONE),
    "ncsthead": Statue((partial(carved, name="ncsthead", spacing=2.5, depth=6.5, beads=STUDS),), partial(mossy, "ncsthead", 2.5),
                       rounding=5.0, size=2.6, triangles=14000, texture=2048, reach=110.0, **STONE)}

if __name__ == "__main__":
    run("ngasta", STATUES, __doc__)
