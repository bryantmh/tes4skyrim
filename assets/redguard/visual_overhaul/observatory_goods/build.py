"""Build the observatory's furnishings: the canister, the lift's guide post, the table, quill, ivy, chained posts and the stand."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from dwarven_plates import BRONZE, framed, plate, slotted
from foliage import Leaf, leaf_rows, leaf_skin, stem_skin
from joinery import Joiner, loft, material, patchy
from parts import lathe, resampled, sheet, sweep
from refine import unit
from remodel import Family, Look, run
from scans import Stuff
from skins import Skin, noise

FINE, CLAY = Stuff("Wood067", .9, relief=2.0, contrast=1.0, gloss=.24), Stuff("Plaster003", .5, relief=1.0, contrast=.8, gloss=.1)
#: The three greens the source gives the ivy's leaves, and how many of its flat colors each stands for.
GREENS = {"ivy_light": ("21965e", "42a57c"), "ivy": ("186942",), "ivy_dark": ("135234", "0a2518", "0e3b26")}
SQUARE = np.array(((-1, -1), (1, -1), (1, 1), (-1, 1)))


def stacked(outline, steps):
    """Loops of a flat `outline` at each (scale, height) of `steps`."""
    return [np.column_stack([outline * s, np.full(len(outline), z)]) for s, z in steps]


def canister(shell):
    """The six-sided bronze tub: plates riveted between two heavy rims, dark within."""
    model, turn = Joiner(seed=1), np.radians(np.arange(6) * 60)
    corner = np.column_stack([11 * np.cos(turn), 11.4 * np.sin(turn)])
    for low, high, inner in ((-10, -7.6, .8), (7.6, 10, .87)):
        steps = ((inner, low + .3), (.98, low), (1, low + .3), (1, high - .3), (.98, high), (inner, high - .3), (inner, low + .3))
        model.lay("dark", loft, stacked(corner, steps), crease=25.0, caps=(False, False))
    for i in range(6):
        a, b = corner[i] * .95, corner[(i + 1) % 6] * .95
        way = np.array((*unit(a + b), 0))
        plate(model, "bronze", [(*a, -8), (*b, -8), (*b, 8), (*a, 8)], way, .35, .2, low=-.8)
        model.rivets("bronze", [(*(a + (b - a) * share), z) + way * .3 for share in (.12, .88) for z in (-6.4, 6.4)], way, .5, 1.1)
        model.lay("dark", loft, [[(*b * .86, z), (*a * .86, z), (*a * .94, z), (*b * .94, z)] for z in (-9.4, 9.2)], crease=20.0)
    model.lay("dark", loft, stacked(corner, ((.86, -9.6), (.86, -8.6))), crease=20.0)
    return model


def guide(shell):
    """The lift's guide post: a riveted bronze column on a paneled foot, and beside it the pipe that runs in its open channel."""
    model = Joiner(seed=2)
    for low, high in zip((-114, -22, 70), (-23, 69, 162)):
        model.box("bronze", (-23.6, -11.6, low), (-.4, 15.6, high), 2, bevel=.9, stations=1)
        for x, (y, way) in ((x, side) for x in (-22, -2) for side in ((-11.6, -1), (15.6, 1))):
            model.rivets("bronze", [(x, y, z) for z in np.linspace(low + 5, high - 5, 5)], (0, way, 0), 1.0, 1.1)
    for z in (-114, -22.5, 69.5, 160.4):
        model.box("dark", (-24.4, -12.4, z - 1.6), (.4, 16.4, z + 1.6), 0, bevel=.6)
    model.box("dark", (-23.4, -11.8, -146), (-.6, 15.4, -115.6), 2, bevel=.5)
    sides = [((-.6, -11), (-.6, 15), (1, 0, 0)), ((-23.4, 15), (-23.4, -11), (-1, 0, 0)), ((-1.4, 15.4), (-22.6, 15.4), (0, 1, 0))]
    for x in (-20, -4):
        model.box("dark", (x - 3.8, -19.8, -145.8), (x + 3.8, -12.2, -115.6), 2, bevel=.4)
        sides.append(((x - 3.8, -19.8), (x + 3.8, -19.8), (0, -1, 0)))
    for a, b, way in sides:
        framed(model, [(*a, -145), (*b, -145), (*b, -117), (*a, -117)], np.array(way), 1.5 if way[1] < 0 else 3.6, .7)
    channel(model)
    return model


