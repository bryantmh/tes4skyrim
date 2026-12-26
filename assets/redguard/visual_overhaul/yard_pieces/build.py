"""Build the odd pieces of shop, bell tower and yard: heaps of aloe leaves and feathers, the parrot's perch, the bell's rings and
board, the chandelier rope, palace trusses and posts, the works' well, and the campfire's ring of stones."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import house, settled
from catacomb_rooms.pages import borrowed
from creatures.coats import feather as vane, horn
from creatures.forms import body, feather, mix, ramp
from joinery import Joiner, material
import palace.build as palace
from palace_halls.pages import ROOFS, SKINS as HALLS
from parts import lathe, sweep
from refine import crosses, unit
from remodel import Family, Look, run
import rigging.build as rigging
from rigging.build import rope
from scans import Stuff, surface
from setpiece import add_faces

OAK = Stuff("Wood067", .8, relief=2.4, contrast=1.1, gloss=.22, hue=.25)
OLD = Stuff("Wood067", .8, relief=3.4, contrast=1.3, gloss=.12, hue=.35, turn=90.0)
PEEL = Stuff("Concrete034", .5, relief=.35, contrast=.35, gloss=.45, hue=.25)
STONE = Stuff("Rock030", .7, relief=3.0, contrast=1.1, gloss=.12, hue=.3)
ASH = Stuff("Ground048", .7, relief=3.6, contrast=1.3, gloss=.05, hue=.2)
#: Canah feathers in the colors the source paints: how many of ten, from the quill, to the tip.
CANAH = ((5, (.82, .06, .05), (.60, .03, .10)), (2, (.80, .05, .05), (.88, .52, .10)), (1, (.92, .60, .14), (.62, .30, .06)), (2, (.10, .10, .62), (.04, .05, .28)))
QUILL, LEAF, RIM = (.62, .64, .72), (.20, .46, .20), (.66, .66, .16)
SKINS = {"61_4": partial(surface, "61_4", OAK, blur=2.0), "44_4": partial(surface, "44_4", OLD, scale=16, blur=1.4), "44_1": partial(surface, "44_1", OLD, blur=1.4, joints=1.6), **{page: partial(surface, page, OLD, scale=32, blur=1.4) for page in ("134_4", "134_5")},
         "127_1": partial(surface, "127_1", OAK, blur=2.4), "132_0": palace.SKINS["132_0"], "132_1": partial(borrowed, "town/pages.py", "132_1"), "16_1": partial(surface, "16_1", OAK, blur=1.6), "111_6": HALLS["111_6"], "302_43": partial(surface, "302_43", STONE, scale=16, blur=3.0),
         "333_3": partial(surface, "333_3", ASH, scale=16, blur=1.6), "rope": rigging.SKINS["rope"], "iron": rigging.SKINS["iron"], "perch": partial(material, OAK, (92, 72, 50), 3, 512), "slab": partial(material, OAK, (60, 52, 40), 4, 512),
         "heart": partial(material, ASH, (26, 34, 14), 5, 512), "aloe": partial(material, PEEL, (226, 232, 214), 6, 512), "vane": vane, "quill": horn}


def heaped(shell, apart, rng, most=900):
    """Places over the top and sides of a heap at least `apart` from each other, with the way out of each: (spots, ways)."""
    normal = crosses(shell.points, shell.faces)
    area = np.linalg.norm(normal, axis=1) * (normal[:, 2] > -.1 * np.linalg.norm(normal, axis=1))
    pick = rng.choice(len(area), most, p=area / area.sum())
    share = np.sqrt(rng.random((most, 1))), rng.random((most, 1))
    corner = shell.points[shell.faces[pick]]
    tried = corner[:, 0] * (1 - share[0]) + corner[:, 1] * share[0] * (1 - share[1]) + corner[:, 2] * share[0] * share[1]
    kept = []
    for number, spot in enumerate(tried):
        if all(np.linalg.norm(spot - tried[other]) > apart for other in kept):
            kept.append(number)
    return tried[kept], unit(normal[pick[kept]])


def core(shell, skin, inward):
    """The heap's dark middle, `inward` under its goods."""
    model = Joiner(seed=5, vary=.14)
    low, high = shell.points.min(0), shell.points.max(0)
    sunk = (low + high) / 2 + (shell.points - (low + high) / 2) * (1 - inward / (high - low) * 2)
    shell.points = np.column_stack([sunk[:, :2], np.maximum(shell.points[:, 2] - inward, low[2] + .1)])
    shell.page = np.full(len(shell.page), skin)
    add_faces(model, shell.split(20), 40, .1)
    return model


