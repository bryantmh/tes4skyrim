"""Build the keys: Rusty Key, Gold Key, the three-lobed silver key, the key to Iszara's Lodge, and the Bone Key.

Each stands on its bow with its bit toward -x, as the world places it; its form is the inventory's.
"""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from joinery import Joiner, box, loft, material, shaped, turned_over
from parts import beam, lathe, resampled, sheet, sweep
from remodel import Family, Look, run
from skins import Skin, noise, step
from trinkets.pages import SILVER
from weapons.pages import cast_gold, pitted

CUBES = "textures" + chr(92) + "cubemaps" + chr(92)
UP = np.array((0, 0, 1.0))
#: One side of the Gold Key's bow, as (distance from the shank, across), from the shank round to its crown point.
STAR = ((0, 0), (.15, .75), (.45, 1.25), (.25, 2.0), (.55, 3.2), (1.35, 3.75), (2.05, 3.05), (2.75, 3.3), (3.4, 3.0), (4.75, 3.7), (4.1, 1.75), (4.3, .8), (5.45, 0))


def shank(model, skin, middle, outline, sides=14, tile=(.5, 9.0)):
    """The turned shaft of a key upright through `middle` (x, y), from (height, radius) steps."""
    model.add(skin, lathe((*middle, 0), UP, outline, sides, tile))


def ring(model, skin, middle, wide, tall, strap, count=40):
    """An oval bow `wide` and `tall`, bent from a strap of half sizes `strap`."""
    turn = np.linspace(0, 2 * np.pi, count + 1)
    path = np.array(middle) + np.column_stack([wide * np.sin(turn), np.zeros(count + 1), -tall * np.cos(turn)])
    model.add(skin, sweep(path, 1.0, beam(*strap, .5), (.35, 9.0), (0, 1, 0)))


def block(model, skin, x, z, middle, half, bevel=.12):
    """A filed block of a bit between `x` and `z`, `half` thick each way about y = `middle`."""
    model.add(skin, box((x[0], middle - half, z[0]), (x[1], middle + half, z[1]), 0, bevel=bevel, worn=.02, tile=9.0, seed=len(model.rows.get(skin, ()))))


def slab(model, skin, corners, middle, half):
    """A filed plate of a bit cut to flat (x, z) `corners`."""
    model.add(skin, shaped(corners, middle - half, middle + half, 1, bevel=.10, crease=30.0))


def rusty(source):
    """A heavy iron key long out of use: an oval bow, a double collar, and four prongs on its bit."""
    model, y = Joiner(seed=1), -.35
    ring(model, "rust", (.1, y, 2.55), 3.65, 2.35, (.72, .50))
    shank(model, "rust", (.1, y), ((4.55, .5), (4.9, .78), (6.2, .78), (6.25, .98), (6.75, 1.0), (6.8, .84), (7.3, .84), (7.35, .98), (7.7, .96), (7.8, .72), (14.8, .66), (15.0, .80), (18.0, .80), (18.2, .66), (20.4, .62), (20.8, .42), (20.8, .02)))
    block(model, "rust", (-2.1, -.3), (14.9, 17.5), y, .38)
    block(model, "rust", (-3.6, -1.7), (13.7, 18.6), y, .42)
    for low, high, reach in ((13.7, 14.55, -5.0), (15.05, 15.8, -4.8), (16.4, 17.15, -4.75), (17.7, 18.6, -5.0)):
        block(model, "rust", (reach, -3.4), (low, high), y, .38)
    return model


def golden(source):
    """The Gold Key: a pointed star of a bow, two knops, a tapering shank, and a bit cut into two combs back to back."""
    model, y = Joiner(seed=2), -.35
    half = np.array(STAR)
    outline = np.vstack([half, half[-2:0:-1] * (1, -1), half[:1]])
    for start, end in zip(outline, outline[1:]):
        line = [(b, y, 5.35 - a) for a, b in (start, (start + end) / 2, end)]
        model.add("gold", sweep(np.array(line), (.44, .37, .44), beam(1, .95, .9), (.3, 6.0), (0, 1, 0)))
    for a, b in outline[:-1]:
        model.add("gold", lathe((b, y, 5.35 - a), (0, 1, 0), ((-.42, .02), (-.30, .33), (0, .44), (.30, .33), (.42, .02)), 8, (.3, 6.0)))
    shank(model, "gold", (0, y), ((5.2, .30), (5.5, .52), (5.8, .55), (6.45, 1.12), (6.6, 1.12), (7.2, .50), (7.5, .50), (8.1, 1.02), (8.25, 1.02), (8.8, .56), (9.3, .72), (9.6, .66), (16.0, .46), (16.1, .72), (16.6, .78), (17.1, .72), (17.2, .44), (20.5, .28), (20.8, .02)))
    slab(model, "gold", ((-.4, 16.25), (-.4, 16.95), (-1.6, 17.0), (-5.0, 17.2), (-5.0, 16.0), (-1.6, 16.2)), y, .32)
    block(model, "gold", (-2.15, -1.55), (14.65, 18.55), y, .34, .08)
    for side in (-1, 1):
        for low, high, start, end in ((.8, 1.15, -5.0, -1.8), (.8, 1.95, -3.35, -2.8), (.8, 1.95, -4.35, -3.8), (.8, 1.95, -5.0, -4.7)):
            block(model, "gold", (start, end), sorted((16.6 + side * low, 16.6 + side * high)), y, .30, .07)
        block(model, "gold", (-2.6, -2.0), sorted((16.6 + side * 1.5, 16.6 + side * 1.95)), y, .30, .07)
    return model


