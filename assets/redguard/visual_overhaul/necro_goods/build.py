"""Build N'Gasta's furnishings: the stone eye and its stand, the antler podiums, the inlaid counter, the marble table and the marble benches."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import settled
from joinery import Joiner, loft, material
from parts import lathe, resampled, sweep
from relief import Layer, box, carved, emboss, every, less, oval, polygon, rim
from remodel import Family, Look, Model, run
from scans import Stuff, surface
from setpiece import add_faces
from skins import noise, step

STONE = Stuff("Rock030", relief=2.0, contrast=1.0, gloss=.18, hue=.25)
MARBLE = Stuff("Granite001A", relief=.7, contrast=.7, gloss=.5, hue=.2)
WOOD = Stuff("Wood067", relief=1.4, contrast=1.0, gloss=.3, hue=.15, turn=90.0)
BONE = Stuff("Concrete034", .6, relief=1.0, contrast=.9, gloss=.4, hue=.25)
#: The gold antler's tines on one side, as (x, z, radius) lines, and the bone one's as (out, z, radius).
GOLD_TINES = (((0, -33, 2.4), (-11, -28.5, 2.6), (-21, -20, 2.7), (-30, -5, 2.6), (-36, 9, 2.4), (-37.2, 18, 2.0), (-33.5, 27.5, 1.4), (-27, 35.5, .3)),
              ((-29, -7, 2.0), (-24.5, -2.5, 1.9), (-20, 4, 1.4), (-16, 12.5, .3)),
              ((-19, -21, 2.0), (-12, -20, 2.2), (-9.4, -13, 2.0), (-11, -7, 1.5), (-16, -4.4, .9), (-19.4, -6.4, .3)))
BONE_TINES = (((3, -21, 3.4), (11, -17.5, 3.4), (19, -10.5, 3.3), (24, -3, 3.1), (28.5, 5, 2.6), (30, 12, 2.2), (26, 19, 2.0), (21.5, 25, 1.4), (19, 28, .3)),
              ((23, -4, 2.2), (17, 0, 2.2), (15, 5, 1.6), (18, 8.5, .9), (20, 8, .3)), ((28, 4, 2.0), (31.5, 0, 1.5), (33.5, -5, .3)),
              ((26.5, 18, 1.6), (23.5, 15.5, 1.1), (21.5, 12, .3)))


def tine(model, skin, line, place, seed=0):
    """One rounded, slightly ridged antler tine along `line`, its last column the radius; `place` sets its points in the world."""
    fine = resampled(np.asarray(line, float), 4 * len(line))
    turn = np.linspace(0, 2 * np.pi, 11)
    ridged = np.column_stack([np.cos(turn), np.sin(turn)]) * (1 + .09 * np.cos(3 * turn + seed))[:, None]
    knobs = 1 + .07 * np.sin(np.arange(len(fine)) * 1.9 + seed)
    model.add(skin, sweep(place(fine[:, 0], fine[:, 1]), np.maximum(fine[:, 2], .1) * knobs, ridged, (1.0, 26.0)))


def gold_podium(shell):
    """The gold podium: two antlers about a ringed marble staff on a six-lobed foot, a cup and a curled rest on top."""
    model, axis = Joiner(seed=1), np.array((-.6, 1.0, 0))
    foot = ((-47, .02), (-47, 12.4), (-46, 12.8), (-45, 11.4), (-43.6, 7.4), (-41.6, 5), (-40, 4.2), (-39.2, 4.6), (-38.4, 3.6))
    model.add("gold", lathe(axis, (0, 0, 1), foot, 18, (2.0, 40.0)))
    model.add("green", lathe(axis, (0, 0, 1), ((-39, 2.8), (-6, 2.5), (27.4, 2.8)), 14, (1.0, 40.0)))
    for z in (-34, -31.5, 22, 24.6):
        model.add("gold", lathe(axis, (0, 0, 1), ((z - 1, 2.6), (z - .7, 3.7), (z + .7, 3.7), (z + 1, 2.6)), 14, (1.0, 40.0)))
    for side in (-1, 1):
        for number, line in enumerate(GOLD_TINES):
            tine(model, "gold", line, lambda x, z, side=side: np.column_stack([-side * x + (0 if side < 0 else -.6), np.full(len(x), -1.0), z]), number)
    model.add("gold", lathe(axis, (0, 0, 1), ((26, 2.8), (27, 4.2), (29, 6.2), (32, 7.8), (34, 8.2), (34.6, 7.4), (33.4, 6), (32, .02)), 18, (2.0, 40.0)))
    rest = np.array(((-.8, -5.5, 37.2), (-.8, -1.5, 35.6), (-.8, 3, 35.8), (-.8, 7, 38), (-.8, 9.6, 42), (-.8, 10.4, 46.6)))
    model.add("gold", sweep(resampled(rest, 14), 1.0, np.array(((-5, -.7), (5, -.7), (5.4, 0), (5, .7), (-5, .7), (-5.4, 0), (-5, -.7))), (.6, 40.0), up=(1, 0, 0)))
    for x in (-5.4, 3.8):
        model.add("gold", sweep(resampled(rest + (x + .8, 0, 0), 14), .9, 6, (.2, 40.0)))
    return model


def bone_podium(shell):
    """The bone podium: three antlers set in a faceted foot of dark stone."""
    model, middle = Joiner(seed=2), np.array((-4.7, 4.8))
    add_faces(model, shell.on("267_7").split(5).softened(1, .4, 40), 35, .06)
    for number, turn in enumerate(np.radians((0, -90, 135))):
        way = np.array((np.cos(turn), np.sin(turn)))
        for piece, line in enumerate(BONE_TINES):
            tine(model, "bone", line, lambda out, z, way=way: np.column_stack([middle + out[:, None] * way, z]), 2 * number + piece)
    return model


def rounded(shell, crease=62.0, longest=7.0):
    """A carved stone with its facets rounded out and its edges worn."""
    model, shell = Model(), settled(shell)
    for page in np.unique(shell.page):
        add_faces(model, shell.on(page).rounded(crease, .95, longest, .3).softened(1, .4, 45), 62, .04)
    return model


def dressed(shell):
    """A block of moldings: its edges worn, its faces flat."""
    model, shell = Model(), settled(shell)
    for page in np.unique(shell.page):
        add_faces(model, shell.on(page).split(9).softened(2, .35, 30), 34, .04)
    return model


def counter(shell):
    """The curved counter: bone inlay round each dark panel, under a thick top with worn edges."""
    model, shell = Model(), settled(shell)
    emboss(model, shell, "262_1", LAYERS, 4.0, limit=(5, 3, 2, 1.5))
    for page in ("132_0", "132_1"):
        add_faces(model, shell.on(page).split(24).softened(1, .3, 25), 30, .03)
    return model


def horn_light(shell):
    """The wall light: half a gnarled wooden horn, its lip flaring round a hollow for the flame."""
    model, turn = Joiner(seed=8), np.linspace(-np.pi / 2, np.pi / 2, 15)
    rng = np.random.default_rng(12)
    ribs, loops = rng.uniform(0, 2 * np.pi, 4), []
    outline = ((-66, .4, .4), (-52, 1.6, 2.0), (-34, 3.0, 3.9), (-9, 5, 6), (16, 7.4, 10.2), (40, 10.5, 15.5), (52, 13.6, 20.6), (60, 18.5, 27), (64.6, 24.4, 36), (66, 26, 38.6), (65.4, 23.6, 34.4), (61.5, 14, 19), (58, 2, 3))
    for z, wide, out in outline:
        knurl = 1 + .045 * np.sin(5 * turn + ribs[0] + z / 23) + .03 * np.sin(9 * turn + ribs[1] - z / 31)
        loops.append(np.column_stack([-18 + out * np.cos(turn) * knurl, wide * np.sin(turn) * knurl, np.full(15, z) + .5 * np.sin(4 * turn + ribs[2]) * (abs(z - 64) < 4)]))
    model.add("132_1", loft(np.array(loops), 3, crease=70.0, tile=60.0))
    return model


def inlays():
    """The counter's bone inlay: long bars and corner wedges round the edge, a split boss on each side and small triangles."""
    bars = [polygon((13, 1.5), (40, 1.5), (33, 10.5), (13, 10.5)), polygon((88, 1.5), (115, 1.5), (115, 10.5), (95, 10.5))]
    small = [polygon((36, 11), (42, 2.5), (48, 11)), polygon((80, 11), (86, 2.5), (92, 11))]
    wedge = [polygon((1.5, 1.5), (11.5, 1.5), (11.5, 11.5))]
    boss = [less(within_oval(64, 12, 11.5, 11), box(62.6, -2, 65.4, 30))]
    side = every(*bars, *small, *wedge, *boss)
    turns = (side, lambda x, y: side(x, 128 - y), lambda x, y: side(y, x), lambda x, y: side(y, 128 - x))
    return (Layer(every(*turns), 1.5, BONE, (172, 150, 128), 12.0, 8.0, wear=.5), Layer(rim(box(-1, -1, 129, 129), 13.5), .5, STONE, (34, 46, 62), 5.0))


