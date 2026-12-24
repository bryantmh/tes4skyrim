"""Build the necromancer's tower: its block walls and leaded windows cut, its tiers tiled and ridged, its horns round."""
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import Courses, lay_patch, settled
import pages
from parts import beam, lay_rail
from plated import Drawing, carve
from refine import crosses, unit
from remodel import Family, Look, Model, run
from setpiece import add_faces, arrises, boxed

ROOF = Courses((.29, .725), (.04, .42, .73), 13.0, 6.0, 16.0)
#: How steeply a tiled face must look up for tiles to lie on it.
LEVEL = .15


def upward(patch):
    """How far a flat run of faces looks up: 1 is level ground, below 0 an underside."""
    return unit(crosses(patch.points, patch.faces).sum(0))[2]


def tower(shell):
    """The tower: walls and windows carved, tiles laid on every tier with caps along their ridges."""
    model, shell = Model(), boxed(settled(boxed(shell, ("f0bd27",), "260_3")), ("261_7",), "261_7", 420.0)
    for patch in shell.on("261_6").uv_patches():
        if upward(patch) > LEVEL:
            lay_patch(model, "261_6", patch, ROOF)
        else:
            add_faces(model, patch.split(120), 30)
    ridges = [line for line in arrises(shell, ("261_6",), 20) if len(line) > 1 and np.ptp(line[:, 2]) > 40]
    lay_rail(model, "261_7", ridges, beam(16.0, 13.0), 60, 60)
    for names, fineness, limit in ((("262_4", "261_1"), 44.0, (12, 6, 4, 4)), (("261_3", "266_7", "260_7"), 22.0, (7, 5, 3, 3))):
        carve(model, shell.on(*names), Drawing(pages.LAYERS), fineness, limit)
    add_faces(model, shell.on("261_7").split(120).softened(1, .3, 60), 30)
    add_faces(model, shell.on("260_3").rounded(75, .9, 40, .3).softened(1, .3, 50), 60)
    add_faces(model, shell.on("261_2").split(140), 60)
    return model


GLAZED = Look(True, glossiness=40, specular=.6)
FAMILY = Family("ngasta_tower", {"nt_tower": tower}, pages.SKINS, {page: GLAZED if page in ("261_3", "266_7") else Look(True, glossiness=20, specular=.3) for page in pages.SKINS},
                reach=140.0, shade=.7, thin=(4, 3, 2, 3))

if __name__ == "__main__":
    run(FAMILY, __doc__)
