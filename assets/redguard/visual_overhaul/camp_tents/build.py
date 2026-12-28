"""Build the camps' tent: weathered canvas that sags between its seams, roped edges, and an awning on lashed poles."""
from dataclasses import replace
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import settled
from joinery import Joiner, material
from parts import lay_rail, sweep
from remodel import Family, Look, run
from scans import Stuff, surface
from setpiece import add_faces, arrises

CANVAS, WOOD = Stuff("Fabric036", 1.2, relief=2.6, contrast=1.7, gloss=.06, hue=.3), Stuff("Wood062", .7, relief=2.6, contrast=1.1, gloss=.12)
#: The upright through the tent's middle, where the awning begins, and where it ends at its poles.
CENTER, ROOT, END = np.array((0.0, 32.0)), -30.0, -157.0
#: The poles: foot, head and radius.
POLES = (((-50, -147, -128), (-42, -155, 17.5), 2.3), ((50, -147, -128), (42, -155, 17.5), 2.3), ((0, 31, -128), (0, 31, 60), 3.6))


def slack(points):
    """The canvas's `points` as it hangs: drawn in between its seams, rippled, its awning sagging; the hem on the ground stays."""
    out, away = points.copy(), points[:, :2] - CENTER
    around, high = np.arctan2(away[:, 1], away[:, 0]), np.clip((points[:, 2] + 128) / 30, 0, 1) * np.clip((126 - points[:, 2]) / 40, 0, 1)
    tent = points[:, 1] > ROOT
    draw = -3.2 * np.sin(3 * around) ** 2 + 1.1 * np.sin(17 * around + .03 * points[:, 2]) + .8 * np.sin(29 * around - .05 * points[:, 2] + 1)
    out[:, :2] += (tent * high * draw)[:, None] * away / np.maximum(np.linalg.norm(away, axis=1, keepdims=True), 1)
    along = np.clip((points[:, 1] - END) / (ROOT - END), 0, 1)
    out[:, 2] -= ~tent * np.sin(np.pi * along) * (7.0 + 1.2 * np.sin(.21 * points[:, 0] + .05 * points[:, 1]))
    return out


def tent(shell):
    """The tent: hanging canvas, ropes sewn into its seams, and round poles with their lashings."""
    model, cloth = Joiner(seed=1), settled(shell).on("333_0").split(15)
    cloth = replace(cloth, points=slack(cloth.points))
    add_faces(model, cloth, 50)
    seams = [line for line in arrises(shell, ("333_0",), 30, 30, 1.0) if np.linalg.norm(line[-1] - line[0]) > 30]
    for line in seams:
        steps = np.linspace(0, 1, 13)[:, None]
        lay_rail(model, "cord", [slack(line[0] + steps * (line[-1] - line[0]))], .9, 20, 12)
    for number, (foot, head, radius) in enumerate(POLES):
        path = np.linspace(foot, head, 9) + np.random.default_rng(number).uniform(-.5, .5, (9, 3)) * np.array((1, 1, 0)) * (np.abs(np.linspace(-1, 1, 9)) < 1)[:, None]
        model.add("132_2", sweep(path, radius * np.linspace(1.08, .9, 9), 9, (.4, 60.0)), .9 + .1 * number)
        coil, reach = np.linspace(0, 2 * np.pi * 5, 41), radius * .95
        model.add("cord", sweep(np.array(head) + np.column_stack([reach * np.cos(coil), reach * np.sin(coil), -10 + .9 * coil / np.pi]), .45, 5, (.1, 20.0)))
    return model


SKINS = {"333_0": partial(surface, "333_0", CANVAS, blur=1.4, form=1.0), "132_2": partial(material, WOOD, (104, 78, 50), 2, 512),
         "cord": partial(material, Stuff("Fabric030", .5, relief=1.2, contrast=.8, gloss=.1), (112, 94, 66), 5, 256)}
FAMILY = Family("camp_tents", {"camp1": tent}, SKINS, {"333_0": Look(True, glossiness=8, specular=.08), "132_2": Look(glossiness=12, specular=.15), "cord": Look(glossiness=8, specular=.1)},
                reach=40.0, shade=.6)

if __name__ == "__main__":
    run(FAMILY, __doc__)
