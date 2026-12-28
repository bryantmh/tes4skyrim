"""Build N'Gasta's tower rooms, their roof beams, his green stone halls and the rock round them."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import fit, settled
from joinery import Joiner, shaped
from ngasta_halls import pages
from plated import Drawing, carve
from refine import crosses, unit
from relief import broken
from rigging.build import rope
from remodel import Family, Look, Model, run
from setpiece import add_faces, boxed

#: Flat colors the source gives real faces, and what each is drawn with.
CAPS = {"f0bd27": "260_3", "ca140f": "coal", "032a38": "void", "930d34": "void"}
FITTINGS, DRAWING = pages.table(pages.ISLE)["FITTINGS"], Drawing(pages.LAYERS, {})
LAID = tuple(page for page in pages.LAYERS if page != "274_11")
#: The corners of the roof's eight-sided frame, its beams from corner to corner, and its ropes from top to foot.
OUTER = ((-115, -35), (-7, -143), (146, -143), (254, -35), (254, 118), (146, 226), (-7, 226), (-115, 118))
INNER = ((-78, -20), (8, -107), (131, -107), (217, -20), (217, 103), (131, 189), (8, 189), (-78, 103))
BEAMS = (((-629, 18), (-113, 50)), ((50, 224), (82, 713)), ((55, -657), (87, -141)), ((252, 27), (597, 59)))
ROPES = (((-54, -73), (48, 30)), ((-54, 167), (49, 65)), ((187, -73), (84, 30)), ((186, 168), (84, 65)))
CRAGS = ("261_2", "264_13")


def hall(shell, fineness=24.0, craggy=16.0):
    """A room: its blocks, windows, banners and plates cut, its courses parted, its rock torn, its horns and the skull in its niche round."""
    model = Model()
    for color, page in CAPS.items():
        shell = boxed(shell, (color,), page) if color in shell.page else shell
    shell = settled(shell)
    drawn, laid, round_, rock = (np.isin(shell.page, names) for names in (LAID, tuple(FITTINGS), ("260_3", "274_11"), CRAGS))
    if drawn.any():
        carve(model, shell.pick(drawn), DRAWING, fineness, tuple(fineness * share for share in (.7, .34, .24, .24)))
    for page in np.intersect1d(shell.page, tuple(FITTINGS)):
        fit(model, shell, page, FITTINGS[page])
    if "260_3" in shell.page:
        add_faces(model, shell.on("260_3").rounded(75, .9, 40, .3).softened(1, .3, 50), 60)
    if "274_11" in shell.page:
        carve(model, shell.on("274_11").split(8).softened(3, .4, 30), DRAWING, 2.0, (.8, .5, .4, .4))
    rest = ~(drawn | laid | round_)
    if rest.any():
        add_faces(model, shell.pick(rest).split(140), 34, .06)
    wall = rock & (unit(crosses(shell.points, shell.faces))[:, 2] < .7)
    return broken(model, shell.pick(wall).split(34).points, craggy, 50.0, 48.0, 130.0) if wall.any() else model


def beams(shell):
    """The roof's timbers: four beams meeting an eight-sided frame, mitered at its corners, and the ropes that hang from it."""
    model = Joiner(seed=8, vary=.07)
    for (a, b), (c, d) in zip(zip(OUTER, OUTER[1:] + OUTER[:1]), zip(INNER, INNER[1:] + INNER[:1])):
        model.lay("rim", shaped, (a, b, d, c), -32, 32, 2, bevel=1.4)
    for low, high in BEAMS:
        long = int(np.argmax(np.subtract(high, low)[:2]))
        model.box("beam", (*low, -9), (*high, 23), long, bevel=2.0, stations=11, worn=.5)
    for top, foot in ROPES:
        rope(model, np.linspace((*top, -40), (*foot, -291), 9), 5.6)
    return model


STONEWORK, GLOWING = Look(glossiness=20, specular=.3), Look(True, glossiness=140, specular=.9, glow=.7)
LOOKS = dict.fromkeys(pages.SKINS, STONEWORK) | {"262_3": Look(glossiness=60, specular=.7, glow=.5), "266_7": Look(True, glossiness=40, specular=.6, glow=.3), "265_16": Look(True, glossiness=20, specular=.3, glow=.8, mapped=True), "272_3": GLOWING,
                                                "coal": Look(True, glow=1.0), "264_12": Look(True, glossiness=35, specular=.6)}
MODELS = {"nctowr00": hall, "ncnecr00": hall, "ncnecr01": hall, "ncbeams": beams, "ncrock": hall, "ncrock08": partial(hall, craggy=9.0)}
FAMILY = Family("ngasta_halls", MODELS, pages.SKINS, LOOKS, reach=140.0, shade=.65, thin=(4, 3, 2.4, 2.4))

if __name__ == "__main__":
    run(FAMILY, __doc__)
