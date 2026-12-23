"""Build the palace interior's woodwork: chamfered posts and beams, the grooved columns, and the tiled lamp dishes."""
from dataclasses import replace
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from overhaul_build import source_image
from ornament import jointed
from parts import beam, runs, sheet, sweep
from refine import unit
from remodel import Family, Look, Model, run
from scans import Stuff, cut, leveled, surface
from skins import Skin, noise, source_pixels, step

WOOD = Stuff("Wood067", relief=1.5, contrast=.75, gloss=.26, hue=.15)
OLD_WOOD = Stuff("Wood062", relief=1.8, contrast=1.1, gloss=.18)
REPEAT = 256.0


def tiled(stem, folder, down=5, across=43, scale=16):
    """A page of glazed tiles, `down` by `across`, each in the color the source of the scene `folder` paints there."""
    pixels = source_pixels(source_image(stem, folder))
    rows, cols = (np.minimum(((np.arange(n) + .5) * size / n).astype(int), size - 1) for n, size in zip((down, across), pixels.shape))
    shape = tuple(n * scale for n in pixels.shape[:2])
    y, x = np.mgrid[:shape[0], :shape[1]] / scale
    tall, wide = pixels.shape[0] / down, pixels.shape[1] / across
    shade, laid = jointed(y / tall, x / wide, tall, wide)
    pick = np.minimum((y / tall).astype(int), down - 1), np.minimum((x / wide).astype(int), across - 1)
    tone, relief = cut(Stuff("Concrete034", relief=.5, contrast=.5), shape, 3, tiling=True)
    color = pixels[np.ix_(rows, cols)][pick] * shade * tone
    return leveled(Skin(color, 5 * laid + relief, np.clip(.15 + .5 * laid, 0, 1).astype(np.float32)), pixels, .85)


def embers(size=512):
    """Banked coals: gray, ashy lumps with fire in the gaps between them."""
    tone, relief = cut(Stuff("Rock030", .35, relief=1.0, contrast=1.0), (size, size), 5, tiling=True)
    lumps = noise((size, size), (13, 13), 3, 8, .5)
    low = step(.12, -.02, np.abs(lumps) + .05 * relief) * step(-.9, .5, noise((size, size), (4, 4), 3, 9, .5))
    ash, fire = np.array((.16, .135, .12)) * tone, np.array((1.0, .33, .05)) * (.55 + .45 * low[..., None])
    return Skin(np.clip(ash + (fire - ash) * low[..., None], 0, 1), 14 * np.clip(np.abs(lumps), 0, .6) + 2 * relief, np.full((size, size), .05, np.float32))


def timber(model, skin, low, high, bevel=.2):
    """A hewn, chamfered timber filling the box from `low` to `high`, its grain along the longest side."""
    low, high = np.array(low, float), np.array(high, float)
    half, middle = (high - low) / 2, (high + low) / 2
    axis = half.argmax()
    count = max(3, int(2 * half[axis] / 40))
    path = np.repeat(middle[None], count, 0)
    path[:, axis] = np.linspace(low[axis], high[axis], count)
    worn = 1 + np.random.default_rng(int(abs(low).sum())).uniform(-.012, .004, count)
    worn[[0, -1]] = 1
    up, wide = ((0, 1, 0), 0) if axis == 2 else ((0, 0, 1), 1)
    outline = beam(half[wide], half[up.index(1)], bevel)
    model.add(skin, sweep(path, worn, outline, (runs(outline)[-1] / REPEAT, REPEAT), up=up, turned=True))


def timbers(boxes, shell, skin, bevel):
    """A model of chamfered timbers in the place of the source's `boxes`."""
    model = Model()
    for low, high in boxes:
        timber(model, skin, low, high, bevel)
    return model


def grooved_column(shell):
    """The six-sided column: rounded corners, and the dark line the source paints down each face cut as a groove."""
    corners = np.array([(24, 0), (12, 21), (-12, 21), (-24, 0), (-12, -21), (12, -21)], float)
    outline = []
    for start, end in zip(corners, np.roll(corners, -1, 0)):
        out = unit((start + end) / 2)
        outline += [start + (end - start) * t - out * deep for t, deep in
                    ((.05, .25), (.14, 0), (.43, 0), (.46, 2.4), (.54, 2.4), (.57, 0), (.86, 0), (.95, .25))]
    path = np.column_stack([np.zeros((5, 2)), np.linspace(-128, 128, 5)])
    model = Model()
    model.add("117_8", sweep(path, 1.0, np.array(outline + outline[:1]), (3.0, REPEAT), up=(0, 1, 0)))
    return model


