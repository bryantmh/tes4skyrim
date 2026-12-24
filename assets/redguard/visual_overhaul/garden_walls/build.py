"""Build the ruined garden walls: plaster over a foot of carved tiles, with broken sandstone where the wall has fallen."""
from functools import partial
from pathlib import Path
import runpy
import sys

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import settled
from relief import Layer, broken, box, carved, emboss, every, oval, polygon, rim, stroke
from remodel import Family, Look, Model, run
from scans import Stuff
from setpiece import add_faces

TOWN = runpy.run_path(str(SOURCE.parent / "town/pages.py"))
TILE = Stuff("Granite001A", relief=1.6, contrast=.8, gloss=.2, hue=.1)
PLASTER = Stuff("PaintedPlaster006", relief=2.6, contrast=1.0, hue=.15)
CLAY = Stuff("Concrete034", relief=1.6, contrast=1.4, gloss=.2)
ROWS = [(x, y) for y in (15.5, 240.5) for x in (16, 48, 80, 112)]


def rosette(x, y):
    """A tile's flower: four pointed petals round a boss."""
    return every(*(polygon((x, y), (x + 4 * a - 3 * b, y + 4 * b + 3 * a), (x + 9.5 * a, y + 9.5 * b), (x + 4 * a + 3 * b, y + 4 * b - 3 * a))
                   for a, b in ((1, 0), (0, 1), (-1, 0), (0, -1))))


#: The tiles with a flower in a raised ring; a plaster bead over them; and cracks.
LAYERS = (Layer(every(*(oval(x, y, 2.6) for x, y in ROWS)), 4.6, CLAY, (150, 112, 66), 6.0, 5.0), Layer(every(*(rosette(x, y) for x, y in ROWS)), 3.8, CLAY, (138, 98, 58), 6.0, 3.0),
          Layer(every(*(rim(oval(x, y, 12.6), 2.0) for x, y in ROWS)), 3.8, CLAY, (112, 58, 42), 6.0, 2.0), Layer(every(*(box(x - 15, y - 14.2, x + 15, y + 14.2, 1.5) for x, y in ROWS)), 2.6, TILE, (124, 58, 44), 9.0),
          Layer(stroke(3.4, (-9, 32.2), (137, 32.2)), 2.8, PLASTER, (120, 84, 58), 6.0, 3.0),
          Layer(every(stroke(1.1, (22, 60), (27, 78), (24, 90), (33, 112), (31, 124)), stroke(.9, (33, 112), (46, 121), (52, 134)), stroke(1.0, (98, 190), (92, 170), (97, 152), (88, 138))), -1.0, PLASTER, (74, 44, 30), 7.0, flat=True))


def plaster_page():
    """The walls' page: flaking plaster between two rows of tiles."""
    return carved("130_1", PLASTER, LAYERS, blur=5.0, form=.7)


def wall(shell, amount=5.0):
    """A stretch of wall: its faces carved, its broken ends torn `amount` deep."""
    model, shell = Model(), settled(shell)
    emboss(model, shell, "130_1", LAYERS, 7.0, limit=(9, 5, 3, 3))
    ends = shell.on("131_1").split(12)
    add_faces(model, ends, 40, .05)
    return broken(model, ends.points[ends.faces].mean(1), amount, 13.0, 8.0, 26.0, int(abs(shell.points).sum()) % 97)


MODELS = {"pkwall01": partial(wall, amount=2.5), "pkwall02": wall, "pkwall03": partial(wall, amount=2.5), "pkwall04": wall, "pkwall05": wall}
SKINS = {"130_1": plaster_page, "131_1": TOWN["SKINS"]["131_1"]}
FAMILY = Family("garden_walls", MODELS, SKINS, {page: Look(True, glossiness=16, specular=.25) for page in SKINS}, reach=45.0, shade=.6)

if __name__ == "__main__":
    run(FAMILY, __doc__)
