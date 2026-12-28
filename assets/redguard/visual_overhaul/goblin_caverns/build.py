"""Build the goblin caverns: great mossy caves over green slime, their passages and cracks, the giant skull, and the queen's tiled hall."""
from functools import partial
from pathlib import Path
import re
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import settled
from goblin_caverns import pages
from joinery import Joiner
from parts import resampled, sweep
from plated import Drawing, carve
from refine import crosses, unit
from relief import broken, loose_stone
from remodel import Family, Look, Model, run
from setpiece import add_faces, boxed

DRAWING = Drawing(pages.LAYERS, {})
#: The root's strands from where it leaves the wall: a line of places and how thick it is at each.
STRANDS = ((((1, 31, 15), (-1, 20, 13), (-1, 9, 5), (-1, 2, 1)), (7.5, 7.2, 6.2, 5.0)), (((-1, 9, 5), (3, 0, 1), (4, -12, -8), (4, -30, -18)), (5.5, 4.6, 3.6, .5)),
           (((-1, 9, 5), (5, 5, 1), (12, 0, -6), (20, -6, -12)), (5.0, 4.2, 3.0, .5)), (((-1, 9, 5), (-6, 0, 1), (-11, -11, -6), (-20, -25, -14)), (5.2, 4.2, 3.2, .5)))


def closed(shell):
    """`shell` with its flat-colored faces, the dark ends of its passages, drawn as darkness."""
    return settled(boxed(shell, tuple(page for page in np.unique(shell.page) if re.fullmatch("[0-9a-f]{6}", page)), "void"))


def pebbles(model, floor):
    """Stones lying on the gravel, small enough to step over."""
    if not len(floor.faces):
        return
    corners, rng = floor.points[floor.faces], np.random.default_rng(len(floor.faces))
    area = np.linalg.norm(crosses(floor.points, floor.faces), axis=1) / 2
    for face in rng.choice(len(corners), int(np.clip(area.sum() / 16000, 4, 220)), p=area / area.sum()):
        size = rng.uniform(5, 11) if rng.random() < .8 else rng.uniform(12, 20)
        model.add("stone", loose_stone(rng.dirichlet((1, 1, 1)) @ corners[face] - (0, 0, .45 * size), size, rng), rng.uniform(.6, 1.05))


def cavern(shell, fineness=26.0, craggy=.5):
    """A cave: its walls and roof torn into crags as coarse as it is great, its floor and slime left level."""
    shell, model = closed(shell), Model()
    bone = np.char.startswith(shell.page.astype(str), "13_")
    longest = float(np.clip(np.ptp(shell.points, axis=0).max() / 38, 26, 90))
    drawn, liquid = np.isin(shell.page, tuple(pages.LAYERS)), shell.page == pages.LIQUID
    level = unit(crosses(shell.points, shell.faces))[:, 2] > .7
    if drawn.any():
        curved = shell.pick(bone).rounded(75, .9, 45, .22) if bone.any() else shell.pick(drawn)
        carve(model, curved, DRAWING, fineness, tuple(fineness * share for share in (.9, .42, .28, .28)))
    if not (drawn | bone).all():
        add_faces(model, shell.pick(~drawn & ~bone).split(3 * longest), 34, .08)
    wall = np.isin(shell.page, pages.CRAGS) & ~level & ~liquid
    if wall.any():
        model = broken(model, shell.pick(wall).split(.7 * longest).points, craggy * longest, longest, longest, 2.6 * longest)
    pebbles(model, shell.pick((shell.page == pages.GROUND) & level))
    return model


def boulder(shell):
    """A mossy boulder: chipped all over, its moss lying in the hollows."""
    model = Model()
    add_faces(model, closed(shell).split(24).softened(2, .4, 40), 40, .1)
    return broken(model, closed(shell).split(8).points, 4.0, 30.0, 10.0, 36.0)


def bowl(shell):
    """A fire bowl chipped out of pale stone, floored with a rusted plate."""
    model, shell = Model(), closed(shell)
    add_faces(model, shell.split(9).softened(2, .3, 40), 34, .06)
    return broken(model, shell.on("172_0", "172_1").split(5).points, 2.2, 6.0, 5.0, 20.0)


def root(shell):
    """A root broken out of the wall, parting into three tapering strands."""
    model = Joiner(seed=3, vary=.1)
    for line, thick in STRANDS:
        count = 14
        path = resampled(np.array(line, float), count)
        path[1:-1] += model.rng.uniform(-.5, .5, (count - 2, 3))
        radius = np.interp(np.linspace(0, 1, count), np.linspace(0, 1, len(thick)), thick) * model.rng.uniform(.9, 1.12, count)
        model.add("root", sweep(path, radius, 9, (1.0, 40.0)), model.rng.uniform(.9, 1.1))
    return model


def spike(shell):
    """A small iron spike, its edges worn and its faces pitted."""
    model = Model()
    add_faces(model, boxed(settled(shell), tuple(np.unique(shell.page)), "spike", 16.0).split(1.6).softened(1, .25, 40), 30, .05)
    return model


STONE = Look(True, glossiness=16, specular=.3)
LOOKS = {page: STONE for page in pages.SKINS} | dict.fromkeys(("178_1", "178_2"), Look(True, glossiness=50, specular=.6)) | {"165_0": Look(True, glossiness=160, specular=.9, glow=.9, mapped=True), "spike": Look(True, glossiness=45, specular=.8)}
CAVES = ("000", "001", "012", "020", "021", "022", "030", "031", "032", "034", "040", "041", "042", "043", "050", "051", "052", "053", "054", "055", "056", "057")
MODELS = {**{f"cv_{number}": cavern for number in CAVES}, "cv_053": partial(cavern, craggy=.2), **dict.fromkeys(("crak0000", "crak0023", "crak0024"), partial(cavern, fineness=12.0)), **dict.fromkeys(("cv_water", "cv_watr2"), cavern), "cv_rock1": boulder, "cv_lite6": bowl, "root": root, "cv_spr1": spike}
FAMILY = Family("goblin_caverns", MODELS, pages.SKINS, LOOKS, reach=140.0, shade=.6, thin=(8, 6, 4, 4))

if __name__ == "__main__":
    run(FAMILY, __doc__)
