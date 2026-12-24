"""The palace bedrooms' pages: panels of green marble of any outline, sunk in a ground of small glazed tiles."""
from dataclasses import replace
from functools import partial

import numpy as np

from joinery import material
from overhaul_build import source_image
from palace_entrance import tiles
from palace_halls.pages import SKINS as HALLS, from_doors
from relief import Layer, box, every, less, polygon, rim
from scans import Stuff, smooth_colors, tiled
from skins import Skin, enlarge, source_pixels, step

SLAB = tiles.MARBLE
FROST = Stuff("Concrete034", .9, relief=1.2, contrast=.3, gloss=.7, hue=0)
#: The marble panels of each page as corners, and the blank door places among the tiles.
PANELS = {"117_12": (((22, 21), (235, 21), (235, 105), (22, 105)),), "116_12": (((22, 21), (107, 21), (107, 234), (84, 234), (84, 86), (22, 86)),), "116_5": (((21, 21), (214, 21), (50, 105), (21, 105)), ((93, 105), (234, 105), (234, 36))),
          "116_6": (((22, 21), (158, 21), (32, 105), (22, 105)), ((199, 21), (235, 21), (235, 105), (75, 105))), "117_11": (((22, 21), (106, 21), (106, 234), (22, 234)), ((150, 21), (235, 21), (235, 234), (150, 234))), "116_4": (((21.5, 22), (106, 22), (106, 105.5), (21.5, 105.5)),),
          "116_11": (((22, 21), (106, 21), (106, 71), (46, 71), (46, 235), (22, 235)), ((149.5, 21), (235, 21), (235, 235), (158, 235), (158, 71), (149.5, 71)))}
DOORS = {"116_12": ((-9, 107, 64, 265),), "116_11": ((68, 94, 136, 265),)}
SIZES = {"117_12": (256, 128), "116_12": (128, 256), "116_5": (256, 128), "116_6": (256, 128), "117_11": (256, 256), "116_4": (128, 128), "116_11": (256, 256)}


def fields(page):
    """The page's marble panels as one shape."""
    return every(*(polygon(*corners) for corners in PANELS[page]))


def molding(page):
    """The dark molding round each panel."""
    return less(lambda x, y: fields(page)(x, y) + 3.0, fields(page))


def paneled(page):
    """Marble panels in their moldings on a ground of tiles, the door places plain."""
    wide, tall = SIZES[page]
    ground, pixels = tiled(page, "palace00", round(tall / 3), round(wide / 3), 8, 1.0, 1.5), source_pixels(source_image(page, "palace00"))
    shape = ground.height.shape
    down, across = (np.mgrid[:shape[0], :shape[1]] + .5) / 8
    painted = np.dstack([enlarge(layer, shape) for layer in np.moveaxis(smooth_colors(pixels, 1.2), -1, 0)])
    slab = material(SLAB, (150, 150, 150), 4, max(shape))
    tone, relief = (field[:shape[0], :shape[1]] for field in (slab.color.mean(-1, keepdims=True) / slab.color.mean(), slab.height))
    stone = step(-.1, .1, fields(page)(across, down))
    trim = step(-.1, .1, molding(page)(across, down))
    plain = step(-.1, .1, every(*(box(*place) for place in DOORS[page]))(across, down)) if page in DOORS else 0 * stone
    smooth = np.clip(stone + trim + plain, 0, 1)
    color = ground.color * (1 - smooth[..., None]) + 1.15 * painted * tone * smooth[..., None]
    height = ground.height * (1 - smooth) + relief * smooth + trim * (9 + 5 * np.tanh(molding(page)(across, down))) - 4 * stone
    return Skin(np.clip(color, 0, 1), height.astype(np.float32), (ground.gloss * (1 - smooth) + SLAB.gloss * smooth).astype(np.float32))


def frosted():
    """The glass roof's clouded panes, that shine by themselves."""
    cloudy = tiles.composed("117_10", [], FROST, blur=3.0, folder="palace00")
    return replace(cloudy, light=cloudy.color)


#: What the models show: each panel sunk behind its raised molding.
LAYERS = {page: (Layer(molding(page), 1.4, SLAB), Layer(fields(page), -1.2, SLAB)) for page in PANELS}
LAYERS |= {page: (Layer(rim(box(19, 19, wide - 19, tall - 19), 3), 1.4, SLAB), Layer(box(22, 22, wide - 22, tall - 22), -1.2, SLAB)) for page, (wide, tall) in tiles.SIZES.items() if page == "116_2"} | {"116_0": tiles.WINDOW}
SKINS = {**{page: partial(paneled, page) for page in PANELS}, **{page: tiles.SKINS[page] for page in ("116_0", "116_1", "116_2", "116_3", "116_7")}, "116_9": partial(tiled, "116_9", "palace00", bright=1.0, fine=1.6),
         "111_8": HALLS["111_8"], "112_8": partial(from_doors, "112_8"), "117_10": frosted}