def pierced(model, skin, outer, inner, steps, tile=9.0):
    """A plate between two closed outlines of as many (x, y, z) places: `steps` are (share of the way in, height along y)."""
    loops = np.array([outer * (1 - share) + inner * share + np.array((0, high, 0)) for share, high in (*steps, steps[0])])
    middle = outer.mean(0)
    for low, high, (share, _), (after, _) in zip(loops, loops[1:], steps, (*steps[1:], steps[0])):
        strip = np.array([low, high])
        rows = sheet(strip, strip[..., [0, 2]] / tile)
        if share == after:
            way = (rows[:, :3] - middle) * (1 if share == 0 else -1)
        else:
            way = np.broadcast_to((0, np.sign(strip[..., 1].mean() - middle[1]), 0), (len(rows), 3))
        model.add(skin, rows if (rows[:, 3:6] * way).sum() > 0 else turned_over(rows))


def lobed(source):
    """The three-lobed silver key: a pierced trefoil with a line cut round its face, a slender shank, a bit of three prongs."""
    model, y, turn = Joiner(seed=3), -.2, np.linspace(0, 2 * np.pi, 61)
    out = 2.05 + .95 * np.abs(np.cos(1.5 * (turn + np.pi / 2))) ** .7
    middle = np.array((0, y, 2.75))
    outer = middle + np.column_stack([out * np.cos(turn), np.zeros(61), out * np.sin(turn)])
    hole = middle + np.column_stack([.62 * np.cos(turn), np.zeros(61), .62 * np.sin(turn)])
    face = [(0, .34), (.05, .46), (.17, .46), (.20, .38), (.25, .38), (.28, .46), (.94, .46), (1, .38)]
    pierced(model, "silver", outer, hole, [(0, -.34), *face, (1, -.38), *[(share, -high) for share, high in face[-2:0:-1]]])
    shank(model, "silver", (0, y), ((4.7, .42), (5.3, .46), (5.4, .66), (5.75, .70), (6.1, .66), (6.2, .47), (18.4, .44), (19.0, .46), (19.4, .02)))
    block(model, "silver", (-1.6, -.2), (14.6, 16.1), y, .26, .07)
    block(model, "silver", (-2.35, -1.3), (13.4, 17.3), y, .30, .07)
    for low, high in ((13.4, 14.3), (14.95, 15.75), (16.4, 17.3)):
        block(model, "silver", (-3.4, -2.2), (low, high), y, .27, .07)
    return model


def lodge(source):
    """The key to Iszara's Lodge: a plain round steel bow, a straight shank, and a bit flaring to two feet."""
    model, y = Joiner(seed=4), -.2
    ring(model, "steel", (-.05, y, 2.6), 2.15, 2.15, (.52, .40))
    shank(model, "steel", (0, y), ((4.6, .40), (5.1, .56), (5.5, .58), (5.6, .50), (19.9, .48), (20.8, .02)))
    slab(model, "steel", ((-.3, 15.2), (-.3, 16.9), (-1.9, 16.9), (-1.9, 15.2)), y, .28)
    for side in (-1, 1):
        for corners in (((-1.6, -.4), (-1.6, 1.25), (-3.05, 2.0), (-3.05, -.4)), ((-2.6, .72), (-2.6, 1.77), (-4.1, 2.55), (-4.1, .72))):
            slab(model, "steel", [(x, 16.05 + side * z) for x, z in corners[::side]], y, .30)
    return model


