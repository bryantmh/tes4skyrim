"""The harbor approach wall, the town gate and the harbor's own, and the roughening the Hunding statue's own wall piece shares."""
from functools import partial

import numpy as np

from building import fit, settled
from gate import gate, old_gate
from harbor import MODELS as HARBOR
from masonry import FITTINGS, LAYOUTS, SKINS
from parts import beam, lathe, sweep
from remodel import Family, Look, Model
from setpiece import FINIAL, add_faces, dressed
from traced import quoined


def roughened(shell, longest=34.0):
    """`shell` split and its corners worn; open edges stay put."""
    return dressed(shell, SKINS, dict.fromkeys(np.unique(shell.page), 0.0), longest)


def turret_trim(model, shell):
    """Cut-stone moldings around the turret's tiles, and a turned finial over the source's spike."""
    tiles = shell.on("90_8").points
    low, high = tiles.min(0), tiles.max(0)
    ring = [(low[0], low[1]), (high[0], low[1]), (high[0], high[1]), (low[0], high[1])]
    for z, wide, tall in ((low[2] + 6, 9, 7), (high[2] - 2, 11, 8)):
        for a, b in zip(ring, ring[1:] + ring[:1]):
            line = np.array([(*a, z), (*b, z)])
            model.add("coping", sweep(line, 1.0, beam(wide, tall), (1.0, 512.0), up=(0, 0, 1), turned=True))
    for x, y in ring:
        line = np.array([(x, y, low[2]), (x, y, high[2])])
        model.add("coping", sweep(line, 1.0, beam(8, 8), (1.0, 512.0), up=(0, 1, 0), turned=True))
    spike = shell.points[shell.points[:, 2] > 880]
    model.add("coping", lathe((*spike[:, :2].mean(0), 764), (0, 0, 1), FINIAL, 14, (1.0, 120.0)))


def wall(shell):
    """The source wall as real masonry, with the turret's trim."""
    model, shell = Model(), settled(shell)
    turret_trim(model, shell)
    foot = shell.page == "000000"
    spots = shell.points[shell.faces[foot]]
    shell.uv[foot] = np.dstack([spots[:, :, 0], spots[:, :, 1]]) / 256
    shell.page = np.where(foot, "90_5", shell.page)
    add_faces(model, roughened(quoined(shell, LAYOUTS)))
    fit(model, shell, "90_8", FITTINGS["90_8"])
    return model


def rocks(shell):
    """A stretch of the harbor's or the old quarter's rock wall, its corners worn."""
    model = Model()
    add_faces(model, roughened(quoined(settled(shell), LAYOUTS)))
    return model


ROCKS = dict.fromkeys(("hbwall02", *(f"hbwall{number:02d}" for number in range(5, 11)), "jc_wal00", "jc_wal0a"), rocks)
PIECES = {f"twngate{i}": partial(gate, spiked=i in (6, 8), ruined=i in (4, 7)) for i in range(1, 10)}
OLD = {"oqgate01": old_gate, "oqgate02": partial(old_gate, spire=(-128, -97, 608)), **dict.fromkeys(("oqgate03", "oqgate04", "oqgate05"), old_gate)}
FAMILY = Family("harbor_wall", {"hundwl01": wall, **PIECES, **OLD, **HARBOR, **ROCKS}, SKINS,
                {**{page: Look(True, glossiness=10, specular=.2) for page in SKINS}, "94_0": Look(True, glossiness=30, specular=.5),
                 "83_2": Look(True, glossiness=45, specular=.8)},
                reach=110.0, shade=.75)