def strewn(spots, ways, rng, lift):
    """Per spot of a heap: where a thing lies, the way it points along the heap, and the way out."""
    for spot, way in zip(spots, ways):
        along = unit(np.cross(way, rng.normal(size=3)))
        yield spot + way * rng.uniform(*lift), unit(along + way * rng.uniform(-.12, .3)), way


def aloe(shell):
    """A heap of cut aloe: thick leaves, hollowed above, running to a point, with small teeth down both edges."""
    shell, rng = settled(shell), np.random.default_rng(3)
    model = core(shell, "heart", 1.6)
    low, high = shell.points.min(0) - .4, shell.points.max(0) + 2.2
    for spot, along, way in strewn(*heaped(shell, 2.0, rng, 2600), rng, (-.5, 1.1)):
        long, wide, across = rng.uniform(5.5, 8.5), rng.uniform(1.0, 1.45), unit(np.cross(along, way))
        steps = np.linspace(-1, 1, 7)
        curve = np.outer((1 - steps ** 2) * rng.uniform(.4, 1.5), way) + np.outer(steps ** 2 * rng.uniform(-1.2, 1.2), across)
        path = np.clip(spot + np.outer(steps * long, along) + curve, low, high)
        half = wide * np.array((.62, .95, 1.0, .88, .66, .36, .03))
        rows = body(np.column_stack([path, half, half * .16, half * .5]), 9, 6, up=way, tile=(1.0, 14.0))
        edge = np.abs((rows[:, :3] - spot) @ across) / wide
        model.add("aloe", rows, mix(LEAF, RIM, .55 * ramp(.62, 1.0, edge)) * rng.uniform(.72, 1.15))
        for step in (1, 3, 5):
            for side in (-1, 1):
                root = path[step] + across * side * half[step] * .9
                tooth = np.array([root, root + across * side * .42 + along * .22])
                model.add("aloe", sweep(tooth, np.array((.16, .02)), 3, (.2, 8.0)), RIM)
    return model


def feathers(shell):
    """A heap of canah feathers: red, a few gold and blue, lying every way with their gray quills showing."""
    shell, rng = settled(shell), np.random.default_rng(4)
    model = core(shell, "heart", 1.8)
    low, high = shell.points.min(0) - .4, shell.points.max(0) + 2.4
    kinds = np.repeat(np.arange(len(CANAH)), [kind[0] for kind in CANAH])
    for spot, along, way in strewn(*heaped(shell, 1.9, rng, 2600), rng, (-.3, 1.0)):
        long, (_, near, far) = rng.uniform(4.2, 6.6), CANAH[rng.choice(kinds)]
        root, tip = np.clip([spot - along * long, spot + along * long], low, high)
        rows = feather(root, tip, rng.uniform(2.3, 3.2), way, rng.uniform(-.02, .10), 8, rng.uniform(-.14, .14))
        rows[:, :3] = np.clip(rows[:, :3], low, high)
        model.add("vane", rows, mix(near, far, ramp(.35, .85, rows[:, 7])) * rng.uniform(.75, 1.15))
        shaft = np.clip([root - along * 1.7, root + along * .4, root + (tip - root) * .45 + way * .1], low, high)
        model.add("quill", sweep(shaft, np.array((.10, .15, .07)), 4, (.2, 8.0)), QUILL)
    return model


