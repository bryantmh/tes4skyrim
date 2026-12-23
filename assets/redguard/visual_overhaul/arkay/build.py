"""Build the four-armed idol of Arkay: red lacquer with raised scrollwork, a gilded shell, spears and a pedestal."""
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from cage_sculpt import smoothstep
import figure
from statue import Statue, run


def tones(points):
    """(stone and iron, gold, shade) of the idol: a gray pedestal and spearheads, gold between the shell's straps."""
    x, y, z = np.abs(points[:, 0]), points[:, 1], points[:, 2]
    out = np.zeros((len(points), 3))
    spear, _ = figure.spearheads(points)
    out[:, 0] = np.maximum(smoothstep(-319.5, -321.5, z), spear)
    shell, deep = figure.on_shell(points)
    beside = np.minimum(np.abs(.98 * (x - 114) - .18 * (z - 326)), np.abs(.363 * (x - 224) - .932 * (z - 97)))
    shaft = (y > 183) & (y < 211) & (beside < 19) & ~spear & (z > -5)
    socket = ((x - 31) / 21) ** 2 + ((z - 238) / 10) ** 2 < 1
    out[:, 1] = np.maximum(.5 * shell * smoothstep(1, -2, deep), .5 * shaft)
    out[:, 2] = np.maximum(.5 * shaft, .7 * (socket & (y < 12)))
    return out


STATUES = {"arkay": Statue(figure.STROKES, tones, rounding=4.0, size=2.0, triangles=22000, texture=4096, paint="demon",
                           glossiness=60.0, specular=.8)}

if __name__ == "__main__":
    run("arkay", STATUES, __doc__)
