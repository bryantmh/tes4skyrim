"""Build the last small things: two bone keys, two dwarven water spouts, a lake bed, a railing and three beams of light."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from bones.build import BONE
from building import house
import dwarven_halls.pages as dwarven
from joinery import Joiner, loft, material, patchy
import palace.build as palace
from parts import circle, lathe, resampled, sweep
from played import frames, library, nearest_shares, pulled
from remodel import Family, Look, run
from scans import Stuff, surface
from setpiece import add_faces

SKIN = Stuff("Concrete034", .7, relief=.8, contrast=.7, gloss=.3, hue=.2)
THREAD = Stuff("Fabric030", .6, relief=2.0, contrast=.8, gloss=.1, hue=.2)
STEEL = Stuff("Metal023", relief=.8, contrast=.5, gloss=.7, hue=.2)
LIGHT = Stuff("Concrete034", 2.0, relief=.1, contrast=.12, gloss=.1, hue=.0)
BED = Stuff("Rock030", 1.4, relief=5.0, contrast=.55, gloss=.2, hue=.2)
WATER = Stuff("Concrete034", 1.4, relief=1.2, contrast=.3, gloss=.8, hue=.1)


def tusks(shell):
    """The greater bone key: two curved, tapering bones, bound in black cord where each broke from its raw root."""
    model = Joiner(seed=5, vary=.06)
    for number, way in enumerate((1, -1)):
        path = resampled(np.array(((0, 0, 3.2 * way), (0, .2, 14 * way), (0, 1.2, 31 * way), (0, 4.0, 44 * way), (0, 6.4, 53 * way), (0, 5.2, 58.5 * way))), 22)
        out = np.linspace(0, 1, 22)
        wide = np.interp(out, (0, .06, .14, .5, .9, 1), (1.75, 1.95, 1.75, 1.45, .6, .05)) * (1 + .03 * np.sin(np.arange(22) * 2.3 + number))
        model.add("bone", sweep(path, wide, 12, (1.0, 40.0)))
        model.add("flesh", lathe((0, 0, 3.6 * way), (0, 0, -way), ((-1.6, 1.98), (-.4, 2.0), (.3, 1.7), (.7, .9), (.5, .02)), 12, (1.0, 10.0)))
        for start in (7.4, 12.2):
            turn = np.linspace(0, 6 * np.pi, 49)
            loop = np.column_stack([1.86 * np.cos(turn), .3 + 1.86 * np.sin(turn), way * (start + .34 * turn / np.pi / 2 * 1.6)])
            model.add("cord", sweep(loop, .3, 5, (.5, 8.0)))
    return model


def pin(shell):
    """The lesser bone key: a bone pin stained red, its point shod in steel, its head wound in green thread."""
    model = Joiner(seed=6, vary=.05)
    model.add("red bone", lathe((0, 0, 0), (0, 0, 1), ((-25.5, .52), (-12, .56), (4, .5), (18, .54), (25.5, .5), (27, .7), (30.4, .95), (31.3, .9), (31.4, .02)), 10, (1.0, 24.0)))
    model.add("steel", lathe((0, 0, 0), (0, 0, 1), ((-31.4, .02), (-28.6, .5), (-25.6, .64), (-25, .64), (-24.8, .5)), 10, (1.0, 16.0)))
    turn = np.linspace(0, 16 * np.pi, 97)
    model.add("green", sweep(np.column_stack([.62 * np.cos(turn), .62 * np.sin(turn), 24.2 + turn / (16 * np.pi) * 4.6]), .3, 5, (.5, 8.0)))
    return model


def bed(shell):
    """The lake's rim and bed of gray rock."""
    return house(shell, SKINS, crease=40, deep=12.0, wear=.5)


def tube(model, skin, radius, low, high):
    """A round beam standing on the z axis."""
    model.add(skin, lathe((0, 0, 0), (0, 0, 1), ((low, radius), (high, radius)), 18, (2.0, 200.0)))


def bolts(shell):
    """The dwarven eye's red beam, a bright heart in a clear sheath, and the four sparks it throws along the floor."""
    model = Joiner(seed=8, vary=0.0)
    tube(model, "beam", 7.4, -326, 298)
    tube(model, "heart", 3.0, -326, 298)
    add_faces(model, shell.on("46_2").split(60), 40, .0)
    return model


def shaft(shell):
    """The lighthouse's beam: a cone of light, clearer toward its rim."""
    model, ring = Joiner(seed=9, vary=0.0), circle(20)[:-1]
    for skin, share in (("shaft", 1.0), ("shaft", .6)):
        model.lay(skin, loft, [np.column_stack([np.full(20, x), share * wide * ring[:, 0], share * tall * ring[:, 1]]) for x, wide, tall in ((0, 8, 45), (1024, 16, 61), (2048, 24, 77))], crease=80.0, tile=512)
    return model


def shaft_rig():
    """The lighthouse's beam opening sideways as the source's frames do, each side by its distance from the middle."""
    every = frames("ISLAND", "BEAMA001")
    ends, middle = {"Near": every[0, 0, 0], "Far": every[0, 6, 0]}, every[0, :, 1].mean()
    corners = {f"{end} {side}": np.flatnonzero((every[0, :, 0] == x) & ((every[0, :, 1] - middle) * way > 1))
               for end, x in ends.items() for side, way in (("Right", 1), ("Left", -1))}
    wide = {end: abs(every[0, corners[f"{end} Right"], 1].mean() - middle) for end in ends}

    def share(points):
        """(middle, near right, near left, far right, far left) shares of points."""
        along = np.clip((points[:, 0] - ends["Near"]) / (ends["Far"] - ends["Near"]), 0, 1)
        off = (points[:, 1] - middle) / (wide["Near"] + (wide["Far"] - wide["Near"]) * along)
        sides = [part * np.clip(way * off, 0, 1) for part in (1 - along, along) for way in (1, -1)]
        return np.column_stack([1 - sum(sides), *sides])

    pivots = {name: every[0, spots].mean(0) for name, spots in corners.items()}
    return pulled("ISLAND", "BEAM", {"Middle": (0, 0, 0), **pivots}, share, {name: every[:, spots].mean(1) for name, spots in corners.items()})


