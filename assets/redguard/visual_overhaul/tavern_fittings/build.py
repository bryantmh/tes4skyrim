"""Build the Draggin' Tale's fittings: the carved bar with its lamps, the two kegs on their bench, and the gallery rails."""
from dataclasses import replace
from functools import partial
from itertools import product
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE.parent / "lanterns"), str(SOURCE)]

from building import settled
from joinery import Joiner, head, hoop, material, moved, rivet, shaped, staves, turned_about
import lamps
from mold import Mold, lay_mold, molded
from parts import lathe
from remodel import Family, Look, run
from scans import Stuff

OAK = Stuff("Wood067", .9, relief=2.4, contrast=1.0, gloss=.22)
PALE = Stuff("Wood062", .9, relief=2.2, contrast=.95, gloss=.16)
#: A keg's outline end to end, as (height, radius).
KEG = tuple((z, 48.5 + 11.0 * np.cos(z / 64 * np.pi / 2) ** .8) for z in np.linspace(-64, 64, 9))
#: The vine's stems on its 128 pixel page, and the stem and share each leaf grows from.
STEMS = (((4, 5), (30, 18), (58, 27), (84, 43), (104, 64), (116, 92), (123, 123)), ((5, 8), (17, 38), (38, 68), (62, 91), (91, 106), (122, 124)),
         ((9, 120), (14, 92), (11, 58), (6, 12)), ((8, 122), (38, 118), (74, 122), (120, 124)),
         ((30, 18), (46, 44), (70, 62), (92, 66), (108, 72)), ((38, 68), (56, 70), (76, 80), (90, 104)), ((46, 44), (30, 52), (13, 78)),
         ((58, 27), (72, 14), (98, 12)), ((38, 68), (32, 92), (42, 116)))


def vine():
    """The page's briar: woody stems from corner to corner, twigs between them, and leaves in the gaps."""
    mold, rng = Mold(128, 128), np.random.default_rng(3)
    for number, stem in enumerate(STEMS):
        spots = np.array(stem, float)
        for first, second in zip(spots[:-1], spots[1:]):
            for side in (-1, 1):
                turn = np.degrees(np.arctan2(*(second - first)[::-1])) + side * rng.uniform(38, 70)
                mold.leaf(*(first + rng.uniform(.3, .8) * (second - first)), turn, rng.uniform(10, 15), rng.uniform(2.6, 3.6), 1.7)
        wide = 2.7 if number < 2 else 1.9
        mold.strand(spots, np.linspace(1.15, .7, len(spots)) * wide, 1.05)
    return mold


VINE = vine()


def panel():
    """The bar's page: dark oak with the briar standing out, worn pale."""
    return molded(material(OAK, (72, 44, 26), 3), VINE, (186, 122, 66), .9, 1.2)


def plated(model, low, high, faces, out=.8, inset=.24):
    """An iron sleeve round a timber from `low` to `high`, with two rivets on each of `faces` ((axis, side, axis they lie along))."""
    low, high = np.array(low, float) - out, np.array(high, float) + out
    model.box("plate", low, high, 2, bevel=.8, tile=48.0)
    for axis, side, along in faces:
        spot, way = (low + high) / 2, side * np.eye(3)[axis]
        spot[axis] = high[axis] if side > 0 else low[axis]
        for share in (inset, 1 - inset):
            spot[along] = low[along] + share * (high[along] - low[along])
            model.add("steel", rivet(spot, way, 1.35, 8), 1.3)


def post(model, x, y):
    """One rail post: squared oak with an iron shoe and collar and a cut pyramid on top."""
    model.box("oak", (x - 8, y - 8, -36), (x + 8, y + 8, 29), 2, bevel=.9, stations=2)
    faces = [(axis, side, 1 - axis) for axis, side in product((0, 1), (-1, 1))]
    plated(model, (x - 8, y - 8, -36), (x + 8, y + 8, -20.5), faces)
    plated(model, (x - 8, y - 8, 12.5), (x + 8, y + 8, 27.6), faces)
    model.board("oak", (x, y, 27.5), (x, y, 36.4), 17.4, 17.4, up=(0, 1, 0), bevel=1.0, taper=.42)


