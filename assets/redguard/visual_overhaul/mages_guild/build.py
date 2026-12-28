"""Build the Mages Guild's furnishings: claw-foot tables, the scrying pool, the great pendulum and its rings, and the scooped seat."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from joinery import Joiner, box, loft, material, rivet, shaped, turned_about
from mold import Mold, foliage, scaled
from parts import lathe, sheet, sweep
from refine import Shell
from remodel import Family, Look, run
from scans import Stuff
from setpiece import add_faces
from skins import Skin, noise, step

#: The pool's walls from the floor to its rim and down to the water, as (height, corner radius).
STONE_FOOT = ((-32, 39), (-31, 40.6), (-28.4, 40.6), (-27, 38.8), (-10, 38.4), (-8, 39.4), (-6.5, 41))
GOLD_WALL = ((-6.5, 41), (-5, 46), (-3, 50.5), (-1, 53.4), (1, 53.4), (2, 51.6))
GOLD_RIM = ((22, 51.6), (23, 53.6), (25.2, 53.6), (26.5, 50), (29, 45), (31, 41.5), (32.2, 39.8), (32, 37.6), (30.4, 36.6), (24.5, 36.2))
#: A claw-foot leg down from the table's apron: (height, distance out from the table's middle, half depth, half width).
LEG = ((17, 42, 6.6, 6.6), (12, 38.5, 6.0, 6.4), (6, 35, 5.0, 5.8), (0, 33, 4.5, 5.2), (-7, 33.2, 4.3, 4.8), (-14, 35.6, 4.2, 4.6), (-20, 39, 4.2, 4.6), (-25, 41.6, 4.6, 5.0),
       (-28, 42.6, 5.2, 5.6))


def hexagon(radius, sides=6):
    """The closed corners of a hexagon with a corner on the x axis."""
    turn = np.linspace(0, 2 * np.pi, sides + 1)
    return np.column_stack([radius * np.cos(turn), radius * np.sin(turn)])


def six_sided(model, skin, profile, tint=1.0, tile=40.0):
    """Six flat walls through `profile` ((height, corner radius) ...), each with its own middle of the texture."""
    corners = hexagon(1.0)
    along = np.r_[0, np.cumsum(np.linalg.norm(np.diff(np.array(profile, float), axis=0), axis=1))]
    for first, last in zip(corners, corners[1:]):
        share = np.linspace(0, 1, 5)[None, :, None]
        across = first * (1 - share) + last * share
        points = np.dstack([np.array([r for _, r in profile])[:, None, None] * across, np.broadcast_to(np.array([z for z, _ in profile], float)[:, None, None], (len(profile), 5, 1))])
        wide = np.array([r for _, r in profile])[:, None] * (share[..., 0] - .5) / tile
        model.add(skin, sheet(points, np.dstack([wide + .5, np.broadcast_to((along / tile)[:, None], wide.shape)]), flip=True), tint)


def scrying_pool(shell):
    """The scrying pool: a block foot, six pierced golden panels between corner posts under a molded rim, and black water."""
    model = Joiner(seed=1)
    six_sided(model, "stone", STONE_FOOT)
    six_sided(model, "gold", GOLD_WALL)
    six_sided(model, "gold", GOLD_RIM)
    corners = hexagon(1.0)
    for number, (first, last) in enumerate(zip(corners, corners[1:])):
        panel(model, 50.6 * first, 50.6 * last, number)
        model.add("gold", sweep(np.array([(*(51.8 * first), z) for z in (1.5, 12, 22.5)]), 2.0, 10, (.3, 40.0)), 1.05)
        for z in (3.4, 20.6):
            model.add("gold", rivet((*(53.4 * first), z), (*first, 0), 1.5, 8), 1.1)
    water = np.array([[(*(radius * spot), 24.6 + .12 * np.sin(4 * radius)) for spot in hexagon(1.0)] for radius in (.01, 12, 24, 37)])
    model.add("water", sheet(water, water[..., :2] / 76 + .5))
    return model


def panel(model, first, last, number):
    """One pierced panel: its scrollwork standing off a dark ground inside a beaded frame."""
    count, tall = 41, 21
    share, down = np.linspace(.055, .945, count), np.linspace(0, 1, tall)
    way = np.array((first[1] - last[1], last[0] - first[0]))
    way = -way / np.linalg.norm(way)
    mold = pierced()
    rows, cols = ((np.clip(at, 0, .999) * size).astype(int) for at, size in ((down, mold.high.shape[0]), (np.linspace(0, 1, count), mold.high.shape[1])))
    lift = np.clip(mold.high[np.ix_(rows, cols)], 0, 3) * .62 - .6
    lift[[0, -1]] = lift[:, [0, -1]] = 0
    middle = first * (1 - share[:, None]) + last * share[:, None]
    points = np.dstack([middle[None] + lift[..., None] * way, np.broadcast_to((21.5 - 19 * down)[:, None], (tall, count))[..., None]])
    model.add("pierced", sheet(points, np.dstack(np.broadcast_arrays(np.linspace(0, 1, count)[None], down[:, None]))))
    for z in (2.4, 21.6):
        edge = np.array([(*(middle[i] + .5 * way), z) for i in (0, count // 2, -1)])
        model.add("gold", sweep(edge, .9, 6, (.2, 30.0)), 1.05 + .01 * number)


def pierced():
    """The scrollwork of a panel."""
    mold = Mold(96, 40)
    half = mold.fold(48)
    foliage(mold, (48, 4, 94, 36), 9, 60, 48, 2, .42)
    half.scroll(64, 20, 11, 1, 200, 1.5, 1.1, leaves=6)
    half.scroll(83, 15, 7.5, -1, 20, 1.3, 1.1, leaves=4)
    half.scroll(80, 31, 6, 1, 160, 1.2, 1.1, leaves=3)
    for turn in (-90, -50, 50, 90):
        half.leaf(48, 21, turn, 15, 3.6, 2.4)
    return mold


def pierced_gold(shape=(512, 1024)):
    """Gilded scrollwork over a shadowed ground, brightest where hands and cloths have rubbed it."""
    high = scaled(pierced(), shape)
    cover, rub = step(.3, .9, high), step(1.2, 2.6, high)
    grain = noise(shape, (24, 48), 4, 3)
    gold = np.array((.50, .33, .11)) * (1 + .10 * grain)[..., None]
    gold += (np.array((.70, .50, .20)) - gold) * (.8 * rub)[..., None]
    color = np.array((.11, .062, .028)) * (1 - cover[..., None]) + gold * cover[..., None]
    return Skin(np.clip(color, 0, 1), 9 * np.clip(high, 0, 3) + .5 * grain, .15 + .6 * cover)


def black_water(size=512):
    """Still black water with drifting pale shapes and points of light under it."""
    drift, stars = noise((size, size), (3, 3), 5, 4), noise((size, size), (70, 70), 1, 6)
    glow = np.clip(noise((size, size), (5, 5), 4, 9) - .55, 0, 1)
    color = np.array((.012, .014, .022)) * np.ones((size, size, 1)) + np.array((.10, .13, .20)) * (glow * (1 + .4 * drift))[..., None]
    color += .55 * step(1.55, 1.9, stars)[..., None]
    return Skin(np.clip(color, 0, 1), .5 * drift, np.full((size, size), .97))


def pendulum(shell):
    """The pendulum: a faceted green-veined crystal in a red-gold collar, on a long twisted cable."""
    model, turn = Joiner(seed=2), np.radians(np.arange(6) * 60 + 30)
    loops = [[(4 + r * np.cos(a), r * np.sin(a), z) for a in turn] for z, r in ((-584, .4), (-506, 27.5), (-498, 28.5), (-462, 9))]
    model.add("crystal", loft(loops, 3, crease=12.0, tile=90.0))
    model.add("copper", lathe((3, 0, 0), (0, 0, 1), ((-466, 9.4), (-464, 11.6), (-460, 11.8), (-457, 10), (-452, 6.4), (-446, 5.4), (-444, 6.4), (-441, 6.4), (-438, 4.4), (-420, 3.0),
                                                     (-392, 2.4)), 18, (1.0, 40.0)))
    for angle in turn:
        way = np.array((np.cos(angle), np.sin(angle), 0))
        claw = [np.array((4, 0, z)) + r * way for z, r in ((-458, 9.5), (-470, 15), (-486, 23.6), (-496, 28.6))]
        model.add("copper", sweep(np.array(claw), (1.7, 1.6, 1.3, .7), 7, (.3, 40.0)))
    for phase in (0, 2 * np.pi / 3, 4 * np.pi / 3):
        height = np.linspace(-394, 0, 60)
        spin = height / 7.5 + phase
        model.add("cable", sweep(np.column_stack([1 + 1.15 * np.cos(spin), 1.15 * np.sin(spin), height]), 1.25, 5, (.3, 40.0)))
    return model


def ringed(model, inner, outer, low, high, wood, seed):
    """One great ring: a wooden band with a stone course on it, its moldings and carved studs."""
    turn = np.linspace(0, 2 * np.pi, 61)
    circle = np.column_stack([np.cos(turn), np.sin(turn)])
    split, middle, half = low + wood * (high - low), (inner + outer) / 2, (outer - inner) / 2
    for skin, start, end, out in (("mahogany", low, split, 0.0), ("granite", split, high, .9)):
        outline = [(start, -half - out), (start, half + out), (end - .8, half + out), (end, half + out - .8), (end, -half - out + .8), (end - .8, -half - out), (start, -half - out)]
        points = np.array([np.column_stack([(middle + r) * circle, np.full(61, z)]) for z, r in outline])
        for first in range(len(outline) - 1):
            uv = np.dstack(np.broadcast_arrays((turn * middle / 72)[None], np.array((0, .22))[:, None]))
            model.add(skin, sheet(points[first:first + 2], uv[..., ::-1] if skin == "mahogany" else uv, flip=True))
    for radius in (inner + 1.2, outer - 1.2):
        model.add("granite", sweep(np.column_stack([radius * circle, np.full(61, high)]), 1.0, 6, (.2, 72.0)), 1.1)
    for number in range(12):
        spot = np.array((np.cos(number * np.pi / 6), np.sin(number * np.pi / 6)))
        outline = ((-.3, .36 * half * 2), (1.2, .34 * half * 2), (1.3, .24 * half * 2), (.7, .20 * half * 2), (1.0, .1 * half * 2), (1.7, .02))
        model.add("granite", lathe((*(middle * spot), high), (0, 0, 1), outline, 14, (.4, 40.0)), .8 + .02 * (seed + number % 3))


def pendulum_rings(shell):
    """The rings the pendulum swings through, held apart by three spokes and to the walls by three arms."""
    model = Joiner(seed=3, vary=.05)
    ringed(model, 127, 141, 0, 32, .55, 0)
    ringed(model, 63.5, 78.5, 8, 24, .5, 1)
    for turn in (180, 60, -60):
        beam = Joiner(seed=turn + 200, vary=.04)
        beam.box("granite", (138, -8, 8), (252, 8, 24), 0, bevel=1.4)
        for start in (146, 238):
            beam.box("copper", (start, -9, 7), (start + 6, 9, 25), 1, bevel=1.0)
        for skin, rows in beam.rows.items():
            for part in rows:
                model.rows.setdefault(skin, []).append(np.column_stack([turned_about(part[:, :8], turn), part[:, 8:]]))
        spoke = box((76, -6, 10), (129, 6, 22), 0, bevel=1.2, seed=turn + 300)
        model.add("granite", turned_about(spoke, turn + 60))
    return model


def scooped_seat(shell):
    """The seat: a great scale-ridged husk cut open, on a turned marble post and foot."""
    model, husk = Joiner(seed=4), shell.on("54_6")
    fine = husk.rounded(80, .95, 6, .35).softened(2, .4, 40)
    spots = fine.points[fine.faces][..., [1, 2]] / 52
    add_faces(model, Shell(fine.points, fine.faces, spots, np.full(len(fine.faces), "husk")), 60, .04)
    post = ((-46, 11), (-45, 12.4), (-42.6, 12.4), (-41, 10.4), (-38, 9.0), (-24, 8.4), (-10, 8.8), (-8, 10.6), (-6.4, 12), (-4.6, 12), (-3, 9.4))
    model.add("marble", lathe((8, 0, 0), (0, 0, 1), post, 24, (1.0, 50.0)))
    foot = ((-52, 29), (-51.6, 30.2), (-50, 30.4), (-49, 29.4), (-48.6, 26), (-47.4, 16), (-46, 11.4))
    model.add("marble", lathe((8, 0, 0), (0, 0, 1), foot, 32, (3.0, 50.0)), .9)
    return model


def claw_leg(model, x, side):
    """One curved leg ending in a golden lion's paw."""
    loops = []
    for z, out, deep, wide in LEG:
        turn = np.linspace(0, 2 * np.pi, 13)[:-1]
        loops.append([(x + wide * np.sign(np.cos(a)) * abs(np.cos(a)) ** .7, side * (out + deep * np.sign(np.sin(a)) * abs(np.sin(a)) ** .7), z) for a in turn])
    model.add("rosewood", loft(loops, 7 + abs(int(x)), crease=40.0))
    model.add("gold", lathe((x, side * 42.6, 0), (0, 0, 1), ((-29.4, 5.4), (-28.6, 7.0), (-27.2, 7.0), (-26.4, 5.4)), 14, (.6, 40.0)))
    for toe in (-1, 0, 1):
        start = np.array((x + 1.6 * toe, side * 41.5, -30))
        path = np.array([start, start + (2.6 * toe, side * 5.5, -.6), start + (3.2 * toe, side * 9.6, -3.4)])
        model.add("gold", sweep(path, (3.0, 2.9, 2.1), 10, (.4, 40.0)))
        model.add("horn", sweep(path[[2, 2, 2]] + np.outer((0, 1, 2), (.25 * toe, side * 1.3, -.9)), (1.2, .9, .2), 7, (.3, 40.0)))
    model.add("gold", sweep(np.array(((x, side * 38, -29), (x, side * 41, -32.4), (x, side * 45, -33.6))), (4.4, 4.0, 3.0), 10, (.4, 40.0)), .95)
    scroll = np.array([(x, side * (47.5 - 3.4 * np.cos(a) * (1 - a / 14)), 13 + 3.4 * np.sin(a) * (1 - a / 14)) for a in np.linspace(0, 9, 22)])
    for offset in (-6.6, 6.6):
        model.add("rosewood", sweep(scroll + (offset, 0, 0), .9, 6, (.3, 40.0)), 1.1)


