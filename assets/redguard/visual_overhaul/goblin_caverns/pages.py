"""The goblin caverns' own pages: mossy and bare rock, gravel, slime, the giant skull, and the queen's tiled hall."""
from functools import partial

import numpy as np

from joinery import material, patchy
from overhaul_build import source_image
from relief import Layer, box, carved, every, less, oval, polygon, stroke
from scans import Stuff, aged, cut, smooth_colors, surface
from skins import Skin, enlarge, source_pixels

ROCK = Stuff("Rock030", relief=4.2, contrast=1.25, gloss=.12, hue=.1)
MOSS = Stuff("Ground048", .8, relief=4.2, contrast=1.35, gloss=.12, hue=.15)
GRAVEL = Stuff("Gravel023", .5, relief=4.5, contrast=1.3, gloss=.12, hue=.1)
BONE = Stuff("Concrete034", relief=1.6, contrast=.9, gloss=.25, hue=.15)
TILE = Stuff("Granite001A", relief=1.0, contrast=.6, gloss=.35, hue=.05)
CLAY = Stuff("Granite001A", relief=1.2, contrast=.6, gloss=.08, hue=.05)
SLIME = Stuff("Marble012", relief=.5, contrast=.3, gloss=.5, hue=.0)
BARK = Stuff("Wood067", .7, relief=3.0, contrast=1.3, gloss=.12, hue=.2)
RUST = Stuff("Rust004", .9, relief=2.4, contrast=1.0, gloss=.25, hue=.3)
IRON = Stuff("Metal023", .7, relief=1.6, contrast=.8, gloss=.4, hue=.3)
#: Each cave page: its scan, how far the source's own grain is blurred, and how much of its form is kept.
CAVE = {"164_1": (ROCK, 2.0, 1.0), "164_0": (ROCK, 1.5, 1.0), "166_0": (MOSS, 1.4, .8), "161_1": (MOSS, 2.0, .9), "160_0": (MOSS, 1.5, 1.0), "160_1": (MOSS, 1.5, 1.0), "160_2": (MOSS, 1.5, 1.0),
        "160_3": (ROCK, 2.0, 1.4), "160_4": (ROCK, 2.0, 1.4), "160_5": (ROCK, 2.0, 1.4), "163_0": (MOSS, 2.0, .8), "169_0": (MOSS, 2.0, .8), "171_0": (ROCK, 2.0, 1.0), "172_0": (ROCK, 1.4, 1.3), "172_1": (ROCK, 1.4, 1.5), "174_4": (ROCK, 2.0, 1.2)}
#: The pages torn into crags, those walked on, and the liquid.
CRAGS, GROUND, LIQUID = (*(page for page in CAVE if page != "169_0"), "178_0"), "162_0", "165_0"
#: The seams of the queen's tiles: a diamond, the lines that run off its corners, and the ties between them.
SEAMS = every(*(stroke(1.7, *line) for line in (
    ((23, 64), (65, 22), (105, 64), (65, 105), (23, 64)), ((-9, 64), (23, 64)), ((105, 64), (137, 64)), ((65, -9), (65, 22)), ((65, 105), (65, 137)),
    ((43, 43), (23, 22)), ((85, 43), (106, 22)), ((43, 85), (23, 106)), ((85, 85), (106, 106)), ((-9, 53), (23, 22), (53, -9)), ((76, -9), (106, 22), (137, 53)), ((-9, 75), (23, 106), (53, 137)), ((76, 137), (106, 106), (137, 75)))))