def span(model, start, axis):
    """The rail, forked brace and pegs between two posts 120 units apart, from the post at `start` along `axis`."""
    middle = np.array((*start, 0.0)) + 60 * np.eye(3)[axis]
    other = 1 - axis

    def put(low, high):
        """A box given as (along, across, height)."""
        ends = [middle.copy(), middle.copy()]
        for end, (along, across, height) in zip(ends, (low, high)):
            end[axis] += along
            end[other] += across
            end[2] = height
        return ends

    model.box("oak", *put((-53, -7, 20), (53, 7, 28)), axis, bevel=.9, stations=3)
    for side in (-1, 1):
        ends = sorted((side * 52, side * 28))
        plated(model, *put((ends[0], -7, 20), (ends[1], 7, 28)), [(other, way, axis) for way in (-1, 1)] + [(2, 1, axis)], .7)
    low, high = middle[other] - 4, middle[other] + 4
    arm = ((0, -8), (11.4, 1.4), (53, -17), (53, -36))
    pieces = [((-11, 20.6), (11, 20.6), (11, 1), (0, -8.4), (-11, 1))] + [[(side * a, z) for a, z in arm] for side in (-1, 1)]
    for number, piece in enumerate(pieces):
        outline = [(middle[axis] + a, z) for a, z in piece]
        model.lay("oak", shaped, outline, low + .4 * (number > 0), high - .4 * (number > 0), other, bevel=.8, upright=number == 0)
    for a, z in ((-6, 14), (6, 14), (-14, -6.5), (14, -6.5), (-46, -24), (46, -24)):
        for side, face in ((-1, low), (1, high)):
            spot = np.zeros(3)
            spot[axis], spot[other], spot[2] = middle[axis] + a, face, z
            model.add("oak", rivet(spot, side * np.eye(3)[other], 1.3, 8), .7)


def rail(shell, reach):
    """A corner of the gallery rail, `reach` spans long each way."""
    model = Joiner(seed=reach, vary=.08)
    for step in range(reach + 1):
        post(model, -60, 60 - 120 * step)
        if step:
            post(model, -60 + 120 * step, 60)
            span(model, (-60, 60 - 120 * step), 1)
            span(model, (-180 + 120 * step, 60), 0)
    return model


def keg(model, x, seed):
    """One keg on its side about (x, 10, 34.5): dark staves, blued hoops, a pale head and a wooden tap."""
    laid = Joiner(seed=seed)
    parts = [("black oak", rows, tint) for rows, tint in staves(KEG, 20, 2.6, seed, .6)]
    for side in (-1, 1):
        low, high = sorted((side * 60.6, side * 58.6))
        parts += [("pale oak", rows, tint) for rows, tint in head(46.6, low, high, 7, seed + side, 90)]
    for middle, wide in ((-60, 5), (-38, 8.5), (38, 8.5), (60, 5)):
        parts.append(("blued iron", hoop(KEG, middle + wide / 2, middle - wide / 2, 1.2), 1.0))
        out = np.interp(middle, *np.array(KEG).T) + 1.1
        for step in (-1, 1):
            angle = np.radians(-50) + step * 3.2 / out
            way = np.array((np.cos(angle), np.sin(angle), 0))
            parts.append(("blued iron", rivet(way * out + (0, 0, middle), way, 1.1, 8), 1.2))
    for skin, rows, tint in parts:
        laid.add(skin, moved(turned_about(rows, 90, 0), (x, 10, 34.5)), tint)
    tap(laid, x)
    for skin, rows in laid.rows.items():
        model.rows.setdefault(skin, []).extend(rows)


