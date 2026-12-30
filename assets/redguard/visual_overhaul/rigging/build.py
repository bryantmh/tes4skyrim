"""Build the hideout's rigging, its coil of rope, slack line and cargo hook, and the double cupboard."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from joinery import Joiner, loft, material, shaped
from parts import beam, hang, lathe, sweep
from refine import unit
from remodel import Family, Look, run
from scans import Stuff
from skins import rope_skin

WOOD = Stuff("Wood067", relief=1.4, contrast=.9, gloss=.3, hue=.2)
SKINS = {"brown": partial(material, WOOD, (74, 40, 26), 1), "panel": partial(material, WOOD, (92, 50, 30), 2),
         "iron": partial(material, Stuff("Metal023", .5, relief=1.6, contrast=.8, gloss=.5, hue=.4), (62, 63, 70), 3, 512, .3),
         "tarred": partial(rope_skin, 256, 4, (.17, .09, .04), (.04, .02, .01), 56), "rope": partial(rope_skin, 256, 3, (.47, .36, .23), (.10, .07, .04), 56)}
#: One repeat of the rope's texture along it, for a rope of radius 1.
LAY = 9.0


def rope(model, path, radius, sides=8, tint=1.0):
    """A laid rope along `path`."""
    model.add("rope", sweep(path, radius, sides, (1.0, LAY * float(np.max(radius)))), tint)


def whipped(model, spot, way, radius, long=5.0):
    """Turns of thin cord bound tightly round a rope's end at `spot`."""
    turns = np.linspace(0, 2 * np.pi * 4, 33)
    side = unit(np.cross(way, (.3, .2, 1)))
    ring = np.cos(turns)[:, None] * side + np.sin(turns)[:, None] * np.cross(way, side)
    rope(model, spot + ring * radius + np.linspace(0, long, 33)[:, None] * way, .62, 4, .75)


def coil(shell):
    """A rope laid down flat in a tight spiral, its last turn thrown over the others and its end bound."""
    model, rng = Joiner(seed=1), np.random.default_rng(4)
    turns = np.linspace(0, 2 * np.pi * 4.6, 110)
    out = 44 - 6.9 * turns / (2 * np.pi)
    wander = np.interp(turns, np.linspace(0, turns[-1], 24), rng.uniform(-.7, .7, 24))
    lift = np.interp(turns, np.linspace(0, turns[-1], 30), rng.uniform(-.25, .5, 30))
    flat = np.column_stack([(out + wander) * np.cos(turns), (out + wander) * np.sin(turns), lift - .2])
    rope(model, flat, 3.7)
    whipped(model, flat[-1] + (0, 0, 0), unit(flat[-2] - flat[-1]), 3.6)
    over = np.linspace(0, 2 * np.pi * 1.15, 40)
    away = 37.5 - 9 * over / over[-1] + 1.4 * np.sin(2.3 * over)
    top = np.column_stack([away * np.cos(over), away * np.sin(over), 6.0 + .5 * np.sin(3 * over)])
    top = np.vstack([[(43.6, -3, .5), (42, -1.5, 3.2)], top[1:]])
    rope(model, top, 3.5, tint=.95)
    whipped(model, top[-1], unit(top[-2] - top[-1]), 3.4)
    return model


def line(shell):
    """A heavy line hung slack between two walls, its ends bound."""
    model = Joiner(seed=2)
    path = hang((-228, 0, 28), (228, 0, 28), 56.0, 29)
    rope(model, path, 3.9)
    for end, beside in ((0, 1), (-1, -2)):
        whipped(model, path[end] + 3 * unit(path[beside] - path[end]), unit(path[beside] - path[end]), 3.8, 7.0)
    return model


def hook(shell):
    """The cargo hook: a flat forged bar drawn out to a barbed point, a riveted collar and an eye for its rope."""
    model = Joiner(seed=3)
    spine = np.array([(-20, 0, 24), (-20, 0, 6), (-20, 0, -9), (-17.5, 0, -18), (-11.5, 0, -24.6), (-3, 0, -28.2), (5, 0, -27.4), (12.5, 0, -24.0),
                      (18.5, 0, -20.2), (23.6, 0, -17.2)])
    size = np.array([1, 1, 1.02, 1.08, 1.12, 1.08, .92, .7, .42, .03])
    section = beam(3.7, 3.7, .45)[:-1]
    along = np.gradient(spine, axis=0)
    loops = [spot + grow * (section[:, :1] * unit(np.array((way[2], 0, -way[0]))) + section[:, 1:] * (0, 1, 0)) for spot, way, grow in zip(spine, along, size)]
    model.add("iron", loft(np.array(loops), 3, crease=42.0, tile=60.0))
    barb = [np.array((x, y, z)) + np.array([(0, w, w), (0, -w, w), (0, -w, -w), (0, w, -w)]) for x, y, z, w in ((16.5, 0, -19.6, 1.5), (13.5, 0, -17.2, 1.0), (10.6, 0, -15.2, .05))]
    model.add("iron", loft(np.array(barb), 4, crease=30.0, tile=60.0))
    turns = np.linspace(0, 2 * np.pi, 15)
    model.add("iron", sweep(np.column_stack([-20 + 4.4 * np.cos(turns), 0 * turns, 26.4 + 4.4 * np.sin(turns)]), 1.5, 6, (.2, 60.0), (0, 1, 0)))
    for z in (15.0, 2.0):
        model.lay("iron", shaped, ((-24.5, -4.5), (-15.5, -4.5), (-15.5, 4.5), (-24.5, 4.5)), z - 1.6, z + 1.6, 2, bevel=.6)
        model.rivets("iron", [(-20, side * 4.4, z) for side in (-1, 1)], (0, 1, 0), 1.0)
    whipped(model, np.array((-20, 0, 4.0)), np.array((0, 0, 1.0)), 4.4, 9.0)
    return model