def perch(shell):
    """The parrot's perch: a turned post on a square foot, with a round bar worn thin in the middle."""
    model = Joiner(seed=2)
    model.add("slab", lathe((0, -13, 0), (0, 1, 0), ((0, .05), (0, 8.0), (1.0, 8.0), (1.5, 7.2), (3.0, 2.4), (3.0, .05)), 4, (1.0, 40.0)))
    model.add("perch", lathe((0, -10.2, 0), (0, 1, 0), ((0, 2.2), (1.0, 2.2), (1.8, 1.4), (4, 1.7), (12, 1.5), (18.5, 1.25), (19.4, 1.9), (20.6, 1.9), (21.4, 1.2)), 12, (1.0, 30.0)))
    model.add("perch", lathe((0, 11.6, -12), (0, 0, 1), ((0, .1), (0, 1.3), (.6, 1.7), (1.8, 1.5), (12, 1.3), (22.2, 1.5), (23.4, 1.7), (24, 1.3), (24, .1)), 10, (1.0, 30.0)))
    return model


def ring(shell):
    """The bell's forged iron ring, six-sided as the source has it."""
    model = Joiner(seed=3)
    rows = lathe((0, 0, 0), (0, 0, 1), ((-1.7, 3.0), (-2, 3.3), (-2, 7.6), (-1.7, 8.0), (1.7, 8.0), (2, 7.6), (2, 3.3), (1.7, 3.0), (-1.7, 3.0)), 6, (1.0, 48.0))
    turn = np.array(((.75 ** .5, -.5, 0), (.5, .75 ** .5, 0), (0, 0, 1)))
    rows[:, :3], rows[:, 3:6] = rows[:, :3] @ turn, rows[:, 3:6] @ turn
    model.add("iron", rows, .7)
    return model


def cable(shell):
    """The great chandelier's rope, its end opened into a bound tassel."""
    model, (low, high) = Joiner(seed=4), (shell.points[:, 2].min(), shell.points[:, 2].max())
    rope(model, [(0, 0, z) for z in np.linspace(low + 17, high, 8)], 7.4, 10)
    for number, t in enumerate(np.linspace(0, 2 * np.pi, 14, endpoint=False)):
        out = np.array((np.cos(t), np.sin(t), 0))
        path = [out * r + (0, 0, z) for r, z in ((5.6, low + 22), (6.4, low + 15), (8.4, low + 7), (10.6, low + .4 * (number % 3)))]
        rope(model, path, 1.9, 5, .9 + .02 * (number % 5))
    model.add("rope", lathe((0, 0, low + 16), (0, 0, 1), ((-2.6, 7.6), (-2, 8.8), (0, 9.2), (2, 8.8), (2.6, 7.6)), 16, (2.0, 30.0)), .85)
    return model


def board(shell):
    """The bell ringers' board, a nail through each end."""
    model, wood = Joiner(seed=6), WOODEN(shell)
    for skin, rows in wood.rows.items():
        model.rows.setdefault(skin, []).extend(rows)
    model.rivets("iron", [(x, y, -3.9) for x, y in ((0, 58), (-2, -54))], (0, 0, -1), 1.3)
    model.rivets("iron", [(x, y, 3.9) for x, y in ((0, 58), (-2, -54))], (0, 0, 1), 1.3)
    return model


WOODEN = partial(house, skins=SKINS, deep=0.0, wear=.16)
MODELS = {"gr_bin1": aloe, "gr_bin4": feathers, "perch": perch, "bt_ring": ring, "bt_board": board, "plchnrpe": cable, "campfire": partial(house, skins=SKINS, crease=46, deep=3.0, wear=.3),
          "pewell00": partial(house, skins=SKINS, roofs={"111_6": ROOFS["111_6"]}, crease=46, deep=0.0, wear=.12),
          **dict.fromkeys(("cg_box", "piswamsp", "2x4", "pirafter", "pirlpost", "pirlpst2"), WOODEN)}
WAXED, ROUGH = Look(True, glossiness=50, specular=.5), Look(True, glossiness=22, specular=.35)
LOOKS = {page: ROUGH for page in SKINS} | {"aloe": WAXED, "vane": Look(True, 18, .25), "quill": WAXED} | dict.fromkeys(("302_43", "333_3"), Look(True, glossiness=10, specular=.15)) | {
    page: rigging.FAMILY.looks[page] for page in ("iron", "rope")}
FAMILY = Family("yard_pieces", MODELS, SKINS, LOOKS, reach=16.0, shade=.65)

if __name__ == "__main__":
    run(FAMILY, __doc__)
