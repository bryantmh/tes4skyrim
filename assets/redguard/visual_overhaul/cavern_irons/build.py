"""Build the caverns' four rusted torch holders, their stone fire bowl, and the observatory's red foot plate."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import settled
from dwarven_plates import BRONZE, plate
from joinery import Joiner, material, rivet
from parts import sheet
from remodel import Family, Look, Model, run
from scans import Stuff
from setpiece import add_faces, boxed
from skins import noise

RUST = Stuff("Rust004", .35, relief=1.2, contrast=1.5, gloss=.22, hue=.6)
ROCK = Stuff("Rock030", .4, relief=2.8, contrast=1.1, gloss=.12, hue=.25)


def forged(shell, longest=2.4):
    """A hand-forged holder: the source's bar and ring rounded, its faces pitted and hammered."""
    model, shell = Model(), boxed(settled(shell), tuple(np.unique(shell.page)), "rust", 40.0)
    fine = shell.rounded(52, .7, longest, .15).softened(3, .5, 35)
    rough = noise((256, 256), (4, 4), 2, 7)
    spots = fine.points[fine.faces].reshape(-1, 3)
    at = ((spots[:, :2] + spots[:, 2:] * .7) * 5).astype(int) % 256
    add_faces(model, fine.displaced(.16 * rough[at[:, 0], at[:, 1]]), 55, .08)
    return model


def fire_bowl(shell):
    """A bowl chipped out of rock, hollowed for the coals, its rim broken and black."""
    model, turn = Model(), np.linspace(0, 2 * np.pi, 25)
    chips = 1 + .05 * np.sin(6 * turn + .4) + .035 * np.sin(11 * turn + 2) + .02 * np.sin(17 * turn)
    six = 1 / np.cos((turn + np.pi / 6) % (np.pi / 3) - np.pi / 6) ** .5
    rows = []
    for z, wide, rough in ((-4.0, .05, 0), (-4.0, 5.2, .6), (-3.2, 6.9, 1), (-1.2, 8.6, 1), (.8, 9.8, 1), (2.8, 10.5, 1), (3.7, 10.5, 1.2), (4.1, 9.7, 1.2), (3.7, 8.7, 1), (2.6, 7.6, .8), (1.5, 5.2, .5), (1.1, .05, 0)):
        round_ = wide * (1 + (chips * six / six.mean() - 1) * rough)
        rows.append(np.column_stack([round_ * np.cos(turn), round_ * np.sin(turn), z + .28 * rough * np.sin(5 * turn + z)]))
    spots = np.array(rows)
    spots[:, -1] = spots[:, 0]
    long = np.r_[0, np.cumsum(np.linalg.norm(np.diff(spots[:, 0], axis=0), axis=1))]
    uv = np.dstack(np.broadcast_arrays(turn[None] / np.pi, long[:, None] / 24))
    for first, last, skin in ((0, 8, "rock"), (7, 12, "soot")):
        model.add(skin, sheet(spots[first:last], uv[first:last], flip=True))
    return model


def foot_plate(shell):
    """The hexagonal plate: a red field in a bronze rim, crossed by two pairs of dark bars, riveted at its corners."""
    model = Joiner(seed=4, vary=.05)
    corners = np.array(((0, -84), (72, -42), (72, 42), (0, 84), (-72, 42), (-72, -42)), float)
    up = np.array((0, 0, 1.0))
    ring = np.column_stack([corners, np.zeros(6)])
    for look in (1, -1):
        way = up * look
        plate(model, "red", ring * .94, way, 4.4, .3)
        for i in range(6):
            j = (i + 1) % 6
            plate(model, "bronze", [ring[i], ring[j], ring[j] * .93, ring[i] * .93], way, 6.0, 1.0)
            model.add("bronze", rivet(ring[i] * .965 + way * 5.8, way, 1.8, 8), 1.15)
        for y in (-38, 0, 38):
            plate(model, "bar", [(-62, y - 7, 0), (62, y - 7, 0), (62, y + 7, 0), (-62, y + 7, 0)], way, 5.0, .4)
    return model


SKINS = {"rust": partial(material, RUST, (92, 60, 46), 1), "rock": partial(material, ROCK, (112, 101, 80), 2), "soot": partial(material, ROCK, (34, 31, 27), 3, 512),
         "bronze": partial(material, BRONZE, (128, 80, 20), 4, 512, .3), "red": partial(material, BRONZE, (150, 30, 12), 5, 1024, .35), "bar": partial(material, BRONZE, (66, 16, 8), 6, 512, .3)}
IRON, METAL = Look(True, glossiness=22, specular=.45), Look(True, glossiness=50, specular=1.0, mirror=.5)
LOOKS = {"rust": IRON, "rock": Look(glossiness=10, specular=.12), "soot": Look(glossiness=8, specular=.08), **dict.fromkeys(("bronze", "red", "bar"), METAL)}
MODELS = {**dict.fromkeys(("cv_trch1", "cv_trch2", "cv_trch3", "cv_trch4"), forged), "cv_lite8": fire_bowl, "ob_eng21": foot_plate}
FAMILY = Family("cavern_irons", MODELS, SKINS, LOOKS, reach=8.0, shade=.55, thin=(.2, .8, 1.6, 1.5))

if __name__ == "__main__":
    run(FAMILY, __doc__)