def channel(model):
    """The open channel on the post's side: two bronze walls on a slotted foot plate, and a jointed square pipe inside."""
    model.box("bronze", (-1, -12, -34), (28, -10.6, 162), 2, bevel=.4, stations=2)
    model.box("bronze", (26.6, -10.6, -34), (28, 16, 162), 2, bevel=.4, stations=2)
    model.box("dark", (-1, -12, -35), (28, 16, -33.4), 0, bevel=.3)
    slotted(model, [(.4, 15.8, -35), (27.6, 15.8, -35), (27.6, -11.8, -35), (.4, -11.8, -35)], np.array((0, 0, -1)), 3.4, .8)
    for z in (-32, 16, 64, 112, 160):
        model.box("dark", (-.4, -12.6, z - 1.5), (28.6, -10, z + 1.5), 0, bevel=.4)
        model.box("dark", (26, -10, z - 1.5), (28.6, 16.4, z + 1.5), 1, bevel=.4)
    joints = np.linspace(-33, 161, 5)
    for low, high in zip(joints, joints[1:]):
        model.box("bronze", (12.8, -3.2, low), (23.2, 7.2, high), 2, bevel=1.4, stations=1)
        model.box("dark", (12, -4, high - 5), (24, 8, high), 2, bevel=.6)
        model.rivets("bronze", [(18 + x, 8, high - 2.5) for x in (-3.8, 3.8)], (0, 1, 0), .8, 1.1)
        model.box("bronze", (0, .4, (low + high) / 2 - 1.6), (13.2, 3.6, (low + high) / 2 + 1.6), 0, bevel=.4)


def table(shell):
    """The observatory's mahogany table: five planks on two plank ends, keyed through its top."""
    model, edges = Joiner(seed=3, vary=.06), np.linspace(-30, 30, 6)
    for low, high in zip(edges, edges[1:]):
        model.box("wood", (-64 + model.rng.uniform(0, .4), low + .08, 20.2), (64 - model.rng.uniform(0, .4), high - .08, 28), 0, bevel=.8, stations=2)
    for x in (-52, 52):
        for low, high in zip(np.linspace(-28.8, 28.8, 4), np.linspace(-28.8, 28.8, 4)[1:]):
            model.box("wood", (x - 3.6, low + .08, -28), (x + 3.6, high - .08, 21), 2, bevel=.6, stations=1, tint=.8)
        for y in (-18, 18):
            model.box("wood", (x - 1.4, y - 4, 27), (x + 1.4, y + 4, 28.35), 1, bevel=.2, tint=.7)
    model.box("wood", (-49, -2, 13), (49, 2, 20.4), 0, bevel=.5, stations=1, tint=.75)
    return model


def quill(shell):
    """A gray goose quill in a small bronze pyramid of an inkwell."""
    model = Joiner(seed=4)
    steps = ((2.9, -13), (3.1, -12.7), (3.1, -11.9), (2.7, -11.6), (1.0, -7.8), (1.0, -7.2), (.6, -7.1))
    model.lay("bronze", loft, stacked(SQUARE, steps), crease=25.0, tile=20.0)
    line = resampled(np.array(((0, 0, -9), (-.15, 0, -4), (.1, .1, 1), (.75, .1, 6), (1.0, 0, 10), (-.6, -.1, 13.6))), 20)
    model.add("quill", sweep(line, np.linspace(.17, .05, 20), 6, (1.0, 8.0)))
    t, side = np.linspace(0, 1, 20)[3:], np.linspace(-1, 1, 9)
    wide = 2.4 * np.interp(t, (.15, .28, .5, .8, 1), (.15, .8, 1, .8, .04))
    ragged = 1 - .22 * (np.sin(t * 61) > .86)[:, None] * (np.abs(side) > .7)
    across = side * wide[:, None] * np.where(side < 0, .85, 1.1) * ragged
    points = line[3:, None] + np.dstack([across, .25 * np.abs(side) ** 1.5 * wide[:, None], .5 * np.abs(across)])
    uv = np.dstack(np.broadcast_arrays((.5 + side / 2)[None], (1 - t)[:, None]))
    for flip in (False, True):
        model.add("vane", sheet(points + (0, .012 if flip else -.012, 0), uv, flip))
    return model


def ivy(shell):
    """The potted ivy: a leaf where the source has each of its green facets, on stems that branch up from the soil to them."""
    model, rng, middle = Joiner(seed=5), np.random.default_rng(5), np.array((-15, 3, 0))
    pot = ((-67, .02), (-67, 7.0), (-66.4, 7.5), (-54.4, 10.4), (-54.2, 11.2), (-53.8, 11.8), (-49.6, 12.2), (-49, 11.9), (-49.1, 10.9), (-51, 10.2))
    model.add("clay", lathe(middle, (0, 0, 1), pot, 24, (3.0, 24.0)))
    model.add("soil", lathe(middle, (0, 0, 1), ((-51, 10.4), (-50.4, 8), (-49.8, 4), (-49.6, .02)), 16, (2.0, 20.0)))
    leaves = [(skin, shell.points[face].mean(0)) for skin, pages in GREENS.items() for face in shell.faces[np.isin(shell.page, pages)]]
    stems = grown(np.array([spot for _, spot in leaves]), middle + (0, 0, -50))
    for start, end, thick in stems:
        bow = np.cross(end - start, (0, 1, 0)) * .12 * rng.uniform(-1, 1) + (0, rng.uniform(-.8, .8), 0)
        path = resampled(np.array([start, (start + end) / 2 + bow, end]), 6)
        model.add("stem", sweep(path, np.linspace(thick, thick * .85, 6), 6, (1.0, 12.0)))
    joins = np.array([start for start, _, _ in stems])
    for skin, spot in leaves:
        root = joins[np.linalg.norm(joins - spot, axis=1).argmin()]
        model.add(skin, leaf_rows(heart(spot, root, rng), 8, 5, .14, .05), rng.uniform(.85, 1.1))
    return model


