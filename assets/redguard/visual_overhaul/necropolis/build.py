"""Build N'Gasta's stonework: the isle's long walls, the pavilion under its horns, its brick platforms with demon friezes, and the crypts."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import Courses, fit, lay_patch, settled
from mold import lay_mold
import pages
from relief import emboss
from remodel import Family, Look, Model, run
from setpiece import add_faces, boxed

ROOF = Courses((.21, .43, .625, .85), (.07, .22, .37, .52, .67, .84), 7.0, 4.0, 8.0)
#: Round, tapering parts, whose flat facets are filled out.
ROUND = ("271_3", "260_3")


def stonework(shell, share=.6, fineness=9.0, off=1.2):
    """One building: its moldings cut, its friezes sculpted `share` as deep as they are drawn, its tiles laid, its horns round."""
    model, shell = Model(), settled(boxed(shell, ("a2a2a2",), "267_5"))
    for patch in shell.on("271_6").uv_patches() if "271_6" in shell.page else ():
        lay_patch(model, "271_6", patch, ROOF)
    for page in np.intersect1d(shell.page, tuple(pages.FITTINGS)):
        fit(model, shell, page, pages.FITTINGS[page])
    for page in np.setdiff1d(shell.page, ("271_6", *pages.FITTINGS)):
        part = shell.on(page)
        if page in ROUND:
            add_faces(model, part.rounded(75, .9, 26, .3).softened(1, .3, 40), 60)
        elif page in pages.MOLDS:
            lay_mold(model, shell, page, pages.mold_of(page), share, fineness, 2.2 * fineness, off)
        elif page in pages.LAYERS:
            emboss(model, shell, page, pages.LAYERS[page], 9.0, limit=(8, 4, 3, 3))
        else:
            add_faces(model, part.rounded(18, .8, 40, .13).softened(2, .3, 40), 40)
    return model


MODELS = {"ncgazeb1": stonework, "ncgazeb2": stonework, "ncgazeb3": stonework, "ncgaztop": stonework, "ncwalls": stonework, "ncwalls1": stonework, "ncwalls2": stonework, "nccript1": partial(stonework, share=.55, fineness=3.4, off=.5)}
FAMILY = Family("necropolis", MODELS, pages.SKINS, {page: Look(True, glossiness=22, specular=.35) for page in pages.SKINS},
                reach=80.0, shade=.7, thin=(2, 2, 1.5, 2))

if __name__ == "__main__":
    run(FAMILY, __doc__)
