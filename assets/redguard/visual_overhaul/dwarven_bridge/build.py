"""Build the dwarven ruins' great bridge with its carved arches, and the slab-topped walls round them, whole and fallen."""
from dataclasses import replace
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import settled
import pages
from relief import broken, emboss
from remodel import Family, Look, Model, run
from setpiece import add_faces, boxed

WALLS = ("drwall1", "drwall2", "drwall3", "drwall4", "drwall5", "drwall6", "drwallr1", "drwallr2")


def carved_parts(shell, fineness, limit, plain=()):
    """Every page of a model with its carving built, but plain stone and the `plain` pages left as they are."""
    model = Model()
    for page in np.unique(shell.page):
        if page in pages.LAYERS and page not in plain:
            emboss(model, shell, page, pages.LAYERS[page], fineness, limit=limit)
        else:
            add_faces(model, shell.on(page).split(12 * fineness), 40, .05)
    return model


def bridge(shell):
    """The bridge, its carving built, without the source's flat planes that flicker through it."""
    return carved_parts(settled(boxed(shell.pick(shell.page != "85c4b7"), ("080808",), "28_1")), 40.0, (40, 18, 9, 8), ("25_0",))


def wall(shell):
    """A length of wall under its cap slabs; where the source shows raw rock it is torn."""
    down = shell.uv[..., 1]
    near = (shell.page == "25_0")[:, None] & (np.abs(down - 1) < .03)
    shell = settled(replace(shell, uv=np.dstack([shell.uv[..., 0], np.where(near, .999, down)])))
    torn = shell.on("230_0")
    model = carved_parts(shell, 12.0, (14, 6, 4, 3))
    return broken(model, torn.split(16).points, 8.0, 26.0, 15.0, 60.0) if len(torn.faces) else model


FAMILY = Family("dwarven_bridge", {**dict.fromkeys(("drbrida1", "drbrida2"), bridge), **dict.fromkeys(WALLS, wall)}, pages.SKINS,
                {page: Look(True, glossiness=16, specular=.3) for page in pages.SKINS}, reach=90.0, shade=.7, thin=(4, 3, 2, 3))

if __name__ == "__main__":
    run(FAMILY, __doc__)
