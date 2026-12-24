"""N'Gasta's rooms: great green blocks, flagstones, colored windows, hide banners, rusted plates, and the pools he works at."""
from dataclasses import replace
from functools import lru_cache, partial
from pathlib import Path
from runpy import run_path

import numpy as np
from scipy.ndimage import gaussian_filter

from joinery import material
from overhaul_build import source_image
import rigging.build as rigging
from relief import Layer, box, carved, every, mirrored, oval, polygon, traced, within
from scans import Stuff, aged, cut, smooth_colors, surface
from skins import Skin, enlarge, noise, source_pixels

STONE = Stuff("Rock030", 1.2, relief=3.0, contrast=1.1, gloss=.12, hue=.3)
FLOOR = Stuff("Rock030", relief=2.6, contrast=.9, gloss=.2, hue=.1)
RUST = Stuff("Rust004", .8, relief=2.4, contrast=1.1, gloss=.3, hue=.4)
HIDE = Stuff("Leather026", .8, relief=1.8, contrast=1.0, gloss=.25, hue=.3)
OAK = Stuff("Wood067", .7, relief=2.4, contrast=1.0, gloss=.2, hue=.2)
GLASS = Stuff("Concrete034", .8, relief=.7, contrast=.7, gloss=.7, hue=.1)
LEAD = Stuff("Metal023", .6, relief=1.2, contrast=1.0, gloss=.4, hue=.2)
BONE = Stuff("Concrete034", relief=1.4, contrast=.8, gloss=.3, hue=.1)
LIQUID = Stuff("Marble012", relief=.5, contrast=.3, gloss=.6, hue=.0)


@lru_cache(None)
def table(file):
    """What another family's script defines."""
    return run_path(str(Path(__file__).resolve().parents[1] / file))


def borrowed(file, page):
    """The skin another family's script paints for `page`."""
    return table(file)["SKINS"][page]()


TOWER, ISLE = "ngasta_tower/pages.py", "necropolis/pages.py"
#: The ragged hide every banner is cut from, and the rod it hangs on.
SKIN = polygon((16, 18), (112, 18), (111, 60), (107, 70), (112, 76), (111, 118), (105, 124), (111, 130), (110, 160), (104, 170), (111, 176), (113, 198), (103, 203), (92, 196), (80, 203), (66, 197), (50, 204), (38, 198), (24, 203), (14, 196),
               (17, 150), (13, 118), (20, 106), (16, 96), (17, 60))
BANNER = (Layer(box(3, 16.5, 125, 24, 2), 8.0, OAK, (70, 48, 26), 9.0, 8.0), Layer(SKIN, 3.0, HIDE, None, 6.0, 5.0, wear=.3))
PLATE = polygon((44.7, 21.6), (153, 21.6), (134, 78.6), (173, 88.5), (160, 182), (35, 182), (22.6, 88.5), (62.6, 78.6))
SIDE = polygon((-9, -9), (15.5, -9), (20, 47), (2.4, 90), (13, 182), (-9, 182))
RED, BLUE, GOLD, BROWN = (206, 44, 30), (28, 112, 168), (252, 206, 48), (190, 104, 70)
#: The panes of the pointed windows: where the middle of each lies on the page, and its color.
PANES = ((33, 6, RED), (20, 26, BLUE), (45, 25, GOLD), (7, 46, RED), (31, 52, BROWN), (54, 44, RED), (20, 72, GOLD), (49, 75, BLUE), (5, 103, BLUE), (28, 99, BROWN), (54, 98, GOLD), (20, 125, RED), (47, 123, BLUE), (0, 134, GOLD), (65, 130, RED),
         (7, 157, BLUE), (31, 151, GOLD), (55, 160, RED), (15, 183, RED), (43, 179, BLUE), (10, 210, BLUE), (38, 208, GOLD), (60, 205, RED), (3, 233, BROWN), (26, 233, RED), (48, 227, BLUE), (9, 253, GOLD), (35, 252, BLUE), (57, 248, RED))
GLAZING = polygon((-9, 265), (-9, 40), (32, -1), (73, 40), (73, 265))
CELLS = [table(TOWER)["pane"](number, 1.5, PANES) for number in range(len(PANES))]
WINDOW = (*(Layer(within(cell, GLAZING), -.1, GLASS, spot[2], lift=1.0, dome=3.0, flat=True, wear=0) for cell, spot in zip(CELLS, PANES)), Layer(GLAZING, -7.0, LEAD, (58, 60, 62), lift=4.0, wear=0))
LAYERS = {"262_4": tuple(replace(layer, height=-3.0) for layer in table(TOWER)["LAYERS"]["262_4"]), "266_7": table(TOWER)["LAYERS"]["266_7"], **dict.fromkeys(("56_0", "56_1", "56_2"), BANNER),
          "262_3": WINDOW,
          "264_12": (Layer(PLATE, 4.0, RUST, None, 9.0, 5.0, wear=.45), Layer(every(SIDE, mirrored(SIDE, 98)), 4.0, RUST, None, 9.0, 5.0, wear=.45)),
          "262_2": (Layer(traced("262_2", (26, 24, 20), (78, 78, 78), .5, (0, 0, 256, 256), even=30.0), -3.0, FLOOR, None, lift=11.0, flat=True, wear=0),),
          "274_11": (Layer(every(oval(18.5, 56, 8.5, 9.5), oval(45, 55, 8.5, 9.5)), -6.0, BONE, (14, 13, 13), wear=0), Layer(polygon((34, 66), (40, 80), (35, 84), (28, 80)), -4.0, BONE, (16, 15, 15), wear=0))}


