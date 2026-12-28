"""Build the dwarven ruins seen outside: the domed entrance, the fallen houses with their rune friezes, and the leaning towers."""
from dataclasses import replace
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import Fitting, settled
import pages
from plated import Drawing, carve
from relief import broken
from remodel import Family, Look, Model, run
from setpiece import BULGE, add_faces, boxed, plain

#: Colors without a drawing: openings stay dark, the rest is bare rock the source left unpainted.
OPENINGS, BARE = ("080808", "0c0f13"), ("0606c2", "4848ff", "331203", "85c4b7")
#: Curved walls and pipes, whose facets are filled out.
ROUND = ("20_1", "20_4", "20_5", "24_0", "24_1", "24_2", "24_3")
DRAWING = Drawing(pages.LAYERS | dict.fromkeys(OPENINGS, ()), pages.FITTINGS)
#: The same for the long house, which is seen whole: only the joints that run the page's width are cut.
LONG = replace(DRAWING, fittings=pages.FITTINGS | {"22_0": Fitting(0.0, holes=((pages.JOINTS[:4], 9.0),))})


def upright(shell, page="26_1"):
    """`shell` with the rune frieze `page` running level: the source's own corners slant it into streaks on one side."""
    on = shell.page == page
    if not on.any():
        return shell
    uv, high = shell.uv.copy(), shell.points[shell.faces[on]][..., 2]
    uv[on, :, 1] = (high.max() - high) / np.ptp(high)
    return replace(shell, uv=uv)


def smeared(shell):
    """The faces whose texture corners lie on one line, so the page is drawn out into streaks."""
    first, second = shell.uv[:, 1] - shell.uv[:, 0], shell.uv[:, 2] - shell.uv[:, 0]
    longest = np.maximum(np.linalg.norm(first, axis=1), np.linalg.norm(second, axis=1))
    return np.abs(first[:, 0] * second[:, 1] - first[:, 1] * second[:, 0]) < 1e-3 * np.maximum(longest, 1e-6) ** 2


def building(fineness, shell, rock=60.0, drawing=DRAWING):
    """One building: its courses, friezes and doors cut, its bare rock faces torn into facets about `rock` wide."""
    shell = upright(shell)
    shell = settled(boxed(replace(shell, page=np.where(smeared(shell) & ~np.isin(shell.page, OPENINGS), BARE[0], shell.page)), BARE, "230_0"))
    model, flat = Model(), tuple(np.setdiff1d(shell.page, ROUND))
    carve(model, shell.rounded(35, .8, 90, BULGE, flat) if np.isin(ROUND, shell.page).any() else shell, drawing, fineness, (14, 6, 4, 3))
    bare, ends = shell.on("230_0"), shell.points[shell.open_edges()]
    return broken(model, bare.split(70).points, 9.0, 30.0, rock, 160.0, footing=ends[np.abs(np.ptp(ends[..., 2], axis=1)) < 60]) if len(bare.faces) else model


def long_house(shell):
    """The great fallen house, cut more coarsely for its size."""
    return building(60.0, shell, 150.0, LONG)


#: The drawing at the size of a door a man walks through: a third as deep, and nothing on its edges.
NEAR = Drawing({page: tuple(replace(layer, height=.34 * layer.height) for layer in layers) for page, layers in DRAWING.layers.items()} | {"23_2": ()})


def leaf(shell):
    """A rune door or a paneled one, seen close: cut finely."""
    model = Model()
    carve(model, settled(shell), NEAR, 5.0, (4, 2.4, 1.6, 1.6))
    return model


def steps(shell):
    """A flight of stone steps, or a slab: its edges worn round by feet, its faces a little uneven."""
    model = Model()
    add_faces(model, settled(boxed(shell, BARE, "230_0")).split(30).softened(2, .25, 40), 40, .06)
    return model


def piers(shell):
    """The two green piers that held the bridge, under what is left of its deck."""
    return building(16.0, boxed(shell, ("220_1",), "230_0"), 90.0)


def basin(shell):
    """The dry fountain: its rim of rough blocks, its scrolled inner wall and the floor cut, nothing torn."""
    model = Model()
    carve(model, settled(shell), DRAWING, 9.0, (14, 6, 4, 3))
    return model


STONE, BRONZE = Look(True, glossiness=16, specular=.3), Look(True, glossiness=45, specular=.8, mirror=.35)
SKINS = pages.SKINS | {page: partial(plain, (8, 8, 8), "smooth", .05) for page in OPENINGS}
FAMILY = Family("dwarven_houses", {"dr_exen1": partial(building, 12.0), "dr_exhs1": partial(building, 14.0), "dr_exhs2": long_house, "dr_exfnt": basin, "dr_brg02": piers, "dr_beam1": partial(building, 14.0), **dict.fromkeys(("dr_step1", "dr_exst1", "dr_exst2"), steps), **dict.fromkeys(("dr_edra1", "dr_edra2", "dr_xdoo2", "dr_exrb1", "dr_exrb2", "dr_exrb3", "dr_exrb4"), leaf), "dr_extw1": partial(building, 14.0), "dr_extw2": partial(building, 12.0)},
                SKINS, {page: BRONZE if page.startswith("20_") else STONE for page in SKINS}, reach=90.0, shade=.7, thin=(4, 3, 2, 3))

if __name__ == "__main__":
    run(FAMILY, __doc__)