def grown(spots, root):
    """(start, end, thickness) of stems joining every spot to the nearest place already grown, from `root` upward."""
    joined, left, stems = [root], list(range(len(spots))), []
    while left:
        gap = np.linalg.norm(spots[left][:, None] - np.array(joined)[None], axis=2)
        near, far = np.unravel_index(gap.argmin(), gap.shape)
        stems.append((far, len(joined)))
        joined.append(spots[left.pop(near)])
    carried = np.ones(len(joined))
    for start, end in stems[::-1]:
        carried[start] += carried[end]
    return [(joined[a], joined[b], .16 + .075 * carried[b] ** .5) for a, b in stems]


def heart(spot, root, rng):
    """A heart-shaped ivy leaf hanging at `spot`, turned away from the stem at `root`."""
    long, wide = rng.uniform(8.5, 11), rng.uniform(3.4, 4.4)
    away = unit((spot - root) * (1, 1, 0) + (.01, 0, 0))
    way = unit(away + rng.uniform(-1, 1, 3) * (1.5, 2.5, 0) + (0, 0, -.9 - .6 * rng.uniform()))
    out = np.array((rng.uniform(-.6, .6), rng.choice((-1, 1)), .9))
    face = unit(out - way * (out @ way))
    side, t = np.cross(face, way), np.linspace(0, 1, 8)
    reach = wide * np.interp(t, (0, .06, .25, .5, .8, 1), (0, .75, 1, .78, .32, 0))
    middle = spot - way * long * .45 + np.outer(t * long, way) - np.outer(1.4 * t ** 2, face)
    rim = middle + np.outer(np.interp(t, (0, .15, 1), (0, -1.1, 0)), way)
    return Leaf(rim - reach[:, None] * side, rim + reach[:, None] * side, middle, face)


def rod(model, foot, joints, thick):
    """An upright round bronze rod from joint to joint, a dark collar at the top of each length."""
    way = (0, 0, 1)
    for low, high in zip(joints, joints[1:]):
        model.add("bronze", lathe(foot, way, ((low, thick), (high, thick)), 12, (.6, 40.0)))
        collar = ((high - 2.4, thick * .97), (high - 2.1, thick * 1.36), (high - .1, thick * 1.36), (high + .2, thick * .97))
        model.add("dark", lathe(foot, way, collar, 12, (.8, 40.0)))
    top = joints[-1]
    model.add("bronze", lathe(foot, way, ((top - .2, thick), (top + .5, thick * 1.45), (top + 1.8, thick * 1.5), (top + 2.7, thick), (top + 3, .02)), 12, (.6, 30.0)))


def chained_post(shell):
    """The tall chained post: a jointed bronze rod out of a weighted foot with a panel on every side."""
    model, foot = Joiner(seed=6), (-.5, -.5, 0)
    model.lay("dark", loft, stacked(SQUARE, ((13.2, -108), (13.2, -107), (9.3, -84.6), (8.6, -84))), crease=25.0)
    for number in range(4):
        a, b = SQUARE[number], SQUARE[(number + 1) % 4]
        side = np.array([(*a * 13.4, -107.6), (*b * 13.4, -107.6), (*b * 9.5, -84.4), (*a * 9.5, -84.4)])
        framed(model, side, unit(np.cross(side[1] - side[0], side[2] - side[1])), 3.4, .8)
    model.add("bronze", lathe(foot, (0, 0, 1), ((-84.4, 4.4), (-83, 4.4), (-82, 3.2), (-80, 2.6), (-79, 1.75)), 14, (1.0, 30.0)))
    rod(model, foot, np.linspace(-80, 107, 8), 1.45)
    return model


