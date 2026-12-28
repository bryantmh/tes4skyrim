"""Build the palace's curved stairs with their wooden walls and handrails, the landing's rail, and the tiled inner balcony."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from compose import Cut, Set, composed
from joinery import Joiner
from parts import runs, sheet, sweep
from refine import unit
from remodel import Family, Look, run
from scans import Stuff, surface, tiled

WOOD = Stuff("Wood067", relief=1.5, contrast=.75, gloss=.3, hue=.15)
MARBLE = Stuff("Granite001A", relief=.5, contrast=.35, gloss=.5, hue=.1)
GLAZED = Stuff("Travertine009", relief=1.0, contrast=.7, gloss=.4, hue=.15)
#: The long white wedge laid into each tread, as its page draws it.
WEDGE = (Cut(((11, 12), (63, 15.4), (63, 16.4), (11, 20))),)
#: The stair is a quarter circle about MIDDLE between two radii, its lines TURN degrees apart, its steps RISE high.
MIDDLE, INNER, OUTER, RISE, TURN = 192.0, 128.0, 384.0, 25.6, 10.0
REPEAT = 256.0
#: The handrail's molded outline, as shares of its half width and half height.
RAIL = np.array([(1, -.75), (1, -.3), (.91, -.1), (.91, .15), (1, .35), (1, .72), (.94, .92), (.84, 1), (-.84, 1), (-.94, .92), (-1, .72),
                 (-1, .35), (-.91, .15), (-.91, -.1), (-1, -.3), (-1, -.75), (-.86, -1), (.86, -1), (1, -.75)])
#: A tread's front edge: how far it stands out over the riser, and how far below the tread, from its top to its foot.
NOSE = np.array([(0, 0), (1.9, 0), (2.6, -.5), (2.9, -1.4), (2.9, -2.6), (2.5, -3.5), (1.7, -4), (-.6, -4)])
#: The cove where a tread meets the wall, as (out of the wall, up).
COVE = np.array([(-1.3, -2.4), (1.6, -2.4), (1.6, .8), (.8, 2.2), (-1.3, 3.0), (-1.3, -2.4)])
#: The balcony's bands down its page: (share of the page, how far it stands out).
BANDS = ((0, 2.2), (.036, 2.2), (.041, 0), (.15, 0), (.155, 2.2), (.186, 2.2), (.191, .5), (.203, .5), (.207, 1.5), (.219, 1.5), (.223, 0), (.29, 0),
         (.37, 0), (.452, 0), (.457, 2.4), (.484, 2.4), (.489, 0), (.62, 0), (.76, 0), (.893, 0), (.899, 2.0), (.975, 2.0), (.98, 0), (1, 0))


def ring(degrees, radius):
    """Places (x, y) on the stair's circle at `degrees` and `radius`."""
    turn = np.radians(degrees)
    return np.stack(np.broadcast_arrays(MIDDLE + radius * np.cos(turn), MIDDLE + radius * np.sin(turn)), -1)


def at(places, z):
    """(x, y) `places` with the height `z`."""
    height = np.broadcast_to(np.asarray(z, float), places.shape[:-1])
    return np.concatenate([places, height[..., None]], -1)


def grid(across, down):
    """The uvs of a sheet from its shares `across` and `down` the page."""
    return np.dstack(np.broadcast_arrays(np.asarray(across, float)[None], np.asarray(down, float)[:, None]))


def step(model, number):
    """The riser at line `number` and the tread behind it: a stone slab with a rounded nosing over a tiled face."""
    line, level = -90 - TURN * number, -128 + RISE * (number + 1)
    along, share = np.linspace(OUTER, INNER, 5), np.linspace(0, 1, 5)
    ahead = np.radians(line + 90)
    front, foot = np.array([np.cos(ahead), np.sin(ahead)]), ring(line, along)
    model.add("116_7", sheet(np.stack([at(foot, level), at(foot, level - RISE)]), grid(share, (0, 1))))
    if number == 9:
        return
    top = np.array([at(ring(turn, along), level) for turn in (line, line - TURN / 2, line - TURN)])
    down = 1 - np.array((0, .5, 1))[:, None] * (1 - .32 * share)
    model.add("116_8", sheet(top, np.dstack(np.broadcast_arrays(share[None], down)), flip=True))
    nose = np.array([at(foot + out * front, level + low) for out, low in NOSE])
    model.add("116_8", sheet(nose, grid(share, .97 - np.linspace(0, .2, len(NOSE)))))