def within_oval(x0, y0, wide, tall):
    """A pointed boss: an oval whose lower half runs to a tip."""
    tip = polygon((x0 - wide, y0 - 1), (x0 + wide, y0 - 1), (x0, y0 + 1.25 * tall))
    top = oval(x0, y0, wide, .85 * tall)
    return lambda x, y: np.where(y > y0, tip(x, y), top(x, y))


LAYERS = inlays()


def panel():
    """The counter's page: dark wood inside the inlay."""
    return carved("262_1", WOOD, LAYERS, color=(66, 32, 24), blur=4.0)


def eyeball():
    """The eye's page: wet white, with the source's red veins, and a gray-green iris of fine spokes round a dark pupil."""
    skin = surface("274_0", Stuff("Concrete034", .6, relief=.25, contrast=.3, gloss=.85), scale=8, blur=.9)
    size = skin.color.shape[0]
    down, across = (np.mgrid[:size, :size] + .5) / size * 128
    x, y = across - 63, down - 63.5
    out, turn = np.hypot(x, y), np.arctan2(y, x)
    spokes = np.interp(turn, np.linspace(-np.pi, np.pi, 1441), np.random.default_rng(3).normal(size=1441)) * .5 + .8 * noise(out.shape, (12, 12), 4, 5)
    light = np.clip(.62 + .16 * spokes - .30 * np.exp(-((out - 49) / 4) ** 2) + .12 * np.cos(turn + 2.4), 0, 1)[..., None]
    iris = np.array((.12, .20, .16)) * (1 - light) + np.array((.70, .84, .76)) * light
    iris *= 1 - .9 * step(15.5, 12.5, out + .7 * spokes)[..., None]
    cover = step(51, 48.5, out)[..., None]
    skin.color[...] = skin.color * (1 - cover) + iris * cover
    return skin


