"""Build the plank doors: the jail's and the palace's dark bolted ones and the two old doors with barred windows."""
from dataclasses import replace
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import fit, settled
from openings import barred
import pages
from refine import crosses
from remodel import Family, Look, Model, run
from setpiece import add_faces


def door(shell):
    """One door leaf: planks, battens, straps and bolt on both faces, plain edges, and its bars if it has a window."""
    mirrored = shell.page == "16_6"
    uv = np.where(mirrored[:, None, None], shell.uv * (-1, 1) + (1, 0), shell.uv)
    model, shell = Model(), settled(replace(shell, uv=uv, page=np.where(mirrored, "16_7", shell.page)))
    wide = np.abs(crosses(shell.points, shell.faces)).argmax(1) == 0
    for page in np.unique(shell.page[shell.page != "10_0"]):
        part = shell.page == page
        if page in pages.FITTINGS:
            fit(model, shell.pick(part & wide), page, pages.FITTINGS[page])
            part &= ~wide
        if part.any():
            add_faces(model, shell.pick(part).split(56), 30, 0)
    bars = shell.on("10_0")
    if len(bars.faces):
        faces = shell.points[:, 0].min() - 1.4, shell.points[:, 0].max() + 1.4
        inner = shell.pick(~wide & ~bars_or_ends(shell))
        spots = [group.mean() for group in np.array_split(np.sort(bars.points[:, 1]), 4)]
        corners = inner.points[inner.faces].reshape(-1, 3)
        barred(model, spots, (corners.min(0), corners.max(0)), faces, 0, "132_2")
    return model


def bars_or_ends(shell):
    """Which faces belong to the bars or lie on the door's outer edges."""
    out = shell.page == "10_0"
    for axis in (1, 2):
        along = shell.points[shell.faces][:, :, axis]
        for end in (shell.points[:, axis].min(), shell.points[:, axis].max()):
            out = out | (np.abs(along - end) < .5).all(1)
    return out


LOOKS = {**{page: Look(True, glossiness=30, specular=.5) for page in pages.SKINS}, "iron": Look(True, glossiness=40, specular=.8)}
FAMILY = Family("plank_doors", dict.fromkeys(("jaildor1", "jailcelldoor", "pidoor08", "pebgdor0", "pebgdor1"), door), pages.SKINS, LOOKS, reach=30.0, shade=.5)

if __name__ == "__main__":
    run(FAMILY, __doc__)
