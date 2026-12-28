"""Build the dwarven works: mine cart, track and loader, catwalk, rails, steps and chain, signs, floor dials, mirror, gear and cannon."""
from dataclasses import replace
from functools import partial
from pathlib import Path
import runpy
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import settled
from joinery import Joiner, material
from observatory import plates
from observatory_engines import pages as engines
from parts import lathe, sweep
from plated import Drawing, carve
from relief import Layer, box, carved, every, oval, polygon, rim, stroke, traced
from remodel import Family, Look, Model, run
from scans import Stuff, surface
from setpiece import add_faces, boxed
from skins import Skin

BRONZE = Stuff("Metal007", .6, relief=1.8, contrast=1.1, gloss=.55, hue=.5)
OLD = Stuff("Metal017", .7, relief=1.6, contrast=.9, gloss=.4, hue=.3)
RUST = Stuff("Rust004", .9, relief=2.4, contrast=1.0, gloss=.25, hue=.3)
STEEL = Stuff("Metal023", .7, relief=1.6, contrast=.9, gloss=.5, hue=.3)
WOOD = Stuff("Wood067", relief=2.0, contrast=1.1, gloss=.2, hue=.2)
GLASS = Stuff("Metal023", relief=.15, contrast=.4, gloss=.95, hue=.1)
PIPES = runpy.run_path(str(SOURCE.parent / "dwarven_pipes/build.py"))
GILT, BROWN, NIGHT = (178, 118, 34), (92, 58, 26), (30, 24, 14)
#: The notice on the Imperial sign, as (line, middle height, letter height) on its page.
NOTICE = (("NO TRESPASSING", 15.5, 11.5), ("THIS SITE HAS BEEN CLAIMED BY", 31, 4.6), ("THE IMPERIAL ARCHAEOLOGICAL SOCIETY", 39.5, 4.6), ("AUTHORIZED", 54.5, 11), ("PERSONNEL", 68, 11), ("ONLY", 80.5, 11),
          ("TRESPASSERS ANSWER TO THE EMPIRE", 94, 3.4))


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------

def plate(height, *shapes, color=GILT, dome=4.0, flat=False):
    """Gilded plates riveted on."""
    return Layer(every(*shapes), height, BRONZE, color, lift=7.0, dome=dome, flat=flat, wear=.4)


def sunk(height, *shapes, color=NIGHT, flat=False):
    """Hollows and engraved lines, dark with grime."""
    return Layer(every(*shapes), -height, OLD, color, lift=7.0, flat=flat, wear=.05)


def octagon(x, y, out, turn=0.0):
    """An eight-sided plate `out` from its middle to its corners."""
    ways = np.radians(np.arange(8) * 45 + turn)
    return polygon(*((x + out * np.cos(way), y + out * np.sin(way)) for way in ways))


TRIANGLE, INNER = polygon((64, -2), (130, 129), (-2, 129)), polygon((64, 16), (118, 121), (10, 121))
SPOKES = tuple(stroke(1.4, (64 + 11 * np.cos(way), 83 + 11 * np.sin(way)), (64 + 22 * np.cos(way), 83 + 22 * np.sin(way))) for way in np.radians((-125, -58, 28, 118)))
WARNING = (plate(2, rim(TRIANGLE, 6.0), color=BROWN), plate(1.4, rim(oval(64, 83, 23.5), 3.0), rim(oval(64, 83, 11.5), 2.4), color=BROWN), plate(1.8, oval(63, 35, 6.4), oval(45, 108, 5.6), oval(83, 108, 5.6), oval(24, 110, 5), oval(105, 110, 5), dome=9.0),
           sunk(1.0, oval(64, 83, 23), color=(110, 60, 24)), sunk(.8, stroke(1.6, (49, 43), (80, 43)), stroke(1.6, (31, 84), (31, 121)), stroke(1.6, (98, 84), (98, 121)), *SPOKES, color=NIGHT), plate(.6, rim(INNER, 2.0)))
