"""Build the dwarven pipes, elbows, joints and vents outside and inside the observatory, and the trap of five spikes."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import Fitting, house, shallower
from compose import Cut, Piece
from dwarven_plates import BRONZE
from joinery import Joiner, loft, material
from observatory import plates
from remodel import Family, Look, run
from scans import surface
from setpiece import plain

#: The mouth of a pipe as its page draws it, and the parts of the long strips between their seams.
MOUTH = Cut(((24, 8.5), (56.5, 8.5), (69.5, 35), (54.5, 64), (23, 64), (8, 35)))
STRIP = (Piece(5, 3.5, 78, 28), Piece(81, 3.5, 121, 28), Piece(142, 3.5, 250, 28))
GRILLE = (*plates.frame(0, 0, 64, 64, 8), *plates.frame(16, 14, 46, 52, 4), Piece(24, 18, 28, 48), Piece(32, 18, 36, 48))
FITTINGS = shallower(plates.FITTINGS, .3) | {
    "34_0": Fitting(holes=(((MOUTH,), 16.0),)), "34_1": Fitting(0.0, ((STRIP, 1.1),)), "20_5": Fitting(0.0, (((Piece(-1, 7, 129, 57),), 1.1),)),
    "234_1": Fitting(0.0, (((Piece(6, 2.5, 116, 13.5),), 1.0),)), "234_2": Fitting(0.0, (((Piece(-9, 4, 265, 27),), 1.6),)), "234_4": Fitting(0.0, ((GRILLE, 1.3),)),
    "234_0": Fitting(0.0, ((plates.frame(0, 0, 64, 64, 10), 1.2), ((Piece(17, 18, 47, 47),), .9)))}
SKINS = {page: plates.SKINS[page] for page in ("20_1", "20_2", "20_3", "20_4", "20_5", "20_6", "20_8")} | {
    page: partial(surface, page, plates.BRONZE, blur=2.0, scale=16) for page in ("34_1", "234_0", "234_1", "234_2", "234_4")} | {
    "34_0": partial(surface, "34_0", plates.BRONZE, blur=2.0, scale=12), "244_0": partial(surface, "244_0", plates.BRONZE, blur=2.0, form=.8),
    "42a57c": partial(plain, (28, 20, 10), "metal", .5), "03030e": partial(plain, (6, 5, 5), "metal", .3), "0f0407": partial(plain, (6, 5, 5), "metal", .3),
    "bronze": partial(material, BRONZE, (112, 66, 14), 1, 512, .3), "dark": partial(material, BRONZE, (52, 32, 12), 2, 512, .3)}


def pipework(shell, under=20):
    """Pipes and joints: plates, seams and grilles stood out, mouths hollowed, bends `under` that angle rounded."""
    return house(shell.rounded(under, .8, 60, .12), SKINS, fittings=FITTINGS, deep=0.0, wear=.06)


def spikes(shell):
    """Five square spikes, each held by two collars and ground to a point with a ridge down every side."""
    model = Joiner(seed=3, vary=.06)
    ring = np.array(((-1, -.7), (-.7, -1), (.7, -1), (1, -.7), (1, .7), (.7, 1), (-.7, 1), (-1, .7)))
    for y in (-64, -34, -2, 30, 62):
        shaft = ((24, 1.75), (-21, 1.75), (-22.5, 1.95), (-24, 1.8), (-32, 1.42), (-40, .85), (-46, .3), (-48, .04))
        model.lay("bronze", loft, [np.column_stack([np.full(8, x), y + size * ring[:, 0], 2 + size * ring[:, 1] + .9 * max(0, -x / 24 - 1)]) for x, size in shaft], crease=30.0, tile=50)
        for x in (-20.6, 21.2):
            model.lay("dark", loft, [np.column_stack([np.full(8, x + at), y + size * ring[:, 0], 2 + size * ring[:, 1]]) for at, size in ((-1.4, 1.7), (-1.1, 2), (1.1, 2), (1.4, 1.7))], crease=30.0, tile=50)
    return model


NAMES = ("dr_exmb", "dr_exmc", "dr_expp", *(f"dr_fit{i:02}" for i in range(1, 17)), *(f"dr_pip{i:02}" for i in range(1, 6)))
LOOKS = {**{page: Look(True, glossiness=45, specular=.8, mirror=.35) for page in SKINS}, **dict.fromkeys(("03030e", "0f0407"), Look())}
FAMILY = Family("dwarven_pipes", {**dict.fromkeys(NAMES, pipework), **dict.fromkeys(NAMES[-5:-2], partial(pipework, under=50)), **dict.fromkeys(("dr_pip07", "dr_pip08"), partial(pipework, under=5)), **dict.fromkeys(("dr_pip09", "dr_pip10"), partial(pipework, under=50)), "dr_stm01": partial(pipework, under=5), **dict.fromkeys(("dr_spike", "dr_spike_actorzone"), spikes)}, SKINS, LOOKS, reach=30.0, shade=.65, thin=(1.0, 1.4, 2.0, 2.4))

if __name__ == "__main__":
    run(FAMILY, __doc__)
