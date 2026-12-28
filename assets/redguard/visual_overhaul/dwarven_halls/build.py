"""Build the dwarven halls: red carved rooms, green plated ones, the ribbed dome, the long hall, and the rock shafts over the lava."""
from functools import partial
from pathlib import Path
import re
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import settled
from dwarven_halls import pages
from observatory import plates
from plated import Drawing, carve
from refine import crosses, unit
from relief import broken, loose_stone
from remodel import Family, Look, Model, run
from setpiece import add_faces, boxed

BUILT = {page: pages.houses.FITTINGS[page] for page in ("22_0", "231_1")} | {"21_4": plates.FITTINGS["21_4"]}
DRAWING = Drawing(pages.LAYERS, BUILT)
ROCK, FALLEN = tuple(pages.ROCKS), "223_2"


def closed(shell):
    """`shell` with its flat-colored faces, the dark ends of its passages, drawn as darkness."""
    return settled(boxed(shell, tuple(page for page in np.unique(shell.page) if re.fullmatch("[0-9a-f]{6}", page)), "void"))


def rockfall(model, shell, seed=0):
    """The stones that choke a passage: boulders piled over the faces the source paints with them, on a dark ground."""
    part, rng = shell.on(FALLEN), np.random.default_rng(seed + len(shell.faces))
    if not len(part.faces):
        return
    corners, cross = part.points[part.faces], crosses(part.points, part.faces)
    area, way = np.linalg.norm(cross, axis=1) / 2, unit(cross)
    size = np.clip(np.sqrt(area.sum()) / 11, 9, 34)
    for face in rng.choice(len(corners), int(min(1.5 * area.sum() / size ** 2, 420)), p=area / area.sum()):
        spot = rng.dirichlet((1.1, 1.1, 1.1)) @ corners[face] - .25 * size * way[face]
        model.add("boulder", loose_stone(spot, size * rng.uniform(.55, 1.25), rng), rng.uniform(.55, 1.05))


def room(shell, fineness=22.0, craggy=11.0):
    """A hall: its carved walls, arches and friezes cut, its rock torn and its floors left to walk on."""
    shell, model = closed(shell), Model()
    rockfall(model, shell)
    shell = boxed(shell, (FALLEN,), "223_0")
    wall = unit(crosses(shell.points, shell.faces))[:, 2] < .7
    masonry, torn = shell.pick(~np.isin(shell.page, ROCK)), shell.pick(np.isin(shell.page, ROCK) & wall)
    if len(masonry.faces):
        carve(model, masonry, DRAWING, fineness, tuple(fineness * share for share in (.9, .42, .28, .28)))
    if np.isin(ROCK, shell.page).any():
        add_faces(model, shell.on(*ROCK).split(130), 34)
    if not len(torn.faces):
        return model
    stones = {skin: model.rows.pop(skin) for skin in ("boulder",) if skin in model.rows}
    model = broken(model, torn.split(60).points, craggy, 44.0, 34.0, 170.0)
    model.rows.update(stones)
    return model


def shaft(shell):
    """A room that is mostly rock, or falls far down to the lava: torn more coarsely for its size."""
    return room(shell, 26.0, 15.0)


def slab(shell):
    """A worn block of blue rock."""
    model = Model()
    add_faces(model, settled(boxed(shell, ("0606c2",), "26_0")).split(24).softened(1, .25, 40), 40, .06)
    return model


STONE, METAL = Look(True, glossiness=18, specular=.3), Look(True, glossiness=45, specular=.8, mirror=.3)
SHINING = ("21_3", "21_4", "224_0", "224_1", "224_2", "226_1", "232_0", "234_0", "234_1", "234_3", "238_0", "239_0", "244_0", "246_0", "247_1", "247_3", "247_6", "247_7", "283_4")
LOOKS = {page: METAL if page in SHINING else STONE for page in pages.SKINS} | {"195_0": Look(True, glow=1.4), "222_2": Look(True, glow=.35), **dict.fromkeys(("39_0", "3_1"), Look(True, glossiness=140, specular=1.2, mirror=.4))}
ROOMS = (0, 2, 5, 6, 7, 9, 10, 11, 14, 15, 17, 18, 19, 20, 21)
MODELS = {**{f"dr_int{number:02}": room for number in ROOMS}, **{f"dr_int{number:02}": shaft for number in (1, 3, 4, 8, 12, 13)}, "dr_hall1": partial(room, fineness=12.0), "dr_step2": partial(room, fineness=10.0), "dr_expad": slab}
FAMILY = Family("dwarven_halls", MODELS, pages.SKINS, LOOKS, reach=140.0, shade=.55, thin=(8, 6, 4, 4))

if __name__ == "__main__":
    run(FAMILY, __doc__)