def claw_table(shell):
    """The long table: five heavy boards with clipped corners in a molded edge, on an apron and four lion-footed legs."""
    model = Joiner(seed=5)
    edges = np.linspace(-60, 60, 6)
    for low, high in zip(edges, edges[1:]):
        outline = [(-174, low + .3), (-174, high - .3)] + [(174 - 3 * max(0, abs(y) - 36), y) for y in (high - .3, low + .3)]
        model.add("rosewood", shaped(outline, 25, 36, 2, 131 + int(low), .9))
    for side in (-1, 1):
        model.box("rosewood", (-172, side * 58 - 3, 22), (172, side * 58 + 3, 26.5), 0, bevel=1.6)
        model.box("rosewood", (side * 171 - 3, -58, 22), (side * 171 + 3, 58, 26.5), 1, bevel=1.6)
        model.box("rosewood", (-140, side * 47 - 2.2, 12), (104, side * 47 + 2.2, 25), 0, bevel=.8)
        model.rivets("gold", [(x, side * 49.4, 18.5) for x in np.arange(-118, 90, 26)], (0, side, 0), 1.8)
        for x in (-132, 96):
            claw_leg(model, x, side)
    for x in (-136, 100):
        model.box("rosewood", (x - 2.2, -46, 12), (x + 2.2, 46, 25), 1, bevel=.8)
    return model