def swag(shell):
    """The bronze chain hung between two posts."""
    model = Joiner(seed=7)
    line = resampled(np.array(((0, -103, 2.4), (0, -57.5, -25.5), (0, 4, -37), (0, 66, -24.5), (0, 106, 2.4)), float), 200)
    reach, thick, places = 4.0, .62, np.r_[0, np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))]
    turn, count = np.linspace(0, 2 * np.pi, 13), int(round(places[-1] / (2 * reach - 2.3 * thick)))
    for number, at in enumerate(np.linspace(reach * .6, places[-1] - reach * .6, count)):
        spot, ahead, behind = (np.array([np.interp(at + d, places, line[:, i]) for i in range(3)]) for d in (0, 2, -2))
        way = unit(ahead - behind)
        side = np.array((1.0, 0, 0)) if number % 2 else np.cross(way, (1, 0, 0))
        bend = np.sign(np.sin(turn)) * np.abs(np.sin(turn)) ** .7
        model.add("bronze", sweep(spot + np.outer(reach * np.cos(turn), way) + np.outer(1.9 * bend, side), thick, 6, (.2, 30.0)), 1 + model.rng.uniform(-.1, .1))
    return model


def stand(shell):
    """The four-footed stand: tapering bronze feet let into a round boss, and a jointed upright."""
    model, up = Joiner(seed=8), np.array((0, 0, 1.0))
    flat = np.array(((5, -3.6), (45.5, -7.6), (51.5, 0), (45.5, 7.6), (5, 3.6)))
    for turn in np.arange(4) * np.pi / 2:
        way, side = np.array((np.cos(turn), np.sin(turn), 0)), np.array((-np.sin(turn), np.cos(turn), 0))
        corners = np.outer(flat[:, 0], way) + np.outer(flat[:, 1], side)
        model.lay("dark", loft, [corners + up * z for z in (-2, 1.2)], crease=20.0)
        plate(model, "bronze", shrunk_to(corners, .9) + up * 1.2, up, .8, .4)
        model.rivets("bronze", [way * a + up * 2 for a in (12, 44)], up, 1.0, 1.1)
    model.add("bronze", lathe((0, 0, 0), up, ((-2, .02), (-2, 8), (1.6, 8), (2.6, 7), (3.2, 5.2), (4.6, 4.4), (6.4, 3.6), (7.4, 3.2)), 20, (2.0, 40.0)))
    rod(model, (0, 1, 0), np.linspace(7, 139, 5), 2.6)
    return model


def shrunk_to(corners, share):
    """An outline drawn in about its middle to `share` of its size."""
    return corners.mean(0) + (corners - corners.mean(0)) * share


def vane(size=256):
    """A feather's vane: fine barbs slanting off a pale shaft."""
    y, x = np.mgrid[:size, :size] / size
    out = np.abs(x - .5)
    barb = np.sin((y + .5 * out) * 420 + 2 * noise((size, size), (6, 6), 3, 1))
    tone = .62 + .07 * barb + .06 * noise((size, size), (9, 3), 4, 2) + .2 * np.exp(-out / .03)
    return Skin(np.clip(tone[..., None] * np.array((.90, .92, 1.06)), 0, 1), 1.2 * barb, np.full((size, size), .2, np.float32))


SKINS = {"bronze": partial(material, BRONZE, (128, 74, 16), 1, 512, .3), "dark": partial(material, BRONZE, (60, 38, 16), 2, 512, .3),
         "black": partial(material, BRONZE, (14, 11, 8), 3, 128), "wood": partial(material, FINE, (92, 40, 24), 4), "vane": vane, "quill": partial(material, CLAY, (200, 190, 160), 5, 128),
         "clay": partial(patchy, CLAY, (172, 92, 66), (((196, 150, 124), .22, .5), ((70, 66, 40), .12, .6)), 6, 512, .4), "soil": partial(material, CLAY, (44, 33, 21), 7, 256, .5),
         "stem": partial(stem_skin, (84, 78, 40), 8), "ivy_light": partial(leaf_skin, "21965e", ("LeafSet017", 0, 0, .3), 9, (512, 512)), "ivy": partial(leaf_skin, "186942", ("LeafSet017", 2, 0, .3), 10, (512, 512)),
         "ivy_dark": partial(leaf_skin, "135234", ("LeafSet017", 2, 0, .3), 11, (512, 512))}
METAL, GREEN = Look(glossiness=45, specular=.8, mirror=.4), Look(glossiness=30, specular=.4, through=3.0)
LOOKS = {"bronze": METAL, "dark": METAL, "black": Look(), "wood": Look(glossiness=35, specular=.5), "vane": Look(glossiness=20, specular=.2), **dict.fromkeys(GREENS, GREEN)}
MODELS = {"ob_ers07": canister, "ob_ers09": guide, "ob_ers01": table, "ob_ers02": quill, "ob_ers00": ivy, "ob_ers10": chained_post, "ob_ers08": swag, "ob_ers06": stand}
FAMILY = Family("observatory_goods", MODELS, SKINS, LOOKS, reach=3.0, shade=.35, thin=.15)

if __name__ == "__main__":
    run(FAMILY, __doc__)
