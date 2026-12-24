"""Build the dwarven ruins' pillars: red enameled feet, stone shafts in gilded rings, standing, broken off and fallen, and the rubble round them."""
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import settled
import pages
from parts import lathe
from remodel import Family, Look, Model, run
from relief import broken, emboss, evened, loose_stone
from setpiece import add_faces, boxed

#: The pages that show torn stone or the dirt round a fallen piece.
TORN = ("223_0", "223_1", "237_0")
ROUGH = ("220_1", "230_0", "244_0", "283_6")
FLAT = ("030d10", "0606c2", "b4705e", "080808", "85c4b7")
NAMES = ("dr_pil1a", "dr_pil1b", "dr_pil1c", "dr_pil1d", "dr_pil2", "dr_pil3a", "dr_pil3b", "dr_pil3c", "dr_pil4b", "dr_pil4c", "dr_pil4d",
         "dr_pil4e", "dr_pil8", "dr_pil8a", "dr_pil8b", "dr_pil8e")
#: Where the shaft's page draws its gilded rings (texels down), and the pages without them.
RINGS = ((3, 9.5), (52.5, 59), (199, 205.5), (248.5, 255))
BARE = pages.LAYERS | {"238_0": tuple(layer for layer in pages.LAYERS["238_0"] if layer.height != 6.0)}
#: Fallen blocks and slabs by kind: how many pieces of each.
RUBBLE = [f"dr_rub{kind}{number}" for kind, numbers in {"a": (1, 2, 3, 4), "b": (1, 2, 3, 4, 5), "c": (1, 2, 3), "d": (2, 3), "e": (1, 2, 3),
                                                        "f": (1, 2, 3, 4), "g": (1, 2, 3), "h": (1, 2, 3, 4, 5, 6)}.items() for number in numbers]


def pillar(shell, layers=pages.LAYERS):
    """One pillar or piece of one: its plates and rings built, its broken faces torn."""
    shell = settled(boxed(shell, FLAT, "223_0"))
    model, torn = pillar_faces(shell, layers), shell.on(*TORN)
    return broken(model, torn.split(12).points, 6.5, 20.0, 13.0) if len(torn.faces) else model


def column(shell):
    """A column outside, whole or broken: built as a pillar, then its eight flat sides bent to a round shaft."""
    model, shaft = evened(pillar(shell, BARE), 26.0), shell.on("238_0")
    spots = shaft.points[np.unique(shaft.faces)]
    out = np.linalg.norm(spots[:, :2], axis=1)
    corner = np.arctan2(*spots[out.argmax(), 1::-1])
    for skin, parts in model.rows.items():
        rows = np.concatenate(parts)
        reach, turn = np.linalg.norm(rows[:, :2], axis=1), np.arctan2(rows[:, 1], rows[:, 0]) - corner
        off = turn % (np.pi / 4) - np.pi / 8
        near = (reach < out.max() + 9) & (np.abs(rows[:, 5]) < .9) & np.isin(skin, ("238_0", "237_0"))
        rows[near, :2] *= (np.cos(off) / np.cos(np.pi / 8))[near, None]
        x, y, cos, sin = rows[near, 3], rows[near, 4], np.cos(off[near]), np.sin(off[near])
        rows[near, 3], rows[near, 4] = x * cos - y * sin, x * sin + y * cos
        model.rows[skin] = [rows]
    return gilded(model, shaft, shell.on(*TORN), out.max())