def low_table(shell):
    """The low table: a paneled top in a darker frame on two bent, veneered feet."""
    model = Joiner(seed=6)
    for low, high, grain in (((-64, -32, 8), (64, -26, 16), 0), ((-64, 26, 8), (64, 32, 16), 0), ((-64, -26, 8), (-57, 26, 16), 1), ((57, -26, 8), (64, 26, 16), 1)):
        model.box("rosewood", low, high, grain, bevel=1.1)
    for low, high in ((-26, -9), (-9, 9), (9, 26)):
        model.box("walnut", (-57.4, low + .1, 9), (57.4, high - .1, 15.4), 0, bevel=.35)
    turn = np.linspace(0, np.pi / 2, 9)
    for side in (-1, 1):
        outer = np.column_stack([side * (24 + 24 * np.sin(turn)), 8 - 24 * (1 - np.cos(turn))])
        inner = np.column_stack([side * (24 + 19 * np.sin(turn)), 4 - 20 * (1 - np.cos(turn))])
        outline = np.concatenate([outer, inner[::-1]])
        model.add("walnut", shaped(outline, -21.5, 21.5, 1, 11 + side, 0.5, 40.0))
        for low, high in ((-24, -21), (21, 24)):
            wide = np.concatenate([outer + (side * .7, .3), inner[::-1] - (side * .7, .3)])
            model.add("rosewood", shaped(wide, low, high, 1, 14 + side, .6, 40.0))
    return model


