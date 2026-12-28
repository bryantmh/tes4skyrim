"""Build the palace pools' basins: sandstone rims with a carved course of small stones near their foot, over a paved floor."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import settled
from joinery import material
from relief import Layer, box, carved, emboss, every
from refine import unit
from remodel import Family, Look, Model, run
from scans import Stuff
from setpiece import add_faces, boxed

SAND = Stuff("Concrete034", .8, relief=1.6, contrast=.75, gloss=.18, hue=.1)
ROUGH = Stuff("Rock030", relief=3.0, contrast=1.0, gloss=.14, hue=.2)
#: The sixteen small stones the page draws in its sunk course, each a little off the last, and the rough stone below it.
STONES = every(*(box(8 * i + .5 + .3 * (i % 3), 106 + .3 * (i % 2), 8 * i + 7.4 - .4 * (i % 2), 113 - .4 * (i % 4 == 1), 1.6) for i in range(16)))
LAYERS = (Layer(STONES, .8, SAND, (142, 104, 66), 9.0, 7.0, wear=.5), Layer(box(-5, 104, 133, 115), -3.4, ROUGH, (100, 70, 40), 7.0),
          Layer(box(-5, 115, 133, 140), 1.6, ROUGH, (120, 88, 54), 6.0))


def rim_page():
    """The basins' sandstone, smooth above the carved course and rough under it."""
    return carved("66_5", SAND, LAYERS, (140, 104, 66), seed=3)


def wall_foot(rim, floor):
    """The wall between the rim's inner lip and the floor, which the source leaves open."""
    low, middle, rows = floor.points[:, 2].min(), floor.points.mean(0), []
    for start, end in rim.points[rim.open_edges()]:
        if low + 4 < start[2] < low + 40 and abs(start[2] - end[2]) < 1:
            way = unit(np.cross(end - start, (0, 0, 1)))
            start, end, way = (start, end, way) if way @ (middle - start) > 0 else (end, start, -way)
            corners = np.array((start, end, end, start)) - np.outer((0, 0, 1, 1), (0, 0, start[2] - low + 1))
            uv = np.column_stack([(corners - start) @ unit(end - start), start[2] - corners[:, 2]]) / 256
            quad = np.column_stack([corners, np.tile(way, (4, 1)), uv])
            rows.append(quad[[0, 2, 1, 0, 3, 2]])
    return np.concatenate(rows)


def basin(shell):
    """A quarter of a pool: its rim carved, its floor plain sandstone, without the hidden faces under it."""
    level = np.ptp(shell.points[shell.faces][..., 2], axis=1) < 1
    model, shell = Model(), settled(shell.pick(~level | (shell.page == "66_5")))
    level = np.ptp(shell.points[shell.faces][..., 2], axis=1) < 1
    floor = shell.page != "66_5"
    floor |= level & (shell.points[shell.faces][..., 2].min(1) < shell.points[:, 2].min() + 1)
    model.add("floor", wall_foot(shell.pick(~floor), shell.pick(floor)))
    emboss(model, shell.pick(~floor), "66_5", LAYERS, 8.0, limit=(8, 4, 3, 3))
    add_faces(model, boxed(shell.pick(floor), np.unique(shell.page), "floor").split(128), 30, .05)
    return model


SKINS = {"66_5": rim_page, "floor": partial(material, SAND, (128, 96, 62), 1)}
FAMILY = Family("pool_basins", {"plpool": basin, "plpool2": basin}, SKINS, dict.fromkeys(SKINS, Look(True, glossiness=22, specular=.3)), reach=40.0, shade=.55, thin=(2, 2, 2, 2))

if __name__ == "__main__":
    run(FAMILY, __doc__)
