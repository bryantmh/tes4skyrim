"""Build the catacombs' water puzzle: its chains, the tiled pulley boxes, the four blades, the sun plates and the sluice door."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from joinery import Joiner, loft, material, patchy
from relief import Layer, box, carved, every, less, mirrored, oval, polygon, rim, slab, stroke
from remodel import Family, Look, run
from scans import Stuff, surface

ROCK = Stuff("Rock030", relief=2.0, contrast=.9, gloss=.14, hue=.15)
WOOD = Stuff("Wood062", relief=2.4, contrast=1.7, gloss=.16, hue=.2, turn=90.0)
IRON = Stuff("Metal023", .7, relief=2.0, contrast=.9, gloss=.45, hue=.4)
GLAZE = Stuff("Concrete034", .6, relief=.7, contrast=.7, gloss=.5, hue=.3)
RED, GOLD, SLATE, OCHER = (118, 42, 26), (134, 100, 36), (52, 52, 52), (128, 78, 40)
#: The key pattern of one corner and halves of the two middle ones, as chisel strokes on the plate's page.
CORNER = ((25, 9), (25, 28), (11.8, 28), (11.8, 13.4), (20.8, 13.4), (20.8, 23.6), (16, 23.6), (16, 18))
MIDDLES = (((62.4, 9), (62.4, 20), (56.6, 20), (56.6, 14)), ((62, 236), (46, 236), (46, 243.6), (59, 243.6), (59, 239.8), (50, 239.8)))
#: The door's sunk field inside its rim, and the seams between its boards.
FIELD = polygon((20, 270), (20, 113), (57, 50), (111, 20), (145, 20), (193, 50), (236, 113), (236, 270))
SEAMS = (((39, -5), (47, 261)), ((90, -5), (92, 261)), ((140, -5), (138, 261)), ((186, -5), (186, 261)), ((226, -5), (227, 261)))


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------

def ray(x, y, turn, start, tip, wide):
    """One long thin ray of the sun about (x, y)."""
    way = np.array((np.cos(np.radians(turn)), np.sin(np.radians(turn))))
    side, middle = np.array((-way[1], way[0])), np.array((x, y))
    return polygon(*(middle + way * out + side * across for out, across in ((start, -wide), (tip, -.2), (tip, .2), (start, wide))))


def sun(x, y, size, stuff, high=1.0):
    """The layers of the painted sun with a face: seventeen rays in three colors round a toothed ring and a dark disc."""
    turns, reach = np.arange(17) * 360 / 17 - 90, (1.0, .88, .97, .84, .93)
    rays = [ray(x, y, turn, .34 * size, reach[number % 5] * size, .062 * size) for number, turn in enumerate(turns)]
    teeth = every(*(ray(x, y, turn + 180 / 17, .3 * size, .46 * size, .04 * size) for turn in turns))
    face = every(*(stroke(.035 * size, *((x + a * size, y + b * size) for a, b in line)) for line in (
        ((-.13, -.16), (-.04, -.14)), ((.04, -.14), (.13, -.16)), ((0, -.13), (0, -.02), (.035, -.01)), ((-.08, .06), (0, .075), (.08, .06)))))
    how = {"stuff": stuff, "wear": .5, "fade": .45}
    return (Layer(face, 1.5 * high, color=OCHER, lift=5, dome=3, **how), Layer(oval(x, y, .27 * size), 1.0 * high, color=SLATE, lift=6, dome=6, **how),
            Layer(every(rim(oval(x, y, .37 * size), .1 * size), teeth), 2.2 * high, color=RED, lift=7, dome=4, **how),
            *(Layer(every(*rays[first::3]), 1.6 * high, color=color, lift=7, dome=4, **how) for first, color in enumerate((RED, SLATE, GOLD))))


def key_border():
    """The two lines cut round the plate and the key patterns in its corners and the middles of its ends."""
    corner = stroke(1.7, *CORNER)
    corners = every(corner, mirrored(corner, 64))
    middles = every(*(stroke(1.7, *line) for line in MIDDLES))
    return every(corners, mirrored(corners, 128, 1), middles, mirrored(middles, 64), rim(box(4, 4, 124, 252), 1.7), rim(box(8.6, 8.6, 119.4, 247.4), 1.7))


BORDER = Layer(key_border(), -1.5, ROCK, (74, 40, 24), 8.0)
LAYERS = {"212_1": (BORDER,), "212_3": (*sun(65.5, 126.5, 47, ROCK), BORDER),
          "212_4": (*sun(131, 122, 88, WOOD, 1.2), Layer(less(box(-400, -400, 700, 700), FIELD), 2.2, WOOD, (92, 72, 48), 9.0, 3.0, wear=.5),
                    Layer(every(*(stroke(1.5, *line) for line in SEAMS)), -1.6, WOOD, (30, 22, 14), 9.0))}
HOW = {"212_1": {"blur": 3.0, "form": .5}, "212_3": {"blur": 9.0, "form": .3, "seed": 3}, "212_4": {"color": (84, 66, 44), "scale": 6, "seed": 2}}


def cut_page(stem):
    """The texture of a carved page."""
    return carved(stem, WOOD if stem == "212_4" else ROCK, LAYERS[stem], **HOW[stem])


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------

def plate(shell):
    """A sun plate or the sluice door, carved with this family's pages."""
    return slab(LAYERS, 9.0, (12, 6, 3.4, 3.4), shell)