def bracket_table(shell):
    """The wall table: three broad boards on two bracket legs, pegged through their tenons."""
    model = Joiner(seed=7)
    for low, high in ((-40, -13), (-13, 14), (14, 40)):
        model.box("cherry", (low + .25, -68, .4), (high - .25, 116, 8), 1, bevel=.8)
    outline = ((-40, .6), (39, .6), (36, -4), (8, -10), (-6, -17), (-18, -30), (-28, -48), (-33, -64), (-40, -64))
    for low in (-68, 84):
        model.add("rosewood", shaped(outline, low, low + 16, 1, 21 + abs(low), 1.0, 30.0))
        model.add("rosewood", shaped(((-41.4, -6), (-38, -6), (-38, -12), (-41.4, -12)), low - 1.2, low + 17.2, 1, 25, .5))
        model.rivets("rosewood", [(x, low + 8, 8) for x in (-26, 0, 26)], (0, 0, 1), 1.7)
    return model


FINE, FIGURED = Stuff("Wood066", .7, relief=1.3, contrast=.9, gloss=.42), Stuff("Wood067", .7, relief=1.4, contrast=.9, gloss=.4)
GILT = Stuff("Metal009", .5, relief=.6, contrast=.6, gloss=.7, hue=.2)
SKINS = {"rosewood": partial(material, FIGURED, (66, 27, 18), 1), "walnut": partial(material, FINE, (108, 52, 26), 2), "cherry": partial(material, FINE, (134, 58, 26), 3),
         "mahogany": partial(material, FINE, (96, 48, 30), 4), "gold": partial(material, GILT, (152, 104, 40), 5, 512), "copper": partial(material, GILT, (120, 62, 40), 6, 512),
         "cable": partial(material, Stuff("Metal023", .5, relief=1.0, contrast=.8, gloss=.4), (34, 38, 42), 7, 256),
         "stone": partial(material, Stuff("Rock030", .7, relief=2.2, contrast=1.1, gloss=.14, hue=.3), (56, 82, 70), 8),
         "granite": partial(material, Stuff("Granite001A", .6, relief=1.0, contrast=.9, gloss=.35, hue=.3), (112, 116, 112), 9),
         "marble": partial(material, Stuff("Granite001A", .5, relief=.8, contrast=1.0, gloss=.5, hue=.4), (84, 92, 84), 10, 512),
         "crystal": partial(material, Stuff("Rock058", .8, relief=.6, contrast=1.0, gloss=.85, hue=.4), (138, 156, 142), 11, 512),
         "husk": partial(material, Stuff("Bark012", .6, relief=4.0, contrast=1.2, gloss=.25, hue=.4), (58, 35, 22), 12),
         "horn": partial(material, FINE, (70, 58, 40), 13, 256), "pierced": pierced_gold, "water": black_water}
