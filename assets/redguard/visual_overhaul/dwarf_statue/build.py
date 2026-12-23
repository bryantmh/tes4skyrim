"""Build the observatory's dwarven armor: the figure, its three arms and its sword, sculpted from the source models."""
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

import arms
import body
from cage_sculpt import smoothstep
import head
from statue import Statue, run


def body_tones(points):
    """(cloth, gold, shade) of the figure: leather at the waist, thighs and neck flaps under gilded plates."""
    x, _, z = points.T
    out = np.zeros((len(points), 3))
    waist = smoothstep(29, 32, z) * smoothstep(56, 53, z)
    flaps = smoothstep(138, 141, z) * smoothstep(156, 153, z) * smoothstep(14, 16, np.abs(x - 2.5)) * (np.abs(x - 2.5) < 30)
    out[:, 0] = np.maximum(waist, .8 * flaps)
    out[:, 1] = .3 * (1 - out[:, 0])
    return out


def metal_tones(points):
    """(cloth, gold, shade) of a piece that is metal throughout."""
    return np.tile((0.0, .3, 0.0), (len(points), 1))


STATUES = {"dr_statu": Statue(body.STROKES + head.STROKES, body_tones, triangles=14000, paint="dwarven")}
STATUES |= {name: Statue((arm.plate, arm.close_fist), metal_tones, triangles=4500, texture=1024, paint="dwarven")
            for name, arm in (("dr_rtaro", arms.RIGHT), ("dr_lfari", arms.LOW), ("dr_lfaro", arms.LEVEL))}
STATUES["dr_swor1"] = Statue((arms.forge_blade,), metal_tones, rounding=.8, triangles=2500, texture=1024, paint="dwarven")

if __name__ == "__main__":
    run("dwarf_statue", STATUES, __doc__)