SKINS = {"gold": partial(material, Stuff("Metal007", .6, relief=1.4, contrast=1.0, gloss=.6), (176, 112, 30), 1, 512), "green": partial(material, MARBLE, (44, 66, 50), 2, 512),
         "bone": partial(material, BONE, (150, 138, 122), 3, 512), "262_1": panel, "274_0": eyeball,
         "132_0": partial(surface, "132_0", Stuff("Wood067", relief=1.4, contrast=1.0, gloss=.35, hue=.15), blur=3.0), "132_1": partial(surface, "132_1", Stuff("Wood067", relief=1.4, contrast=1.0, gloss=.35, hue=.15), blur=3.0),
         "267_7": partial(surface, "267_7", STONE, blur=2.0), **{page: partial(surface, page, STONE, blur=1.6, form=.9) for page in ("266_4", "274_1", "274_2")},
         **{page: partial(surface, page, MARBLE, blur=.9, form=.5) for page in ("264_7", "264_8")}}
LOOKS = {**{page: Look(True, glossiness=26, specular=.45) for page in SKINS}, "gold": Look(True, glossiness=60, specular=1.1, mirror=.5), "274_0": Look(True, glossiness=110, specular=1.0)}
MODELS = {"nclight1": horn_light, "nceye01": rounded, "nceye02": dressed, "ncbench": dressed, "ncpodi01": gold_podium, "ncpodi02": bone_podium, "nctabl01": counter, "nctabl02": partial(rounded, crease=40.0, longest=9.0)}
FAMILY = Family("necro_goods", MODELS, SKINS, LOOKS, reach=25.0, shade=.55, thin=(.5, .9, 1.5, 1.8))

if __name__ == "__main__":
    run(FAMILY, __doc__)
