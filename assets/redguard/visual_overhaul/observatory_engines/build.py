"""Build the observatory's engines, pipes, telescope, control seats, halls and rune tiles, every plate standing on its machine."""
from dataclasses import replace
from functools import partial
from pathlib import Path
import re
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import settled
from joinery import material
from observatory_engines import pages
from observatory import plates
from parts import lathe
from plated import Drawing, carve
from refine import unit
from remodel import Family, Look, Model, run
from scans import Stuff
from setpiece import BULGE, add_faces, boxed

DRAWING = Drawing(pages.LAYERS | {"234_1": (), "20_3": ()} | dict.fromkeys(pages.STARS, ()), {page: plates.FITTINGS[page] for page in ("20_3",)}, pages.DOMES)
#: Flat colors that are real faces, and the page each is drawn with; any other is a marker the source's makers left.
CAPS = {"3d210a": "247_2", "b5b5b5": "247_6"}
ROUND, FURNACE = ("249_0", *pages.STARS), "15_5"


def plain_shell(shell):
    """`shell` without its makers' colored markers, its flat-colored faces drawn as the plates beside them."""
    marker = np.array([bool(re.fullmatch("[0-9a-f]{6}", page)) and page not in CAPS for page in shell.page])
    shell = shell.pick(~marker)
    for color, page in CAPS.items():
        shell = boxed(shell, (color,), page) if color in shell.page else shell
    return settled(shell)


def machine(shell, fineness=7.0, under=0, high=1.0):
    """A machine: every page cut to its drawing, `high` times as deep, facets meeting `under` that angle rounded."""
    model, shell = Model(), plain_shell(shell)
    shell = shell.rounded(under, .8, 60, BULGE) if under else shell
    curved = np.isin(shell.page, ROUND)
    if curved.any():
        add_faces(model, shell.pick(curved).rounded(50, .85, 90, .2), 50, .04)
    if (~curved).any():
        drawing = replace(DRAWING, layers={page: tuple(replace(layer, height=high * layer.height) for layer in layers) for page, layers in DRAWING.layers.items()},
                          domes={page: (skin, tuple((*dome[:4], high * dome[4]) for dome in domes)) for page, (skin, domes) in DRAWING.domes.items()})
        close = shell.page == FURNACE
        for part, size in ((~curved & ~close, fineness), (close, min(fineness, 5.0))):
            carve(model, shell.pick(part), drawing, size, tuple(size * share for share in (1.0, .5, .32, .3)))
    return model


def pipe(shell):
    """A bent pipe of red enamel: rounded, with a bolted collar at each open end."""
    model = machine(shell, under=50)
    tube = plain_shell(shell).on("249_0")
    for spots in ends_of(tube.points[tube.open_edges()]):
        middle = spots.mean(0)
        way = np.linalg.svd(spots - middle)[2][2]
        nearest = tube.points[np.argsort(np.linalg.norm(tube.points - middle, axis=1))[:2 * len(spots)]].mean(0)
        way = way * (np.sign(way @ unit(nearest - middle)) or 1)
        radius = np.linalg.norm(spots - middle, axis=1).max()
        model.add("247_2", lathe(middle, way, ((-.6, .9 * radius), (-.6, 1.08 * radius), (.6, 1.12 * radius), (5.4, 1.12 * radius), (6.4, 1.0 * radius)), 18, (3.0, 60.0)))
    return model


def ends_of(edges):
    """The places round each open end of a pipe, from its open `edges` ((n,2,3))."""
    left, out = [set(map(tuple, edge.round(1))) for edge in edges], []
    while left:
        ring, before = left.pop(), 0
        while len(ring) != before:
            before = len(ring)
            touching = [one for one in left if one & ring]
            left = [one for one in left if not one & ring]
            ring = ring.union(*touching)
        out.append(np.array(sorted(ring)))
    return [ring for ring in out if len(ring) > 4]


SMALL, GREAT, TINY = partial(machine, fineness=5.0, high=.8), partial(machine, fineness=70.0, under=26), partial(machine, fineness=2.0, high=.35)
#: How coarsely each of the larger machines is cut: about its own size.
COARSE = {"ob_eng00": 150.0, "ob_eng01": 34.0, "ob_eng02": 16.0, "ob_eng03": 24.0, "ob_eng04": 34.0, "ob_eng12": 13.0, "ob_eng15": 12.0, "ob_eng26": 26.0, "ob_int03": 24.0, "ob_plt01": 11.0, "ob_tel00": 30.0, "ob_tel01": 11.0}
MODELS = {**dict.fromkeys([f"ob_eng{number:02}" for number in (2, 3, 4, 5, 6, 7, 8, 10, 11, 12, 13, 15, 16, 17, 18, 19, 20, 22, 23, 24, 25, 26, 27, 29, 30)], machine),
          **dict.fromkeys([f"ob_eng{number}" for number in range(31, 37)], pipe), **dict.fromkeys(("ob_int00", "ob_int01", "ob_int04", "ob_int07", "ob_tel04"), GREAT),
          **dict.fromkeys(("ob_plt02", "ob_plt3a", "ob_plt4a", "ob_plt06"), SMALL),
          **dict.fromkeys(("ob_int02", "ob_int06", "ob_tel02", "ob_tel03", "ob_angle", *(f"ob_run{number:02}" for number in range(1, 13))), TINY), "ob_win01": SMALL, "newob_37": machine, **{name: partial(machine, fineness=size) for name, size in COARSE.items()}}
SKINS = pages.SKINS | {page: plates.SKINS[page] for page in ("234_1", "20_3")} | {"lens": partial(material, Stuff("Metal023", relief=.15, contrast=.3, gloss=.95, hue=.1), (20, 24, 32), 4, 256)}
METAL, GLASS = Look(True, glossiness=45, specular=.8, mirror=.35), Look(True, glossiness=90, specular=1.2, mirror=.2)
LOOKS = {**dict.fromkeys(SKINS, METAL), **dict.fromkeys(pages.RED, Look(True, glossiness=50, specular=.7, mirror=.15)), "lens": GLASS, "15_5": Look(True, glossiness=45, specular=.6, glow=1.4, mapped=True), "249_0": Look(True, glossiness=80, specular=1.0, mirror=.1, glow=.25), "15_7": Look(True, glossiness=80, specular=1.0, glow=.9),
         **dict.fromkeys(pages.STARS, Look(True, glossiness=80, specular=.6, glow=1.0)), **dict.fromkeys(pages.RUNES, Look(True, glossiness=40, specular=.6, glow=.5))}
FAMILY = Family("observatory_engines", MODELS, SKINS, LOOKS, reach=30.0, shade=.6, thin=(1.6, 2, 2, 2))

if __name__ == "__main__":
    run(FAMILY, __doc__)