#: The Bone Key's rounds, knuckles first: height, middle (x, y), half width and depth, and how deep the knuckle's cleft is.
SHIN = ((-25.5, -.2, -.4, .4, .3, 0), (-25.2, -.2, -.5, 2.2, 1.5, .25), (-24.2, -.2, -.6, 3.1, 2.1, .34), (-22.8, -.1, -.6, 3.1, 2.1, .28), (-21.4, .1, -.3, 2.4, 1.8, .12),
        (-19.6, .2, .0, 1.75, 1.5, 0), (-15.5, .25, .15, 1.4, 1.3, 0), (-12.0, .3, .1, 1.45, 1.3, 0), (-10.2, .3, -.1, 1.75, 1.4, 0), (-9.0, .9, -.3, 1.6, 1.4, 0),
        (-6.5, 1.35, -.5, 1.35, 1.35, 0), (-4.2, 1.6, -.6, 1.5, 1.3, 0), (-3.1, 1.6, -.6, 1.3, 1.1, 0), (-2.8, 1.6, -.6, .5, .4, 0))


def bone(source):
    """The Bone Key: a shin bone with its knuckled end for a bow, the other end cut to three prongs."""
    model, turn = Joiner(seed=5), np.linspace(0, 2 * np.pi, 21)[:-1]
    across, deep = np.cos(turn), np.sin(turn)
    cleft = np.exp(-(across / .3) ** 2)
    loops = [np.column_stack([x + a * across, y + b * deep * (1 - pinch * cleft), np.full(20, z)]) for z, x, y, a, b, pinch in SHIN]
    model.add("bone", loft(np.array(loops), 1, crease=70.0, tile=16.0))
    share, turn = np.linspace(0, 1, 7), np.linspace(0, 2 * np.pi, 13)[:-1]
    square = [np.sign(side) * np.abs(side) ** .35 for side in (np.sin(turn), np.cos(turn))]
    for z, tall, reach, seed in ((-9.3, .95, -2.5, 2), (-6.65, .95, -3.3, 3), (-4.0, 1.1, -3.9, 4)):
        places = resampled(((1.0, -.4, z), (-1.0, -.55, z - .1), (reach + .3, -.7, z + .1), (reach, -.7, z + .1)), 7)
        sizes = np.interp(share, (0, .5, .97, 1), (1.05, .92, 1.0, .9))
        rows = [spot + np.column_stack([np.zeros(12), 1.0 * s * square[0], tall * s * square[1]]) for spot, s in zip(places, sizes)]
        model.add("bone", loft(np.array(rows), seed, crease=50.0, tile=16.0), 1.05)
    return model


def old_bone(size=1024):
    """Old bone: yellowed ivory with fine cracks along it, brown in its pores and at its stains."""
    grain, cloud = noise((size, size), (90, 6), 4, 1), noise((size, size), (4, 4), 5, 2, .6)
    pore, stain = step(1.2, 1.9, noise((size, size), (70, 38), 2, 3)), step(.7, 1.7, noise((size, size), (6, 6), 5, 4, .62))
    crack = step(.022, .0, np.abs(noise((size, size), (26, 3), 4, 5))) * step(-.2, .6, noise((size, size), (5, 5), 3, 6))
    color = np.array((.74, .64, .47)) * (1 + .025 * grain + .08 * cloud)[..., None]
    for amount, tone in ((.55 * stain, (.50, .29, .12)), (.6 * pore, (.36, .20, .09)), (.5 * crack, (.24, .14, .07))):
        color = color * (1 - amount[..., None]) + np.array(tone) * amount[..., None]
    return Skin(np.clip(color, 0, 1), .3 * grain + 1.2 * cloud - 2.0 * pore - 2.0 * crack, np.clip(.45 - .25 * stain - .2 * pore, .05, 1))


SKINS = {"rust": partial(pitted, (.34, .25, .18), 71, .95, (1024, 1024)), "gold": cast_gold, "steel": partial(pitted, (.36, .37, .39), 72, .12, (512, 512)), "silver": partial(material, SILVER, (166, 166, 162), 7, 512),
         "bone": old_bone}
LOOKS = {"rust": Look(glossiness=22, specular=.45, mirror=.12, cube=CUBES + "ore_steel_e.dds"), "gold": Look(glossiness=75, specular=1.1, mirror=.9, cube=CUBES + "ore_gold_e.dds"),
         "steel": Look(glossiness=55, specular=.9, mirror=.55, cube=CUBES + "ore_steel_e.dds"), "silver": Look(glossiness=85, specular=1.2, mirror=.9, cube=CUBES + "ore_silver_e.dds"), "bone": Look(glossiness=30, specular=.45)}
MODELS = {"rgitem08": rusty, "rgitem09": golden, "xkriskey": lobed, "rgitem60": lodge, "rgitem74": bone}
FAMILY = Family("keys", MODELS, SKINS, LOOKS, reach=2.5, shade=.5, thin=.03)

if __name__ == "__main__":
    run(FAMILY, __doc__)