HUNT = (Layer(traced("286_3", (98, 54, 22), (196, 122, 28), .27, (6, 19, 179, 108), even=12.0), -.3, OLD, (82, 46, 18), lift=5.0, flat=True, wear=0.0), plate(2.4, box(-9, 11, 192, 18), box(-9, 109, 192, 117), box(194, 11, 201, 117), color=(214, 158, 40)),
        plate(1.6, box(-9, -9, 192, 7), box(-9, 121, 192, 137), color=(170, 108, 36)), sunk(.5, *(stroke(.9, (204, 34 + 6 * i), (208 + 20 * min(i, 10 - i) / 5, 34 + 6 * i)) for i in range(11)), color=BROWN), plate(1.6, rim(polygon((210, 49), (210, 81), (246, 65)), 2.6), oval(222, 65, 5), color=BROWN), sunk(.8, box(-9, 18, 191, 110), color=(236, 146, 40)))
#: The great floor dial: two eight-sided rims, a circle in the slate, the hub, two rune plates and a rune strip.
DIAL = (plate(2.6, rim(octagon(84, 84, 84), 15), color=(150, 92, 30)), plate(1.8, rim(octagon(84, 84, 67), 7), color=(128, 92, 44)), plate(1.4, rim(oval(84, 84, 54), 2.2), rim(oval(100, 72, 30), 1.6), color=BROWN), plate(3, oval(88, 84, 6), rim(oval(88, 84, 11), 2.4), dome=10.0),
        sunk(1.0, stroke(2, (103, 53), (96, 60), (104, 67)), stroke(2, (80, 112), (92, 118), (80, 125)), *(stroke(1.4, (52, 66 + 10 * i), (58, 68 + 10 * i), (53, 72 + 10 * i)) for i in range(4))),
        plate(1.6, box(88, 48, 110, 71), box(75, 106, 97, 129), box(49, 61, 60, 108), color=(176, 126, 60)))


def small_dial(*middle):
    """A small floor dial: its eight-sided rims round what lies in its `middle`."""
    return (*middle, plate(1.8, rim(octagon(32, 32, 32), 5), color=(150, 92, 30)), plate(1.2, rim(octagon(32, 32, 26), 3.4), color=(140, 86, 32)))


def notice():
    """The sign's letters as a shape: how deep each spot of its page lies in one."""
    fine = 16
    page = Image.new("L", (128 * fine, 104 * fine))
    draw = ImageDraw.Draw(page)
    for words, middle, tall in NOTICE:
        draw.text((64 * fine, middle * fine), words, 255, ImageFont.truetype("timesbd.ttf" if tall > 6 else "times.ttf", tall * fine), "mm")
    return np.asarray(page, np.float32) / 255


def sign_page():
    """The notice engraved in a gilded plate, worn and stained."""
    skin, letters = material(BRONZE, (188, 122, 26), 5, 1024), notice()
    rows, cols = letters.shape
    grid = np.ix_(np.arange(rows) % 1024, np.arange(cols) % 1024)
    color = skin.color[grid] * (1 - letters[..., None]) + np.array((44, 28, 12)) / 255 * letters[..., None]
    down, across = np.mgrid[:rows, :cols] / 16.0
    bolts = np.minimum.reduce([np.hypot(across - x, down - y) for x in (4, 124) for y in (4, 98)])
    dome, seat = np.sqrt(np.clip(1 - (bolts / 2.4) ** 2, 0, 1)), np.clip(3.2 - bolts, 0, 1) * (bolts > 2.4)
    stained = color * (1 - .45 * down[..., None] / 104 * (1, 1.1, 1.3)) * (1 - .6 * seat[..., None])
    return Skin(np.clip(stained, 0, 1), skin.height[grid] - 5 * letters + 14 * dome, skin.gloss[grid] * (1 - .5 * letters))


