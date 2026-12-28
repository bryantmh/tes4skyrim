"""Build the crypts' doors: arched plank doors with barred windows, carved stone ones, the hexagon hatch and the tunnel."""
from pathlib import Path
import sys

import numpy as np
from shapely.geometry import LineString, Polygon, box as rectangle

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import settled
from joinery import Joiner
from openings import bar, outline_of, planked, rimmed
import pages
from parts import sweep
from refine import crosses
from relief import emboss
from remodel import Family, Look, Model, run
from setpiece import add_faces, piece


def plank_door(shell):
    """An arched door: planks in a heavy mitered rim, two ledges on each face, and iron bars in a boarded window."""
    model, thick = Joiner(seed=2, vary=.14), shell.points[:, 0].max()
    whole = outline_of(shell.on("211_3", "132_1"))
    outer, hole = Polygon(whole.exterior), Polygon(whole.interiors[0])
    low, left, high, right = outer.bounds[1], outer.bounds[0], outer.bounds[3], outer.bounds[2]
    planked(model, "planks", outer.buffer(-9).difference(hole.buffer(4)), np.linspace(left, right, 9) + (0, 3, -2, 2, 0, -3, 2, -1, 0), 3.2, thick - 3)
    rimmed(model, "frame", outer, 12.0, 0, thick, bevel=1.2)
    rimmed(model, "frame", hole, -8.0, -1.2, thick + 1.2, bevel=1.2)
    field = outer.buffer(-12)
    for bottom in (low + 20, low + 58):
        ledge = field.intersection(rectangle(left, bottom, right, bottom + 15)).bounds
        for near, way in ((.6, -1), (thick - 4.4, 1)):
            model.box("frame", (near, ledge[0] - 1, bottom), (near + 3.8, ledge[2] + 1, bottom + 15), 1, bevel=.9)
            spots = np.linspace(ledge[0] + 8, ledge[2] - 8, 7)
            model.rivets("iron", [(near + (3.8 if way > 0 else 0), y, bottom + 7.5 + 3 * (-1) ** i) for i, y in enumerate(spots)], (way, 0, 0), 1.7)
    bars = shell.on("211_4", "10_0").points[:, 1]
    for group in (bars[bars < bars.mean()], bars[bars > bars.mean()]):
        shown = hole.intersection(LineString([(group.mean(), low), (group.mean(), high)])).bounds
        bar(model, (thick / 2, group.mean()), shown[1], shown[3], 3.4, (0.0, .33, 1.0))
    return model


def stone_door(shell, fineness=4.0):
    """A stone leaf with its broad faces carved and its narrow ones dressed."""
    model, shell = Model(), settled(shell)
    way = np.abs(crosses(shell.points, shell.faces)).argmax(1)
    broad = way == np.ptp(shell.points, axis=0).argmin()
    for page in np.unique(shell.page):
        carved = (shell.page == page) & (broad | (page == "208_5"))
        if page in pages.LAYERS and carved.any():
            emboss(model, shell.pick(carved), page, pages.LAYERS[page], fineness, limit=(6, 3, 2, 2))
            if page == "209_9":
                grille(model, shell.pick(carved))
        rest = shell.pick((shell.page == page) & ~carved)
        if len(rest.faces):
            add_faces(model, rest.split(40), 40, .04)
    return model


def grille(model, shell):
    """The stone door's iron grille: level bars woven in front of the upright ones, let into the stone all round."""
    opening = Polygon(pages.OPENING).buffer(3)
    lines = [(((x, 0), (x, 256)), -4.4) for x in pages.UPRIGHT] + [(((0, y), (128, y)), -2.6) for y in pages.LEVEL]
    for line, lift in lines:
        shown = opening.intersection(LineString(line)).bounds
        spots = np.linspace(np.clip(shown[:2], .2, 255.8), np.minimum(shown[2:], (127.8, 255.8)), 7) / (128, 256)
        for path in shell.locate("209_9", spots, lift):
            model.add("iron", sweep(path, 1.25, 6, (.5, 60.0)))


def tunnel(shell):
    """The crypt's passage: uneven stone walls over hexagonal paving."""
    model = Model()
    emboss(model, settled(shell), "206_1", pages.LAYERS["206_1"], 11.0, limit=(8, 4, 3, 3))
    for skin, rows in piece(shell.pick(shell.page != "206_1"), pages.SKINS, crease=36, deep=2.5, wear=.2).rows.items():
        model.rows.setdefault(skin, []).extend(rows)
    return model


MODELS = {**dict.fromkeys(("ctdoor03", "ctdoor04", "ctdoorb1", "ctdoorc1"), plank_door), **dict.fromkeys(("ctdoor01", "ctdoor02", "ctdoor05", "ctdoor58", "ctdoord1"), stone_door),
          "cc#39": tunnel}
LOOKS = {**{page: Look(True, glossiness=20, specular=.35) for page in pages.SKINS}, "iron": Look(True, glossiness=40, specular=.8)}
FAMILY = Family("crypt_doors", MODELS, pages.SKINS, LOOKS, reach=40.0, shade=.55)

if __name__ == "__main__":
    run(FAMILY, __doc__)