#: The round bosses set in the queen's bordered floor: across, down, half their width.
BOSSES = ((64, 63, 6.5), (19, 44, 6), (108, 44, 6.5), (19, 81, 6.5), (113, 81, 7), (47, 19, 4.5), (81, 19, 4.5), (47, 110, 4.5), (83, 110, 5))
SOCKETS = (polygon((13, 29), (36, 27), (48, 34), (50, 45), (44, 50), (16, 50), (11, 40)), polygon((83, 31), (113, 28), (117, 36), (115, 47), (108, 51), (82, 50), (78, 41)))
NOSE = polygon((60, 70), (69, 71), (77, 88), (76, 100), (66, 109), (52, 103), (48, 88))
CHEEKS = (polygon((-9, 76), (12, 76), (20, 92), (28, 115), (28, 140), (-9, 140)), polygon((137, 78), (112, 80), (101, 94), (99, 115), (99, 140), (137, 140)))
#: The skull's upper teeth: left and right edge on their page.
TEETH = ((1, 12), (13.5, 22.5), (24, 34), (36, 45.5), (47, 57), (58.5, 68), (69.5, 78.5), (80, 89), (90.5, 100), (101.5, 110), (111.5, 119.5), (121, 129))
LAYERS = {"178_1": (Layer(SEAMS, -1.6, TILE, None, wear=0),), "178_3": (Layer(SEAMS, -1.6, TILE, None, wear=0),),
          "178_2": (Layer(every(*(less(oval(x, y, r), oval(x, y, r - 1.8)) for x, y, r in BOSSES)), 1.2, TILE, None, dome=1.0), Layer(SEAMS, -1.6, TILE, None, wear=0)),
          "13_1": (Layer(every(*(box(a, 41 + 3 * (n % 3), b, 80, 5) for n, (a, b) in enumerate(TEETH))), 8.0, BONE, (170, 156, 116), 7.0, 7.0, wear=.2),),
          "13_2": (),
          "13_0": (Layer(every(*SOCKETS), -70.0, BONE, (6, 5, 5), wear=0), Layer(NOSE, -50.0, BONE, (8, 7, 7), wear=0), Layer(every(*CHEEKS), -34.0, BONE, None, wear=0))}


def cave(page):
    """A page of rock or moss, colored as the source paints it over the scan."""
    stuff, blur, form = CAVE[page]
    return surface(f"redcave/{page}", stuff, 8 if page != "172_1" else 12, blur, form=form, seed=len(page))


def skull(page):
    """A page of the giant skull: old bone, dark in its sunken hollows, its teeth pale."""
    return carved(f"redcave/{page}", BONE, LAYERS.get(page, ()), scale=10, blur=2.2, form=.5, bright=1.1)


def tiles(page):
    """The queen's tiles, their pale seams a little sunk."""
    return surface(f"redcave/{page}", TILE, 8, 1.2, form=.3)


def slime():
    """The green slime: the page's bright streaks drifting on it."""
    pixels = source_pixels(source_image("redcave/165_0"))
    shape = tuple(8 * side for side in pixels.shape[:2])
    color = np.dstack([enlarge(layer, shape) for layer in np.moveaxis(smooth_colors(pixels, 1.0), -1, 0)])
    tone, relief = cut(SLIME, shape, 2, tiling=True)
    relief = relief + 5 * np.tanh((color[..., 1] - color[..., 1].mean()) / color[..., 1].std())
    bright = np.clip((color[..., 1:2] - .18) / .5, 0, 1)
    return Skin(aged(1.25 * color * tone, relief, 2), relief, np.full(shape, SLIME.gloss, np.float32), color * bright)


SKINS = {**{page: partial(cave, page) for page in CAVE}, **{page: partial(skull, page) for page in ("13_0", "13_1", "13_2")}, **{page: partial(tiles, page) for page in ("178_1", "178_2")}, "178_3": partial(surface, "redcave/178_3", CLAY, 8, 1.2, form=.3), "178_4": partial(surface, "redcave/178_4", CLAY, 32, 1.0),
         "178_0": partial(surface, "redcave/178_0", ROCK, blur=3.0, form=.8), "162_0": partial(surface, "redcave/162_0", GRAVEL, blur=1.6, form=1.0), "165_0": slime, "176_0": partial(surface, "redcave/176_0", RUST, blur=2.0, form=.6),
         "stone": partial(patchy, ROCK, (70, 60, 48), (((38, 34, 26), .3, .7), ((60, 66, 34), .2, .6)), 5, 512), "void": partial(material, ROCK, (3, 3, 3), 1),
         "root": partial(patchy, BARK, (108, 80, 50), (((58, 40, 24), .3, .7),), 9, 512), "spike": partial(patchy, IRON, (74, 14, 10), (((34, 14, 10), .35, .7), ((92, 40, 22), .15, .6)), 3, 256)}