def boards(model, number, radius, low, high, inward):
    """Boards bent round one step's share of a wall of `radius` from course `low` to `high`, facing the stair's middle if `inward`."""
    turns = np.linspace(-90 - TURN * number, -100 - TURN * number, 3)
    for course in range(low, high):
        bottom = -128 + RISE * course
        rows = np.array([(RISE, 1.1), (RISE - 1.3, 0), (1.3, 0), (0, 1.1)])
        points = np.array([at(ring(turns, radius + (deep if inward else -deep)), bottom + z) for z, deep in rows])
        uv = grid(-np.radians(turns) * radius / REPEAT + .37 * course, (128 - bottom - rows[:, 0]) / REPEAT)
        model.add("289_20", sheet(points, uv, flip=not inward), 1 + .13 * np.sin(course * 5.1 + 2))


def stair(shell):
    """The stair turning as it rises: ten risers, a tall wall of bent boards outside and a closed one inside."""
    model = Joiner(seed=1)
    for number in range(10):
        step(model, number)
    for number in range(9):
        boards(model, number, OUTER, number + 1, 10, True)
        boards(model, number, OUTER + 3, number + 1, 10, False)
        boards(model, number, INNER, 0, number + 1, True)
        turns = np.linspace(-90 - TURN * number, -100 - TURN * number, 3)
        path = at(ring(turns, OUTER - .5), -125.6 + RISE * (number + 1))
        model.add("289_20", sweep(path, 1.0, COVE, (.05, REPEAT), (0, 0, 1), turned=True), .8)
    return model


def mirrored(build, axis, shell):
    """The model `build` makes, mirrored along `axis`."""
    model = build(shell)
    for parts in model.rows.values():
        for number, part in enumerate(parts):
            part = part.reshape(-1, 3, part.shape[1])[:, ::-1].reshape(part.shape).copy()
            part[:, [axis, axis + 3]] *= -1
            parts[number] = part
    return model


def molded(model, middle, side, half, tall):
    """A molded rail through the points `middle`, `half` wide each way along `side` (one way a point) and `tall` high each way."""
    outline = RAIL * (half, tall)
    loops = middle[:, None] + outline[None, :, :1] * side[:, None] + outline[None, :, 1:] * (0, 0, 1)
    long, around = runs(middle) / REPEAT, runs(outline) / REPEAT
    out = loops[1, 1] - middle[1]
    flip = np.cross(loops[2, 0] - loops[1, 0], loops[1, 1] - loops[1, 0]) @ out < 0
    for edge in range(len(RAIL) - 1):
        uv = np.dstack(np.broadcast_arrays(long[:, None], around[None, edge:edge + 2]))
        model.add("289_20", sheet(loops[:, edge:edge + 2], uv, flip=flip))
    for end, beside in ((0, 1), (-1, -2)):
        model.add("289_20", closed(loops[end], middle[end], middle[end] - middle[beside]), .85)
    return model


def closed(loop, center, way):
    """A fan over the end `loop` of a rail about `center`, facing `way`."""
    fan = np.stack([np.broadcast_to(center, loop[1:].shape), loop[:-1], loop[1:]], 1)
    if np.cross(fan[:, 1] - center, fan[:, 2] - center).sum(0) @ way < 0:
        fan = fan[:, ::-1]
    return np.dstack([fan, np.broadcast_to(unit(way), fan.shape), fan[..., [2, 0]] / REPEAT]).reshape(-1, 8)


def handrail(shell):
    """The quarter circle of handrail over the stair's wall."""
    turns = np.linspace(90, 180, 19)
    side = at(ring(turns, 1.0) - MIDDLE, 0)
    return molded(Joiner(seed=2), at(ring(turns, OUTER) - (0, 2 * MIDDLE), 0), side, 16.0, 8.0)


def landing_rail(shell):
    """The landing's crescent rail, swelling out over the floor below between two square ends."""
    y = np.r_[-128, np.linspace(-112, 112, 17), 128]
    x = np.where(np.abs(y) <= 112, 8 + 48 * np.cos(np.clip(np.abs(y) / 112, 0, 1) * np.pi / 2), 8)
    return molded(Joiner(seed=3), np.column_stack([x, y, np.full(len(y), 8.0)]), np.tile((1.0, 0, 0), (len(y), 1)), 24.0, 8.0)