def door(model, low, high, hinge, front=32.0):
    """A cupboard door from x `low` to `high`: a frame, a raised panel, a knob, and two iron hinges on the side `hinge`."""
    foot, top, rail = -23.4, 34.0, 4.6
    for near, far in ((low, low + rail), (high - rail, high)):
        model.box("brown", (near, front - 2.2, foot), (far, front, top), 2, bevel=.5)
    for near, far in ((foot, foot + rail), (top - rail, top)):
        model.box("brown", (low + rail - .1, front - 2.2, near), (high - rail + .1, front - .15, far), 0, bevel=.5)
    model.box("panel", (low + rail - .4, front - 2.4, foot + rail - .4), (high - rail + .4, front - 1.3, top - rail + .4), 2, bevel=.2)
    model.box("panel", (low + rail + 1.6, front - 2.4, foot + rail + 1.6), (high - rail - 1.6, front - .3, top - rail - 1.6), 2, bevel=1.4)
    away = high - 2.4 if hinge == low else low + 2.4
    model.add("panel", lathe((away, front, 4.4), (0, 1, 0), ((-.3, .7), (.9, .6), (1.6, 1.3), (2.5, 1.55), (3.2, 1.1), (3.5, .02)), 10, (.3, 60.0)), .85)
    way = 1 if hinge == low else -1
    for z in (26.0, -14.6):
        near, far = sorted((hinge - .6 * way, hinge + 5.4 * way))
        model.box("iron", (near, front - .3, z - 1.5), (far, front + .45, z + 1.5), 0, bevel=.2)
        model.add("iron", lathe((hinge, front + .5, z - 2.0), (0, 0, 1), ((0, .02), (0, .75), (4, .75), (4, .02)), 7, (.2, 60.0)))
        model.rivets("iron", [(hinge + step * way, front + .4, z) for step in (2.0, 4.2)], (0, 1, 0), .45)


def cupboard(shell):
    """Two cupboards side by side on sawn feet: planked sides, a molded top and four paneled doors."""
    model = Joiner(seed=4, vary=.07)
    model.box("brown", (-48.8, -32, 33.8), (48.8, 32.9, 36), 0, bevel=.7)
    model.box("brown", (-48.3, -32, 32.6), (48.3, 32.4, 34.0), 0, bevel=.4)
    for x in (-48.0, 46.0):
        for low, high in zip(np.linspace(-32, 29.8, 5), np.linspace(-32, 29.8, 5)[1:]):
            foot = [-36 + 8 * max(0, 1 - abs(y) / 24) for y in (low, high)]
            model.lay("brown", shaped, ((low + .1, foot[0]), (high - .1, foot[1]), (high - .1, 33), (low + .1, 33)), x, x + 2, 0, bevel=.4, upright=True)
    for low, high in zip(np.linspace(-46.2, 46.2, 9), np.linspace(-46.2, 46.2, 9)[1:]):
        model.box("brown", (low + .1, -31.8, -28), (high - .1, -30.2, 33), 2, bevel=.3)
    for y in (-32.0, 29.6):
        model.lay("brown", shaped, ((-48, -36), (-40, -36), (-20, -31.6), (0, -28.4), (20, -31.6), (40, -36), (48, -36), (48, -24), (-48, -24)), y, y + 2.3, 1, bevel=.5)
    model.box("brown", (-46, -30, -25.5), (46, 29.6, -24), 0, bevel=.3)
    for near, far in ((-48.0, -45.6), (-1.8, 1.8), (45.6, 48.0)):
        model.box("brown", (near, 29.4, -24.2), (far, 31.9, 34), 2, bevel=.4)
    for low, high, hinge in ((-45.4, -23.75, -45.4), (-23.55, -1.9, -1.9), (1.9, 23.55, 1.9), (23.75, 45.4, 45.4)):
        door(model, low, high, hinge)
    return model


def uprights(shell):
    """The two dark ropes a goblin gate is drawn up on."""
    model, (low, high) = Joiner(seed=5), (shell.points[:, 2].min(), shell.points[:, 2].max())
    for x in (-152.0, 152.0):
        model.add("tarred", sweep([(x, -105.2, z) for z in np.linspace(low, high, 9)], 5.2, 9, (1.0, 5.2 * LAY)))
    return model


def catacomb_line(shell):
    """The long rope that hangs down the catacombs' shaft."""
    model = Joiner(seed=6)
    rope(model, [(0, 0, z) for z in np.linspace(-512, 512, 21)], 2.0, 8, 1.1)
    return model


FAMILY = Family("rigging", {"cv_rope": uprights, "ctrope01": catacomb_line, "hi_chest": cupboard, "hi_coil": coil, "hi_hook": hook, "hi_line2": line}, SKINS,
                {**dict.fromkeys(("brown", "panel"), Look(True, glossiness=35, specular=.5)), "iron": Look(True, glossiness=45, specular=.8, mirror=.15),
                 **dict.fromkeys(("rope", "tarred"), Look(True, glossiness=8, specular=.15))}, reach=12.0, shade=.65)

if __name__ == "__main__":
    run(FAMILY, __doc__)