METAL = Look(glossiness=60, specular=1.1, mirror=.8)
LOOKS = {"gold": METAL, "copper": METAL, "pierced": METAL, "husk": Look(True, glossiness=25, specular=.35), "marble": Look(glossiness=60, specular=.7),
         "granite": Look(glossiness=40, specular=.5), "crystal": Look(glossiness=130, specular=1.6, mirror=.5, cube="textures" + chr(92) + "cubemaps" + chr(92) + "shinyglass_e.dds"),
         "water": Look(glossiness=200, specular=1.6, mirror=1.0, cube="textures" + chr(92) + "cubemaps" + chr(92) + "shinyglass_e.dds")}
LOOKS |= dict.fromkeys(("rosewood", "walnut", "cherry", "mahogany"), Look(glossiness=35, specular=.6))
MODELS = {"mg_mirr": scrying_pool, "mg_pend1": pendulum, "mg_pend2": pendulum_rings, "mg_stand": scooped_seat, "mg_tbl00": claw_table, "mg_tbl01": low_table,
          "mg_tbl02": bracket_table}
FAMILY = Family("mages_guild", MODELS, SKINS, LOOKS, reach=18.0, shade=.6, thin=(.6, 1.4, 2.0, 1.8))

if __name__ == "__main__":
    run(FAMILY, __doc__)