def tap(model, x):
    """A turned wooden tap: a stem out of the head, an upright barrel with a spout below it, and a cross handle."""
    model.add("tap", lathe((x, -47, -2), (0, -1, 0), ((0, 7.5), (2, 7.2), (3, 5.2), (9, 4.2), (17, 4.0), (19, 5.0), (22, 5.0)), 14, (.8, 40.0)))
    barrel = ((-20, 2.6), (-19.6, 3.4), (-16, 3.8), (-9, 4.4), (-8, 5.6), (-2, 6.0), (4, 5.6), (5, 4.4), (8, 3.6), (9, 2.6), (13, 2.4), (13.4, .02))
    model.add("tap", lathe((x, -69, -2), (0, 0, 1), barrel, 14, (.8, 40.0)))
    handle = ((-8, .02), (-7.8, 1.8), (-6.4, 2.6), (-3, 1.8), (0, 2.5), (8, 1.9), (15, 2.4), (18, 3.0), (20, 2.4), (20.4, .02))
    model.add("tap", lathe((x, -69, 8.6), (1, 0, .06), handle, 12, (.8, 40.0)))


def kegs(shell):
    """The two kegs lying in a plank cradle on a heavy iron-bound bench."""
    model = Joiner(seed=5, vary=.08)
    for number, (low, high) in enumerate(((-94, -62.4), (-61.8, -30.4))):
        model.box("oak", (-223, -53, low), (223, -46, high), 0, bevel=1.2, stations=5)
        for x in (-223, 217):
            model.box("oak", (x, -46, low), (x + 6, 74, high), 1, bevel=1.0, stations=2)
    for low, high in zip(np.linspace(-54, 74, 5), np.linspace(-54, 74, 5)[1:]):
        model.box("oak", (-224, low + .3, -36), (224, high - .3, -30), 0, bevel=.9, stations=5)
    for low, high in ((-224, -170), (-55, 55), (170, 224)):
        middle = (low + high) / 2
        model.box("plate", (low - .8 * (low == -224), -54.6, -94), (high + .8 * (high == 224), -40, -29.2), 0, bevel=1.0, tile=48.0)
        spots = [middle - 40, middle - 14, middle + 14, middle + 40] if high == 55 else [middle - 14, middle + 14]
        model.rivets("steel", [(x, -54.6, z) for x in spots for z in (-82, -41)], (0, -1, 0), 2.6, 1.3)
        model.rivets("steel", [(x, y, -29.2) for x in spots for y in (-48,)], (0, 0, 1), 1.9, 1.3)
    for side, x in ((-1, -224.8), (1, 224.8)):
        model.box("plate", (x - 1 if side > 0 else x, -54.6, -94), (x if side > 0 else x + 1, -12, -29.2), 1, bevel=.4, tile=48.0)
        model.rivets("steel", [(x, y, z) for y in (-44, -22) for z in (-82, -41)], (side, 0, 0), 2.6, 1.3)
    edges = np.linspace(-30, 34, 4)
    for low, high in zip(edges, edges[1:]):
        model.box("oak", (-96, -22, low + .3), (224, -15, high - .3), 0, bevel=1.0, stations=4)
        for x in (-96, 218):
            model.box("oak", (x, -15, low + .3), (x + 6, 74, high - .3), 1, bevel=1.0, stations=2)
    for low, high in ((-96, -72), (43, 86), (203, 224)):
        for front, back in zip(np.linspace(-23, 74, 4), np.linspace(-23, 74, 4)[1:]):
            model.box("oak", (low, front + .3, 28), (high, back - .3, 35.2), 1, bevel=1.0)
    for number, x in enumerate((-16, 144)):
        keg(model, x, 7 + number)
    return model


