"""Build the dwarven ruins' pillars: red enameled feet, stone shafts in gilded rings, standing, broken off and fallen, and the rubble round them."""
from pathlib import Path
import sys

import numpy as np
from scipy.spatial import ConvexHull

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import settled
import pages
from remodel import Family, Look, Model, run
from relief import broken, emboss
from setpiece import add_faces, boxed

#: The pages that show torn stone or the dirt round a fallen piece.
TORN = ("223_0", "223_1", "237_0")
ROUGH = ("220_1", "230_0", "244_0", "283_6")
FLAT = ("0606c2", "b4705e", "080808", "85c4b7")
NAMES = ("dr_pil1a", "dr_pil1b", "dr_pil1c", "dr_pil1d", "dr_pil2", "dr_pil3a", "dr_pil3b", "dr_pil3c", "dr_pil4b", "dr_pil4c", "dr_pil4d",
         "dr_pil4e", "dr_pil8", "dr_pil8a", "dr_pil8b", "dr_pil8e")
#: Fallen blocks and slabs by kind: how many pieces of each.
RUBBLE = [f"dr_rub{kind}{number}" for kind, numbers in {"a": (1, 2, 3, 4), "b": (1, 2, 3, 4, 5), "c": (1, 2, 3), "d": (2, 3), "e": (1, 2, 3),
                                                        "f": (1, 2, 3, 4), "g": (1, 2, 3), "h": (1, 2, 3, 4, 5, 6)}.items() for number in numbers]


def pillar(shell):
    """One pillar or piece of one: its plates and rings built, its broken faces torn."""
    shell = settled(boxed(shell, FLAT, "223_0"))
    model, torn = pillar_faces(shell), shell.on(*TORN)
    return broken(model, torn.split(12).points, 6.5, 20.0, 13.0) if len(torn.faces) else model


def pillar_faces(shell):
    """The faces of a piece: its carved pages built, the others split and weathered."""
    model = Model()
    for page in np.unique(shell.page):
        if page in pages.LAYERS:
            emboss(model, shell, page, pages.LAYERS[page], 9.0, limit=(12, 5, 3, 3))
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


def scattered(model, ground):
    """`model` with loose stones lying over the gravel of `ground`, the large ones few."""
    rng = np.random.default_rng(len(ground.faces))
    corners = ground.points[ground.faces]
    area = np.linalg.norm(np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]), axis=1)
    for face in rng.choice(len(corners), 60, p=area / area.sum()):
        share = rng.dirichlet((1.4, 1.4, 1.4))
        size = 1.4 + 6 * rng.random() ** 4
        model.add("237_0", stone(share @ corners[face], size, rng), rng.uniform(.6, 1.0))
    return model


def stone(spot, size, rng):
    """A loose stone about `size` across from its middle, sunk a third into the ground at `spot`: a chipped block with its corners off."""
    ways = np.array(np.meshgrid((-1, 0, 1), (-1, 0, 1), (-1, 0, 1))).reshape(3, -1).T
    ways = ways[np.abs(ways).sum(1) > 0] / np.linalg.norm(ways[np.abs(ways).sum(1) > 0], axis=1)[:, None]
    points = ways * rng.uniform(.72, 1.05, (len(ways), 1)) * size * rng.uniform(.6, 1.1, 3)
    hull = ConvexHull(points)
    corners = points[hull.simplices]
    flip = np.einsum("ij,ij->i", np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]), corners.mean(1)) < 0
    corners[flip] = corners[flip][:, ::-1]
    normal = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    normal = np.repeat(normal / np.linalg.norm(normal, axis=1)[:, None], 3, 0)
    flat = corners.reshape(-1, 3)
    return np.column_stack([flat + spot + (0, 0, .3 * size), normal, (flat[:, :2] + flat[:, 2:]) / 60 + rng.random(2)])


METAL, STONE = Look(True, glossiness=45, specular=.9, mirror=.35), Look(True, glossiness=15, specular=.3)
FAMILY = Family("dwarven_ruins", dict.fromkeys(NAMES, pillar) | dict.fromkeys(RUBBLE, rubble), pages.SKINS,
                {page: METAL if page in ("224_1", "224_2", "238_0", "283_4") else STONE for page in pages.SKINS}, reach=60.0, shade=.75, thin=(3, 3, 2, 2.5))

if __name__ == "__main__":
    run(FAMILY, __doc__)