def chain(shell):
    """The chain that hangs in the channel."""
    model = Joiner(seed=2, vary=.12)
    model.chain("chain", (0, 0, -252), (0, 0, 252), .75, 6.0, 2.3)
    return model


def pulley(shell):
    """The two stone boxes the chain runs into: four mitered stones round a hollow, glazed tiles round its mouth."""
    model = Joiner(seed=3, vary=.12)
    for side in (-1, 1):
        mouth, back = side * 222, side * 254
        near, far = sorted((mouth + side * 1.2, back))
        for axis in (0, 2):
            for way in (-1, 1):
                low, high = np.array((-32.0, near, -32.0)), np.array((32.0, far, 32.0))
                low[axis], high[axis] = sorted((way * 24, way * 32))
                low[2 - axis], high[2 - axis] = (-32, 32) if axis == 2 else (-24, 24)
                model.box("stone", low, high, 2 - axis, bevel=1.2, stations=5, worn=.6, tile=80.0)
                tiles(model, axis, way, mouth, side)
        low, high = sorted((back - side * 3, back))
        model.box("stone", (-24.5, low, -24.5), (24.5, high, 24.5), 0, bevel=.3, tile=80.0)
    model.chain("chain", (0, -252, 10), (0, 252, 10), .75, 6.0, 2.3)
    return model


def tiles(model, axis, way, mouth, side):
    """One side of the glazed tiles round a box's mouth: small brown squares between long pale and blue ones."""
    places = ((-31.5, -24.5, "brown"), (-23.5, -9, "pale"), (-8, -1, "brown"), (0, 14.5, "blue"), (15.5, 23.5, "brown"), (24.5, 31.5, "blue"))
    for start, end, skin in places if axis == 2 else places[1:-1]:
        low, high = np.empty(3), np.empty(3)
        low[axis], high[axis] = sorted((way * 24.5, way * 31.5))
        low[2 - axis], high[2 - axis] = start, end
        low[1], high[1] = sorted((mouth - side * .3, mouth + side * 2))
        model.box(skin, low, high, 2 - axis, bevel=.6, tile=40.0)


def blades(shell):
    """The four curved blades: ground to an edge all round, nicked, rusty and stained."""
    model, x = Joiner(seed=5, vary=.08), np.r_[-176, -172, np.linspace(-160, 140, 22), 150, 160, 169, 175.6]
    low = np.interp(x, (-176, -112, -40, 32, 100, 176), (-412, -411, -403.5, -396.5, -402, -412))
    high = np.minimum(np.interp(x, (-176, -60, 32, 90, 144), (-364, -354.5, -348.5, -353, -364)), np.interp(x, (144, 176), (-364, -411.6)))
    for shift in (0, 256, 512, 760):
        loops = []
        for number, (at, near, far) in enumerate(zip(x, low, high)):
            near, far = near + abs(model.rng.normal(0, .7)), far - abs(model.rng.normal(0, .7))
            inset, thick = min(8.0, .32 * max(far - near, .5)), 3.0 * min(1.0, (far - near) / 18, number / 2 + .05)
            loops.append([(at, y + shift, z) for y, z in ((near, 0), (near + inset, thick), (far - inset, thick), (far, 0), (far - inset, -thick), (near + inset, -thick))])
        model.lay("blade", loft, loops, crease=18.0, tile=110.0)
    return model


SKINS = {**{page: partial(cut_page, page) for page in LAYERS}, "212_2": partial(surface, "212_2", ROCK, scale=16, blur=2.0),
         "211_5": partial(material, WOOD, (74, 56, 36), 4), "stone": partial(material, ROCK, (74, 60, 46), 5), "chain": partial(patchy, IRON, (92, 90, 88), (((84, 52, 32), .25, .6),), 6, 256),
         "blade": partial(patchy, IRON, (46, 47, 48), (((56, 26, 18), .14, .6), ((36, 33, 28), .3, .5)), 7, 1024, .3, (3, 3), .8),
         "pale": partial(material, GLAZE, (152, 156, 130), 8, 256), "blue": partial(material, GLAZE, (30, 50, 70), 9, 256), "brown": partial(material, GLAZE, (84, 66, 48), 10, 256)}
METAL, TILE = Look(True, glossiness=45, specular=.9), Look(True, glossiness=60, specular=.6, mirror=.12)
LOOKS = {**dict.fromkeys(SKINS, Look(True, glossiness=18, specular=.3)), **dict.fromkeys(("chain", "blade"), METAL), **dict.fromkeys(("pale", "blue", "brown"), TILE)}
MODELS = {"ctwtchan": chain, "ct_pully": pulley, "ctwblade": blades, "ct_wtpd1": plate, "ct_wtpd2": plate, "ctwtdoor": plate}
FAMILY = Family("water_puzzle", MODELS, SKINS, LOOKS, reach=24.0, shade=.55, thin=(1.6, 3, 3, 3))

if __name__ == "__main__":
    run(FAMILY, __doc__)