def bar(shell):
    """The L-shaped bar: a thick plank top on a front of carved briar panels, iron-faced cupboards inside, two lamps."""
    model, shell = Joiner(seed=9, vary=.07), settled(shell)
    lay_mold(model, shell, "188_16", VINE, .40, 5.5, 15.0, .8)
    for low, high in ((-182, -150.4), (-149.8, -118)):
        model.box("oak", (-313, low, 21), (337, high, 31.2), 0, bevel=1.5, stations=8)
    for low, high in ((-313, -275.8), (-275.2, -238)):
        model.box("oak", (low, -117.6, 21), (high, 42, 31), 1, bevel=1.5, stations=3)
    front, side = np.linspace(-302, 337, 13), np.linspace(-173, 42, 5)
    model.box("oak", (-306, -176.6, -45), (337, -168, -29), 0, bevel=1.2, stations=8)
    model.box("oak", (-306.6, -176, -45), (-298, 42, -29.4), 1, bevel=1.2, stations=3)
    model.box("oak", (-306, -176.6, 15.6), (337, -168, 21.4), 0, bevel=1.1, stations=8)
    model.box("oak", (-306.6, -176, 15.4), (-298, 42, 21.4), 1, bevel=1.1, stations=3)
    for x in front:
        x = np.clip(x, -300, 333.6)
        model.box("oak", (x - 3.4, -175.8, -30), (x + 3.4, -168, 16.4), 2, bevel=1.0)
    for y in side[1:]:
        y = min(y, 38.6)
        model.box("oak", (-305.8, y - 3.4, -30), (-298, y + 3.4, 16.4), 2, bevel=1.0)
    model.box("oak", (-306.4, -176.4, -30), (-299, -169, 16.4), 2, bevel=1.2)
    for low, high in ((-45, -20), (-19.6, 1), (1.4, 21.4)):
        model.box("oak", (333, -170, low), (337, -118, high), 1, bevel=.7)
        model.box("oak", (-300, 38, low), (-238, 42, high), 0, bevel=.7)
    cupboards(model)
    for spot in ((-250.9, -131.8, 52.3), (297.4, -148.1, 52.3)):
        lamps.cage(model, np.array(spot))
    return model


def cupboards(model):
    """The bar's inner sides: boards with a riveted iron plate on each length."""
    for low, high in zip(np.linspace(-45, 21.4, 4), np.linspace(-45, 21.4, 4)[1:]):
        model.box("oak", (-238, -126, low + .2), (337, -119.4, high - .2), 0, bevel=.8, stations=5)
        model.box("oak", (-245, -119.4, low + .2), (-238.6, 42, high - .2), 1, bevel=.8, stations=2)
    for x in np.linspace(-238, 337, 9)[:-1] + 35.9:
        model.box("plate", (x - 29, -120, -37), (x + 29, -118, 14), 0, bevel=.7, tile=48.0)
        model.rivets("steel", [(x + a, -118, z) for a in (-25, 25) for z in (-33, 10)], (0, 1, 0), 1.8, 1.35)
    for y in np.linspace(-119, 42, 3)[:-1] + 40.2:
        model.box("plate", (-239.2, y - 33, -37), (-237.2, y + 33, 14), 1, bevel=.7, tile=48.0)
        model.rivets("steel", [(-237.2, y + a, z) for a in (-29, 29) for z in (-33, 10)], (1, 0, 0), 1.8, 1.35)


IRON = Stuff("Metal023", .8, relief=1.8, contrast=.8, gloss=.5, hue=.5)
SKINS = {**lamps.SKINS, "oak": partial(material, OAK, (82, 42, 27), 2), "188_16": panel, "black oak": partial(material, OAK, (54, 32, 26), 5),
         "pale oak": partial(material, PALE, (108, 88, 52), 6), "blued iron": partial(material, IRON, (56, 72, 86), 9), "tap": partial(material, OAK, (112, 62, 40), 7, 512),
         "plate": partial(material, IRON, (40, 42, 44), 4), "steel": partial(material, IRON, (150, 146, 138), 5, 256)}
METAL = Look(glossiness=45, specular=.9, mirror=.35, cube="textures" + chr(92) + "cubemaps" + chr(92) + "shinydull_e.dds")
LOOKS = {**{page: Look(glossiness=26, specular=.4) for page in SKINS}, **lamps.LOOKS, **dict.fromkeys(("blued iron", "steel"), METAL), "plate": replace(METAL, mirror=.10, specular=.7)}
MODELS = {"tv_bar": bar, "tv_kegs": kegs, "tv_rail1": partial(rail, reach=1), "tv_rail2": partial(rail, reach=2)}
FAMILY = Family("tavern_fittings", MODELS, SKINS, LOOKS, reach=20.0, shade=.55, thin=(.6, 1.3, 1.8, 1.6))

if __name__ == "__main__":
    run(FAMILY, __doc__)