def loft(loops, uv):
    """Corner rows joining closed `loops` (m,k,3) and facing outward, each side flat, drawn with `uv`(side, points)."""
    loops = np.concatenate([loops, loops[:, :1]], 1)
    spots = [(loops[:, i:i + 2], uv(i, loops[:, i:i + 2])) for i in range(loops.shape[1] - 1)]
    rows = np.concatenate([sheet(points, place) for points, place in spots])
    a, b, c = np.moveaxis(rows[:, :3].reshape(-1, 3, 3) - loops.mean((0, 1)), 1, 0)
    outward = (np.cross(a, b) * c).sum() > 0
    return rows if outward else np.concatenate([sheet(points, place, flip=True) for points, place in spots])


def on_grain(across, side, points):
    """Texture places of a board's edge, its grain running along that edge and the axis `across` it."""
    return np.dstack([points @ unit(points[1, 1] - points[1, 0]), points[..., across]]) / REPEAT


def on_foot(side, points):
    """Texture places of the lamp's foot, its grain running round it."""
    way = unit(points[0, 1] - points[0, 0])
    return np.dstack([points @ way, runs(points[:, 0])[:, None].repeat(2, 1)]) / REPEAT


def dish(model, center, plan, tiles="blue"):
    """A tiled dish on `plan` (unit corners): flared sides, a thick rim, and a heap of coals; its foot is at `center`,
    its glaze is cream or `tiles`."""
    rings = ((.1, 0), (8.2, 0), (8.6, .9), (15.2, 6.6), (16.2, 6.8), (16.2, 8.3), (14.4, 8.3), (13.0, 5.6))
    down = np.array((1.0, 1.0, .92, .34, .2, .02, .0, .2))
    loops = np.array([np.column_stack([half * plan, np.full(len(plan), z)]) for half, z in rings]) + center

    def around(side, points):
        """The tiles run round the dish, three tenths of the page to a side."""
        place = (points - points[-1].mean(0)) @ unit(points[-1, 1] - points[-1, 0])
        return np.dstack([.3 * side + .15 + place * .3 / 32, np.repeat(down[:, None], 2, 1)])

    model.add(tiles, loft(loops, around))
    steps = np.linspace(0, 1, 6)
    ring = np.concatenate([plan, plan[:1]])
    spots = np.concatenate([plan[i] + (ring[i + 1] - plan[i]) * np.linspace(0, 1, 4, endpoint=False)[:, None] for i in range(len(plan))])
    heap = 13.4 * steps[:, None, None] * np.concatenate([spots, spots[:1]])[None]
    bumps = .7 * np.sin(1.3 * heap[..., 0] + 1) * np.sin(1.1 * heap[..., 1] + 2)
    height = 5.9 + 1.9 * (1 - steps[:, None] ** 2) + bumps * (steps[:, None] < 1)
    model.add("117_4", sheet(np.dstack([heap, height]) + center, heap / 27 + .5))


def bracket(model, skin, profile, half, across, bevel=1.2):
    """A sawn board of outline `profile`, `half` as thick at each of its corners along the axis `across`, edges chamfered."""
    profile, half = np.asarray(profile, float), np.asarray(half, float)
    small = profile + bevel * 1.4 * unit(profile.mean(0) - profile)
    loops = []
    for ring, side in ((small, -half), (profile, bevel - half), (profile, half - bevel), (small, half)):
        loops.append(np.insert(ring, across, side, axis=1))
    turn = 1 if np.cross(loops[2][1] - loops[2][0], loops[2][2] - loops[2][1])[across] > 0 else -1
    model.add(skin, loft(np.array([loop[::turn] for loop in loops]), partial(on_grain, across)))
    for loop, way in ((loops[0], -1), (loops[-1], 1)):
        fan = np.stack([np.broadcast_to(loop[0], loop[2:].shape), loop[1:-1], loop[2:]], 1)
        fan = fan if turn * way > 0 else fan[:, ::-1]
        facing = np.broadcast_to(unit(np.cross(fan[:, 1] - fan[:, 0], fan[:, 2] - fan[:, 0]))[:, None], fan.shape)
        model.add(skin, np.dstack([fan, facing, np.dstack([fan[..., 2], fan[..., 1 - across]]) / REPEAT]).reshape(-1, 8))