def drawn(page):
    """One carved page, looked up here so a worker can paint it."""
    how = {"262_3": {"scale": 16, "blur": 1.4, "bright": 2.0}, **dict.fromkeys(("56_0", "56_1", "56_2"), {"blur": .8}), "274_11": {"scale": 16, "blur": .6, "form": 1.0}, "264_12": {"blur": 2.0}, "262_2": {"blur": 3.0, "form": .6}}[page]
    return carved(page, FLOOR if page == "262_2" else RUST if page == "264_12" else BONE if page == "274_11" else STONE, LAYERS[page], **how)


def sign():
    """N'Gasta's sign burning red on green stone, white fire running along its strokes."""
    pixels = source_pixels(source_image("265_16"))
    shape = tuple(8 * side for side in pixels.shape[:2])
    white = pixels.min(-1) > .45
    red = np.where(white, 1.0, np.clip(3.2 * (pixels[..., 0] - 1.6 * pixels[..., 1]), 0, 1))
    burning, veins = (enlarge(gaussian_filter(layer, much), shape) for layer, much in ((red, .9), (white.astype(float), .7)))
    ragged = .16 * noise(shape, (24, 24), 4, 5)
    edge, vein = np.clip((burning + ragged - .3) / .3, 0, 1), np.clip((veins + ragged - .3) / .2, 0, 1)
    tone, relief = cut(STONE, shape, 2, tiling=True)
    hot = np.clip(.95 * burning ** 2 + .32 * noise(shape, (18, 18), 5, 9), 0, 1)[..., None]
    fire = (np.array((.26, .02, .015)) * (1 - hot) + np.array((.86, .1, .05)) * hot) * tone ** .6
    color = np.array((.21, .29, .23)) * tone * (1 - edge)[..., None] + fire * edge[..., None]
    color = color * (1 - vein)[..., None] + np.array((1.0, .9, .82)) * vein[..., None]
    halo = np.clip(enlarge(gaussian_filter(red, 4.0), shape), 0, 1)[..., None] * np.array((.35, .02, .01)) * (1 - edge)[..., None]
    relief = relief - 6 * edge
    light = color * edge[..., None] * (1 - vein)[..., None] + vein[..., None] * np.array((1.0, .8, .7)) + halo
    return Skin(np.clip(aged(color, relief, 2) * (1 - edge)[..., None] + color * edge[..., None] + halo, 0, 1), relief, np.full(shape, STONE.gloss, np.float32), light)


def pool(page):
    """A pool of worked magic: the page's bubbles afloat."""
    pixels = source_pixels(source_image(page))
    shape = tuple(8 * side for side in pixels.shape[:2])
    color = np.dstack([enlarge(layer, shape) for layer in np.moveaxis(smooth_colors(pixels, 1.1), -1, 0)])
    tone, relief = cut(LIQUID, shape, 2, tiling=True)
    light = color.mean(-1)
    relief = relief + 5 * np.tanh((light - light.mean()) / light.std())
    return Skin(aged(1.1 * color * tone, relief, 2), relief, np.full(shape, LIQUID.gloss, np.float32))


SKINS = {**{page: partial(borrowed, TOWER, page) for page in ("262_4", "266_7", "260_3")}, **{page: partial(borrowed, ISLE, page) for page in ("266_1", "266_2", "266_3", "270_1")},
         **{page: partial(drawn, page) for page in ("56_0", "56_1", "56_2", "262_3", "264_12", "262_2", "274_11")}, "271_1": partial(surface, "271_1", STONE, blur=3.0, form=.6),
         "265_16": sign, "272_3": partial(pool, "272_3"), "265_19": partial(surface, "265_19", STONE, 8, 1.2, form=1.6), "261_2": partial(surface, "261_2", STONE, 8, 2.0, form=1.0),
         "264_13": partial(surface, "264_13", STONE, 8, 1.6, form=1.2), "beam": partial(material, OAK, (150, 112, 62), 2), "rim": partial(material, OAK, (96, 44, 24), 3), "rope": rigging.SKINS["rope"], "coal": partial(material, LIQUID, (190, 44, 20), 4),
         "void": partial(material, STONE, (3, 3, 3), 1)}