def gilded(model, shaft, torn, wide):
    """`model` with whole gilded rings turned round its `shaft` where its page draws them, up to where it is `torn`."""
    high, down = shaft.points[shaft.faces][..., 2].ravel(), 256 * shaft.uv[..., 1].ravel()
    slope, start = np.polyfit(down, high, 1)
    top = torn.points[torn.faces][..., 2].min() if len(torn.faces) else high.max()
    for repeat in range(int(down.max() // 256) + 1):
        for first, last in RINGS:
            low, up = sorted(start + slope * (256 * repeat + v) for v in (first, last))
            if low < high.min() - 1 or up > top + 1:
                continue
            third = (up - low) / 4
            rows = lathe((0, 0, 0), (0, 0, 1), ((low, wide - 1), (low, wide + 1.8), (low + third, wide + 3), (up - third, wide + 3), (up, wide + 1.8), (up, wide - 1)), 48, (8.0, 60.0))
            rows[:, 7] = (first + 1 + (rows[:, 2] - low) / (up - low) * (last - first - 2)) / 256
            model.add("238_0", rows)
    return model


def pillar_faces(shell, layers=pages.LAYERS):
    """The faces of a piece: its carved pages built, the others split and weathered."""
    model = Model()
    for page in np.unique(shell.page):
        if page in layers:
            emboss(model, shell, page, layers[page], 9.0, limit=(12, 5, 3, 3))
        else:
            add_faces(model, shell.on(page).split(56), 30)
    return model


def rubble(shell):
    """A fallen block or slab: what is left of its carving, and every broken face torn to its own size."""
    shell = settled(boxed(shell, FLAT, "223_0"))
    model, torn = pillar_faces(shell), shell.on(*TORN, *ROUGH)
    corners = shell.points[shell.faces]
    area = np.linalg.norm(np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]), axis=1).sum() / 2
    amount, longest = np.clip(area ** .5 * .012, 1.6, 6.5), np.clip((area / 700) ** .5, 5.0, 16.0)
    model = broken(model, torn.split(longest).points, amount, 3.2 * amount, longest, 7 * amount + 6)
    return scattered(model, shell.on("237_0")) if (shell.page == "237_0").all() else model


def arch(shell):
    """The gate of rough stone, its gilded shield cut finely."""
    model = pillar(shell.pick(shell.page != "21_3"))
    emboss(model, shell, "21_3", pages.LAYERS["21_3"], 5.0, limit=(4, 2.4, 1.6, 1.6))
    return model


def viaduct(shell):
    """The great fallen bridge, built coarsely for its size: its roundels cut, its slabs torn along their edges."""
    shell, model = settled(boxed(shell, FLAT, "223_0")), Model()
    emboss(model, shell, "283_3", pages.LAYERS["283_3"], 40.0, limit=(30, 14, 8, 8))
    for page in ("220_1", "230_0"):
        add_faces(model, shell.on(page).split(170), 30)
    return broken(model, shell.on(*ROUGH).split(120).points, 9.0, 60.0, 90.0, 180.0)


def scattered(model, ground):
    """`model` with loose stones lying over the gravel of `ground`, the large ones few."""
    rng = np.random.default_rng(len(ground.faces))
    corners = ground.points[ground.faces]
    area = np.linalg.norm(np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]), axis=1)
    for face in rng.choice(len(corners), 60, p=area / area.sum()):
        share = rng.dirichlet((1.4, 1.4, 1.4))
        size = 1.4 + 6 * rng.random() ** 4
        model.add("237_0", loose_stone(share @ corners[face], size, rng), rng.uniform(.6, 1.0))
    return model


METAL, STONE = Look(True, glossiness=45, specular=.9, mirror=.35), Look(True, glossiness=15, specular=.3)
FAMILY = Family("dwarven_ruins", dict.fromkeys(NAMES, pillar) | {f"dr_expl{kind}": column for kind in "abcdef"} | {"dr_arch1": arch, "dr_flr2": pillar, "dr_brg01": viaduct} | dict.fromkeys((*RUBBLE, "dr_pulp1", *(f"dr_blc0{number}" for number in range(1, 7)), "dr_brg03", "dr_brg04", "dr_brg05", "dr_brg06", "dr_brg07"), rubble), pages.SKINS,
                {page: METAL if page in ("21_3", "224_1", "224_2", "238_0", "283_4") else STONE for page in pages.SKINS}, reach=60.0, shade=.75, thin=(3, 3, 2, 2.5))

if __name__ == "__main__":
    run(FAMILY, __doc__)