#: The balcony's plan at its floor, at its foot, and inside its parapet; each open at the wall, x = 64.
PLAN, FOOT = np.array([(64, -192), (-64, -128), (-64, 128), (64, 192)], float), np.array([(64, -32), (64, -32), (64, 32), (64, 32)], float)
WITHIN = np.array([(64, -160), (-32, -112), (-32, 112), (64, 160)], float)
#: Which way each corner of the plan moves when it grows, staying in the plane of the wall.
CORNER_WAYS = np.array([(0, -1.12), (-1, -.62), (-1, .62), (0, 1.12)])


def body(model):
    """The balcony's outside: three tiled sides with raised bands, upright round the parapet and drawn in to the foot below it."""
    down = np.array([share for share, _ in BANDS])
    low = np.clip(down - .29, 0, 1) / .71
    rings = np.array([at(PLAN + (FOOT - PLAN) * taper + CORNER_WAYS * out, 64 * (1 - share / .29) if share < .29 else -160 * taper)
                      for (share, out), taper in zip(BANDS, low)])
    steps = np.linspace(0, 1, 5)
    for side, (whole, narrow) in enumerate((((1, 0), (.83, 0)), ((0, 2), (.75, 1.25)), ((1, 0), (1, .17)))):
        ends = np.array(whole) + (np.array(narrow) - whole) * low[:, None]
        across = ends[:, :1] + (ends[:, 1:] - ends[:, :1]) * steps
        spots = rings[:, side, None] + (rings[:, side + 1] - rings[:, side])[:, None] * steps[None, :, None]
        model.add("113_4", sheet(spots, np.dstack([across, np.repeat(down[:, None], 5, 1)]), flip=True))


def balcony(shell):
    """The tiled balcony: its body, the parapet's inside, a coping of small tiles, and the inlaid floor."""
    model = Joiner(seed=4)
    body(model)
    bands = [(share, out) for share, out in BANDS if share <= .29]
    coping = np.array([(0, -3.4), (3.6, -3.4), (4.4, -2.4), (4.4, 0), (3.6, 1.2), (2.4, 1.6)])
    loops = np.array([at(PLAN + CORNER_WAYS * out, 64 + z) for out, z in coping] + [at(WITHIN - CORNER_WAYS * out, 64 + z) for out, z in coping[::-1]])
    along = runs(loops.mean(1))
    for side, repeats in enumerate((1, 2, 1)):
        rows = np.array([at(WITHIN - CORNER_WAYS * out * .55, 64 * (1 - share / .29))[[side + 1, side]] for share, out in bands])
        model.add("113_4", sheet(rows, grid((0, repeats), [share for share, _ in bands]), flip=True))
        model.add("113_6", sheet(loops[:, side:side + 2], grid((0, repeats), along / along[-1])))
    steps = np.linspace(0, 1, 5)
    floor = np.array([[(-32 + 96 * t, -112 - 48 * t, 0), (-32 + 96 * t, 112 + 48 * t, 0)] for t in steps])
    model.add("113_10", sheet(floor, np.array([[(.85 + .15 * t, 1 - t), (.15 - .15 * t, 1 - t)] for t in steps])))
    return model


SKINS = {
    "289_20": partial(surface, "289_20", WOOD, blur=3.0, sharp=1.1),
    "116_7": partial(tiled, "116_7", "palace00", bright=1.0, fine=1.6),
    "116_8": partial(composed, "116_8", [Set(WEDGE, MARBLE, paint=(196, 194, 184), lift=2.0, corner=1.0, bevel=2.0, ragged=1.0, gap=2.0, vary=0.0, keep=0.0)],
                     GLAZED, blur=5, form=.3, folder="palace00"),
    "113_4": partial(tiled, "113_4", "palace00", 128, 64, 8, 1.0, 3.0), "113_6": partial(tiled, "113_6", "palace00", bright=1.0, fine=1.6),
    "113_10": partial(tiled, "113_10", "palace00", 32, 64, 16, 1.0, 2.5)}
GLASSY = dict.fromkeys(("116_7", "113_4", "113_6", "113_10"), Look(True, glossiness=80, specular=.9))
FAMILY = Family("palace_stairs", {"pistbrst": stair, "pintbrst": partial(mirrored, stair, 1), "pistcrrl": handrail, "pintcrrl": partial(mirrored, handrail, 0),
                                  "pifrrail": landing_rail, "piintbal": balcony}, SKINS,
                {**GLASSY, "289_20": Look(True, glossiness=40, specular=.5), "116_8": Look(True, glossiness=60, specular=.7)}, reach=30.0, shade=.6)

if __name__ == "__main__":
    run(FAMILY, __doc__)