LAYERS = {
    "234_0": (plate(.4, box(17, 18, 47, 51), color=(104, 74, 32)), sunk(1.2, box(11, 11, 53, 57), color=(48, 34, 16))), "234_3": (plate(1.4, box(-9, 6, 265, 57), color=(112, 64, 18)),), "234_1": (), "234_2": (), "244_0": (),
    "286_0": WARNING, "286_3": HUNT, "229_0": DIAL, "229_1": small_dial(plate(1.6, rim(box(17, 16, 47, 47), 4), color=(96, 80, 34)), plate(1.4, box(25, 24, 40, 39), color=(110, 88, 40)), sunk(1, box(20, 19, 44, 44))),
    "229_2": small_dial(sunk(.8, stroke(1.6, (27, 27), (36, 26), (31, 38)), color=(70, 40, 20)), plate(1.6, rim(box(18, 18, 44, 46), 2.4), box(23, 23, 40, 42), color=(178, 124, 56))), "229_3": small_dial(),
    "21_3": tuple(Layer(one.shape, .8 * one.height, one.stuff, one.color, one.lift, one.dome, one.flat, one.wear) for one in runpy.run_path(str(SOURCE.parent / "dwarven_ruins/pages.py"))["LAYERS"]["21_3"]),
    "235_4": (Layer(rim(polygon((70, 2), (108, 12), (130, 34), (141, 72), (138, 104), (120, 136), (88, 166), (72, 174), (52, 160), (18, 124), (3, 88), (10, 48), (30, 18)), 9), 3.0, Stuff("Rock030", .5, relief=2.0, gloss=.2), (74, 74, 78), lift=9.0, dome=6.0),)}
DRAWING = Drawing(LAYERS | {page: () for page in ("376_26", "376_0", "176_0", "33_4", "20_1")}, {page: PIPES["FITTINGS"][page] for page in ("34_0", "34_1")} | {page: plates.FITTINGS[page] for page in ("21_1", "20_4")} | {"234_4": PIPES["FITTINGS"]["234_4"]})
GROUND = {"234_0": (OLD, (84, 54, 24)), "234_3": (OLD, (58, 40, 16)), "286_0": (BRONZE, (186, 120, 34)), "286_3": (BRONZE, (188, 118, 30)), "229_0": (OLD, (84, 78, 66)), "229_1": (OLD, (70, 68, 62)), "229_2": (OLD, (66, 52, 44)), "229_3": (OLD, (70, 56, 46)),
          "21_3": (BRONZE, (176, 104, 24)), "235_4": (GLASS, (12, 20, 26))}


def drawn(page):
    """A page of plates over its own ground."""
    stuff, color = GROUND[page]
    return carved(page, stuff, LAYERS[page], color, scale=8 if page in ("234_3", "286_3", "229_0", "235_4") else 12, tiling=page in ("234_0", "234_3"))


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------

def works(shell, fineness=5.0, high=1.0):
    """A machine or a dial: every page cut to its drawing, `high` times as deep; colors no face of it needs are dropped."""
    shell = settled(boxed(shell, ("4848ff",), "234_2"))
    drawing = replace(DRAWING, layers={page: tuple(replace(layer, height=high * layer.height) for layer in layers) for page, layers in DRAWING.layers.items()})
    model = Model()
    carve(model, shell, drawing, fineness, tuple(fineness * share for share in (1.0, .5, .32, .3)))
    return model


def cart(shell):
    """The mine cart: a box of rusty plate with worn edges, on axles and dished iron wheels."""
    model, body = Joiner(seed=4, vary=.08), shell.on("176_0")
    add_faces(model, body.split(18).softened(1, .2, 40), 40, .08)
    for x in (-48, 48):
        model.add("33_4", lathe((x, 44.5, -66), (0, 0, 1), ((0, 0.01), (0, 4.6), (136, 4.6), (136, .01)), 14, (1.0, 40.0)))
        for z, way in ((-64, 1), (68, -1)):
            wheel = ((0, .01), (-1.6, 3), (-1.4, 6), (.8, 8), (1.6, 18), (0, 21), (0, 27.5), (8, 27.5), (8, 29.5), (10.5, 29.5), (10.5, 21), (8, 18), (8, .01))
            model.add("wheel", lathe((x, 44.5, z), (0, 0, way), wheel, 28, (2.0, 40.0)))
            for turn in np.radians(np.arange(6) * 60):
                model.rivets("33_4", [(x + 13 * np.cos(turn), 44.5 + 13 * np.sin(turn), z + 1.2 * way)], (0, 0, -way), 1.7)
    return model