def bolts_rig():
    """The eye's beam shooting to the floor and drawn up again, and its sparks thrown outward, as the source's frames do."""
    every, shell = frames("DRINT", "LASRA001"), library().model("DRINT", "LASRA001")
    sparks = [f.vertices for f in shell.faces if (f.bank, f.image) == (46, 2) and not f.solid]
    corners = sorted({v for face in sparks for v in face})
    tris = np.array([(corners.index(face[0]), corners.index(face[k]), corners.index(face[k + 1])) for face in sparks for k in range(1, len(face) - 1)])
    beam = sorted({v for f in shell.faces for v in f.vertices} - set(corners))
    tall = every[0, beam, 2]
    ends = {"Top": every[:, np.array(beam)[tall > tall.max() - 20]].mean(1), "Foot": every[:, np.array(beam)[tall < tall.min() + 20]].mean(1)}

    def share(points):
        """Shares of the beam's ends for what stands round the middle, and of the nearest spark's corners for the rest."""
        up = np.clip((points[:, 2] - ends["Foot"][0, 2]) / (ends["Top"][0, 2] - ends["Foot"][0, 2]), 0, 1)
        held, near = nearest_shares(points, every[0, corners][tris])
        spread = np.zeros((len(points), len(corners)))
        np.add.at(spread, (np.arange(len(points))[:, None], tris[near]), held)
        inside = (np.hypot(points[:, 0], points[:, 1]) < 7.6)[:, None]
        return np.where(inside, np.column_stack([up, 1 - up, 0 * spread]), np.column_stack([0 * up, 0 * up, spread]))

    ways = ends | {f"Spark {i}": every[:, corner] for i, corner in enumerate(corners)}
    return pulled("DRINT", "DR_LASER", {name: way[0] for name, way in ways.items()}, share, ways)


def blast(shell):
    """The bridge's burst: a round column of fire, pale at its top, in a ring of blue and yellow flashes."""
    model = Joiner(seed=10, vary=0.0)
    shell.page = np.where(shell.page == "feffc7", "46_0", shell.page)
    add_faces(model, shell.rounded(50, .85, 24, .12), 60, .0)
    return model


SKINS = {"flesh": partial(material, SKIN, (128, 40, 40), 2, 256), "bone": partial(patchy, BONE, (152, 116, 80), (((184, 150, 112), .25, .6), ((84, 62, 44), .26, .6)), 5, 512, .35, (6, 6), 1.2), "cord": partial(material, THREAD, (30, 26, 20), 3, 256), "green": partial(material, THREAD, (24, 70, 20), 4, 256), "red bone": partial(material, SKIN, (142, 32, 20), 5, 256),
         "steel": partial(material, STEEL, (150, 156, 164), 6, 256),
         "3_0": partial(surface, "3_0", WATER, blur=1.4, form=.7), "3_1": dwarven.SKINS["3_1"], "05058f": partial(material, WATER, (14, 60, 96), 1, 128), "267_5": partial(surface, "267_5", BED, blur=3.0, form=.5),
         "117_8": palace.SKINS["117_8"], "8dabb7": partial(material, STEEL, (66, 26, 20), 2, 64),
         "beam": partial(material, LIGHT, (206, 22, 14), 1, 64), "heart": partial(material, LIGHT, (255, 150, 120), 2, 64), "shaft": partial(material, LIGHT, (228, 220, 120), 3, 64),
         "46_0": partial(surface, "46_0", LIGHT, blur=3.0), "46_1": partial(material, LIGHT, (40, 170, 226), 4, 64), "46_2": partial(material, LIGHT, (250, 206, 90), 5, 64)}
WET, GLOWING = Look(True, glossiness=90, specular=.9), Look(True, glossiness=5, specular=0.0, glow=1.6)
LOOKS = {"bone": Look(True, glossiness=35, specular=.4), "flesh": Look(True, glossiness=60, specular=.7), "red bone": Look(True, glossiness=45, specular=.5), "steel": Look(True, glossiness=60, specular=1.0, mirror=.4),
         **dict.fromkeys(("3_0", "3_1", "05058f"), WET), **dict.fromkeys(("heart", "46_0", "46_1", "46_2"), GLOWING),
         "beam": Look(True, glossiness=5, specular=0.0, glow=1.4, solid=.4), "shaft": Look(True, glossiness=5, specular=0.0, glow=1.0, solid=.16)}
PLAIN = partial(house, skins=SKINS, deep=0.0, wear=.1)
MODELS = {"rgitem80": tusks, "rgitem81": pin, "nclake01": bed, "lasra001": bolts, "beama001": shaft, "efcta001": blast, **dict.fromkeys(("dr_wa01", "dr_wa02", "railing"), PLAIN)}
RIGS = {"beama001": shaft_rig(), "lasra001": bolts_rig()}
FAMILY = Family("oddments", MODELS, SKINS, LOOKS, reach=8.0, shade=.4, rigs=RIGS)

if __name__ == "__main__":
    run(FAMILY, __doc__)