SQUARE = np.array([(1, -1), (1, 1), (-1, 1), (-1, -1)], float)
HEXAGON = np.array([(1, 0), (.5, .875), (-.5, .875), (-1, 0), (-.5, -.875), (.5, -.875)])


def standing_lamp(shell):
    """The tall wall bracket on its foot, with a dish of coals."""
    model = Model()
    bracket(model, "289_20", [(-29, -64), (-29, 59), (3, 83.5), (19, 83.5), (19, 75), (-13, -64)], [8] * 6, 0)
    foot = np.array([(16, -29, -69), (16, -5, -69), (-16, -5, -69), (-16, -29, -69)], float)
    top = np.array([(8.6, -29, -60), (8.6, -12, -60), (-8.6, -12, -60), (-8.6, -29, -60)], float)
    model.add("289_20", loft(np.array([foot, foot + (0, 0, 2), top, top * (0, 1, 1)]), on_foot))
    dish(model, np.array((0, 11, 83.0)), SQUARE, "cream")
    return model


def wall_lamp(shell):
    """The short slanted bracket with a dish of coals."""
    model = Model()
    bracket(model, "132_0", [(-21, 0), (-21, -32), (11, 24.5), (-5, 24.5)], [8, 4.5, 4.5, 8], 1)
    dish(model, np.array((3, 0, 24.0)), SQUARE)
    return model


def hanging_dish(shell):
    """The six-sided dish alone."""
    model = Model()
    dish(model, np.zeros(3), HEXAGON)
    return model


POST = partial(timbers, skin="289_20", bevel=.2)
MODELS = {
    "piclm000": partial(POST, [((-16, -16, -108), (16, 16, 112))]),
    "piclm001": partial(POST, [((-16, -16, -416), (16, 0, -376)), ((-16, -16, -376), (16, 16, 376)), ((-16, -16, 376), (16, 0, 384))]),
    "piclm002": partial(POST, [((-16, 0, -416), (16, 16, -376)), ((-16, -16, -376), (16, 16, 248)), ((-16, 0, 248), (16, 16, 384))]),
    "piclm003": partial(POST, [((-128, -16, -8), (114, 16, 8))]), "piclm004": partial(POST, [((-176, -16, -8), (176, 16, 8))]),
    "piclm005": partial(POST, [((-48, -16, 0), (64, 16, 16))]),
    "piclm006": partial(timbers, [((-64, 0, -256), (0, 64, 320))], skin="16_9", bevel=.16),
    "piclm007": grooved_column, "pilight0": standing_lamp, "pilight1": wall_lamp, "pilight2": hanging_dish}
SKINS = {"289_20": partial(surface, "289_20", WOOD, blur=3.0, joints=2.0, sharp=1.1), "132_0": partial(surface, "132_0", WOOD, blur=3.0),
         "16_9": partial(surface, "16_9", OLD_WOOD, blur=3.0, joints=4.0, sharp=1.2),
         "117_8": partial(surface, "117_8", replace(WOOD, turn=90), scale=16, blur=2.0),
         "cream": partial(tiled, "113_6", "catacomb"), "blue": partial(tiled, "113_6", "palace00"), "117_4": embers}
LOOKS = {page: Look(glossiness=35, specular=.5) for page in SKINS}
LOOKS |= {"cream": Look(glossiness=80, specular=1.0), "blue": Look(glossiness=80, specular=1.0), "117_4": Look(glossiness=10, specular=.1)}
FAMILY = Family("palace", MODELS, SKINS, LOOKS, reach=30.0, shade=.6, thin=.25)

if __name__ == "__main__":
    run(FAMILY, __doc__)