def track(shell):
    """A length of track: rusted rails, their edges worn, on old ties."""
    model = Model()
    for part in shell.pieces():
        add_faces(model, part.split(20).softened(1, .2, 40), 40, .1)
    return model


def chain(shell):
    """Four square links of bronze, each turned across the last."""
    model = Joiner(seed=7, vary=.08)
    for number, top in enumerate((-94, -64, -30, 0)):
        low, high = top - 32 + 4, top - 4
        side = np.array((8.0, 0, 0)) if number % 2 == 0 else np.array((0, 8.0, 0))
        square = [(-1, low), (-1, high), (1, high), (1, low)]
        path = []
        for (a, z), (b, y) in zip(square, square[1:] + square[:1]):
            path += [side * (a + (b - a) * share) + (0, 0, z + (y - z) * share) for share in (.07, .5, .93)]
        path = np.array([*path, path[0]])
        model.add("234_2", sweep(path, 1.0, np.array(((-3.6, -2.6), (-2.6, -3.6), (2.6, -3.6), (3.6, -2.6), (3.6, 2.6), (2.6, 3.6), (-2.6, 3.6), (-3.6, 2.6), (-3.6, -2.6))), (1.0, 50.0), tuple(np.cross(side, (0, 0, 1)) / 8)), 1 + .1 * (number % 2))
    return model


SKINS = {**{page: partial(drawn, page) for page in GROUND}, "376_0": sign_page, "376_26": partial(material, BRONZE, (188, 122, 26), 5, 256), "234_1": partial(material, OLD, (84, 56, 22), 6, 512), "234_2": partial(material, OLD, (88, 54, 22), 7, 512),
         "244_0": engines.SKINS["244_0"], "176_0": partial(surface, "176_0", RUST, blur=2.0, form=.6), "wheel": partial(material, RUST, (62, 38, 34), 8, 512), "33_4": partial(material, STEEL, (84, 82, 80), 9, 256),
         "33_0": partial(material, WOOD, (66, 34, 30), 10, 512), "33_1": partial(material, WOOD, (60, 46, 36), 11, 512), "21_1": plates.SKINS["21_1"], **{page: PIPES["SKINS"][page] for page in ("34_0", "34_1", "234_4")},
         "20_1": plates.SKINS["20_1"], "20_4": plates.SKINS["20_4"]}
METAL, DULL = Look(True, glossiness=50, specular=.85, mirror=.35), Look(True, glossiness=16, specular=.3)
LOOKS = {**dict.fromkeys(SKINS, METAL), **dict.fromkeys(("176_0", "33_0", "33_1", "wheel"), DULL), "33_4": Look(True, glossiness=40, specular=.7), "235_4": Look(True, glossiness=120, specular=1.2, mirror=.5), "376_0": Look(True, glossiness=40, specular=.5, mirror=.15)}
MODELS = {"dr_cart": cart, **dict.fromkeys(("dr_trak1", "dr_trak2", "dr_trak3"), track), "dr_chn01": chain, **dict.fromkeys(("dr_load1", "dr_load2", "dr_load3"), works),
          "dr_catw1": partial(works, fineness=16.0), **dict.fromkeys(("dr_rail1", "dr_rail2"), partial(works, fineness=8.0)), "dr_sign": partial(works, fineness=1.0), "dr_sign2": partial(works, fineness=3.0),
          "dr_sign3": partial(works, fineness=5.0), **dict.fromkeys(("dr_flr1", "dr_flr3"), partial(works, fineness=7.0)), "dr_flr4": partial(works, fineness=4.0), "dr_flr5": partial(works, fineness=4.0), "dr_mask2": partial(works, fineness=7.0),
          "dr_exgr1": partial(works, fineness=3.0, high=.5), "dr_exma": partial(works, fineness=8.0)}
FAMILY = Family("dwarven_works", MODELS, SKINS, LOOKS, reach=22.0, shade=.6, thin=(1.4, 1.6, 1.6, 1.8))

if __name__ == "__main__":
    run(FAMILY, __doc__)
