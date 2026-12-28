"""Build the palace doors: carved star lattice, inlaid medallions, painted and chip-carved borders, and barred windows."""
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import fit, settled
from openings import barred
import pages
from refine import crosses
from relief import emboss
from remodel import Family, Look, Model, run
from setpiece import add_faces

#: The pages of a window's bars and of the sides of its opening.
BARS, SIDES = ("10_0", "1b4f6f", "23476c", "172f46", "035474", "03384c", "123648"), "110_8"


def window(model, shell):
    """Round iron bars through collars, in a molded frame on both faces, where the source has flat blue strips."""
    hole = shell.on(SIDES).points
    thin = int(np.argmin(np.ptp(shell.points, axis=0)[:2]))
    spots = [group.mean() for group in np.array_split(np.sort(shell.on(*BARS).points[:, 1 - thin]), 4)]
    barred(model, spots, (hole.min(0), hole.max(0)), (shell.points[:, thin].min() - 2.2, shell.points[:, thin].max() + 2.2), thin, "112_0")


def door(shell):
    """One door leaf: its faces carved, its edges planked, its window barred."""
    model, shell = Model(), settled(shell)
    for page in np.unique(shell.page):
        if page in pages.LAYERS:
            emboss(model, shell, page, pages.LAYERS[page], 5.0, limit=(8, 5, 3, 3))
        elif page == "16_7":
            wide = np.abs(crosses(shell.points, shell.faces)).argmax(1) == 0
            fit(model, shell.pick(wide), page, pages.TOWN["FITTINGS"][page])
            add_faces(model, shell.pick(~wide), 30, 0)
        elif page not in (*BARS, SIDES):
            add_faces(model, shell.on(page).split(56), 30, 0)
    if SIDES in shell.page:
        window(model, shell)
    return model


FAMILY = Family("palace_doors", {f"pidoor{number:02}": door for number in range(7)}, pages.SKINS,
                {**{page: Look(True, glossiness=22, specular=.2) for page in pages.SKINS}, "iron": Look(True, glossiness=40, specular=.8)},
                reach=30.0, shade=.45)

if __name__ == "__main__":
    run(FAMILY, __doc__)
