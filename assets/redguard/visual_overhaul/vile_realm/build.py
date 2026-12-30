"""Build Clavicus Vile's realm: the arched stone bridge, the mossy doorway filled with water, and the glowing Oblivion sign."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import settled
from joinery import material, shaped
from plated import Drawing, carve
from refine import Shell, chains, crosses, unit
from relief import Layer, box, carved, every, less, oval, rim, stroke, within
from remodel import Family, Look, Model, run
from scans import Stuff, surface
from setpiece import add_faces, boxed

STONE = Stuff("Rock030", relief=2.6, contrast=1.1, gloss=.14, hue=.2)
MOSS, WATER = Stuff("Rock058", relief=3.0, contrast=1.1, gloss=.12, hue=.3), Stuff("Concrete034", .8, relief=.6, contrast=.6, gloss=.8, hue=.1)
#: The middle of the bridge's arch on its page, and the radius of its outer edge.
MIDDLE, OUTER = (128, 146), 146
#: How far the water in the doorway reaches into the stone around it, and stands in from its back, to close the worn edges.
TUCK, INSET = 5.0, 3.0
#: How deep the baked shadows are.
SHADE = .6


# ---------------------------------------------------------------------------
# The bridge's pages
# ---------------------------------------------------------------------------

def spokes(wide, inner, outer, *degrees):
    """Lines across the arch between two radii, `degrees` from its top."""
    turns = np.radians(np.array(degrees, float))
    return [stroke(wide, *((MIDDLE[0] + r * np.sin(a), MIDDLE[1] - r * np.cos(a)) for r in (inner, outer))) for a in turns]


RING, FOOT = rim(oval(*MIDDLE, OUTER), 25), oval(*MIDDLE, 113)
VOUSSOIRS = less(RING, *spokes(1.8, 118, 150, *np.arange(-60, 61, 10.9)))
ROUGH = within(FOOT, every(*spokes(1.8, 60, 114, -56, -47, -36, -28, -17, -6, 5, 13, 24, 33, 41, 52), rim(oval(*MIDDLE, 93), 1.8)))
LAYERS = {"280_9": (Layer(rim(oval(*MIDDLE, 120), 7), 4.5, STONE, lift=9.0, dome=5.0), Layer(VOUSSOIRS, 3.0, STONE, lift=10.0), Layer(ROUGH, -2.6, STONE, (22, 24, 30), lift=9.0, wear=.0)),
          "280_11": (Layer(box(5, 4, 59, 59, 2), 2.4, STONE, lift=9.0),)}


def bridge(shell):
    """The bridge: its arch stones, their molding and the coping cut, its paving worn."""
    model, shell = Model(), settled(boxed(shell, ("080808",), "280_10", 160.0))
    carve(model, shell.on(*LAYERS), Drawing(LAYERS), 6.0, (5, 4, 2, 2))
    add_faces(model, shell.on("280_10").split(40).softened(1, .3, 40), 40)
    return model


# ---------------------------------------------------------------------------
# The doorway and the sign
# ---------------------------------------------------------------------------

def tucked(pane):
    """The upright water `pane` run a little into the posts and the lintel, its picture staying where the source has it."""
    flat, points = pane.points * (1, 0, 1) + (0, 1, 0), pane.points.copy()
    picture = np.linalg.lstsq(flat[pane.faces.ravel()], pane.uv.reshape(-1, 2), rcond=None)[0]
    points += np.column_stack([np.sign(points[:, 0]) * TUCK, np.full(len(points), -INSET), (points[:, 2] > 1) * TUCK])
    return Shell(points, pane.faces, ((points * (1, 0, 1) + (0, 1, 0)) @ picture)[pane.faces], pane.page)


def doorway(shell):
    """The door's mossy posts and lintel, their corners worn, and the water that shines between them, in no shadow."""
    model = Model()
    add_faces(model, boxed(shell.on("291_0"), ("291_0",), "291_0", 150.0).split(14).softened(1, .35, 40), 40)
    model.add("290_0", tucked(shell.on("290_0")).rows(30), 1 / (1 - SHADE))
    return model


def rounder(line, turn=50.0):
    """A closed outline with every corner under `turn` degrees cut twice, so its curves run smooth and its points stay."""
    for _ in range(2):
        before, after = line - np.roll(line, 1, 0), np.roll(line, -1, 0) - line
        gentle = (unit(before) * unit(after)).sum(1) > np.cos(np.radians(turn))
        line = np.array([spot for here, back, ahead, soft in zip(line, before, after, gentle) for spot in ((here - .25 * back, here + .25 * ahead) if soft else (here,))])
    return line


def sign(shell):
    """The sign of Oblivion, its hooked ring and its pupil cut from one thick glowing plate with a raised heart."""
    model, normal = Model(), crosses(shell.points, shell.faces)
    front = shell.pick(normal[:, 1] > .9 * np.linalg.norm(normal, axis=1))
    for number, line in enumerate(chains([tuple(edge) for edge in front.open_edges()])):
        outline = rounder(front.points[line[:-1]][:, [0, 2]])
        model.add("291_1", shaped(outline, -3.0, 3.0, 1, seed=number, bevel=1.4, crease=30.0))
    return model


def drawn(page):
    """A carved page, looked up here so a worker can paint it."""
    return carved(page, STONE, LAYERS[page], blur=3.0, form=.4, bright=1.1, tiling=False, scale=16 if page == "280_11" else 8)


SKINS = {page: partial(drawn, page) for page in LAYERS} | {
    "280_10": partial(surface, "280_10", STONE, blur=3.0, form=1.0), "291_0": partial(surface, "291_0", MOSS, blur=9.0, form=1.0),
    "290_0": partial(surface, "290_0", WATER, blur=.8, form=.3), "291_1": partial(material, WATER, (0, 84, 130), 3, 512, .05)}
FAMILY = Family("vile_realm", {"vr_bridg": bridge, "vr_door": doorway, "vr_oht": sign}, SKINS,
                {**{page: Look(True, glossiness=16, specular=.3) for page in SKINS}, "290_0": Look(True, glossiness=80, specular=.9, glow=.8), "291_1": Look(glossiness=70, specular=.8, glow=.9)},
                reach=30.0, shade=SHADE)

if __name__ == "__main__":
    run(FAMILY, __doc__)
