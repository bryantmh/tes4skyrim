"""The striding lion of the throne hall, modeled in glazed brick: white and tawny over cobalt, in a red border."""
from functools import lru_cache

import numpy as np

from mold import Mold, scaled
from relief import box, every, oval, polygon, stroke
from scans import Stuff, cut
from skins import Skin, noise, step

GLAZE = Stuff("Concrete034", .6, relief=.8, contrast=.6, gloss=.6, hue=.2)
#: The lion's white parts from its far legs forward, and its tawny mane and belly, in source pixels.
WHITES = (((90, 66), (100, 68), (103, 80), (95, 87), (84, 91), (79, 98), (81, 104), (69, 104), (70, 92), (74, 85), (85, 82), (88, 74)),
          ((165, 73), (180, 71), (181, 78), (173, 86), (167, 92), (164, 99), (171, 102), (170, 106), (158, 105), (156, 94), (161, 84)),
          ((88, 47), (100, 44), (166, 44), (168, 58), (127, 60), (127, 69), (122, 74), (104, 72), (92, 72), (89, 68), (90, 57), (94, 51)),
          ((104, 64), (124, 64), (122, 84), (122, 92), (126, 99), (135, 102), (134, 106), (126, 104), (118, 98), (111, 97), (110, 88), (109, 78)),
          ((186, 60), (195, 60), (197, 70), (205, 75), (208, 86), (214, 96), (222, 101), (229, 103), (227, 105), (218, 105), (210, 98), (204, 89), (196, 82), (192, 72), (185, 70)),
          ((212, 30), (218, 30), (226, 37), (231, 44), (229, 47), (222, 46), (223, 55), (216, 54), (210, 58), (208, 50), (211, 42)))
MANE = ((168, 41), (174, 37), (186, 34), (198, 28), (203, 24), (211, 24), (215, 30), (213, 42), (210, 50), (206, 58), (207, 68), (203, 72), (196, 60), (185, 60), (184, 71), (166, 72), (167, 56))
BELLY = ((127, 60), (168, 58), (168, 72), (150, 73), (127, 71))
TAIL = ((98, 47), (84, 49), (76, 52), (68, 58), (60, 65), (52, 71), (44, 75.5), (34, 77.5), (25, 76), (19, 69))
#: White tiles set in the border, (x, y).
STUDS = tuple((x, y) for x in (36, 73, 109, 146, 183, 219) for y in (9.5, 117))


def coat(x, y):
    """How deep each place lies in the lion's tawny hair and in its white hide."""
    tawny = every(polygon(*MANE), polygon(*BELLY))(x, y)
    white = every(*(polygon(*part) for part in WHITES), stroke(2.6, *TAIL), oval(19, 69, 2.8, 2.4), oval(203, 30, 2.4, 3.4))(x, y)
    return tawny, white


@lru_cache(None)
def beast():
    """The lion's body over its panel: each part rounded, muscles under the hide, the mane in rows of locks."""
    mold = Mold(256, 128)
    for part in (*WHITES, MANE, BELLY):
        mold.high[:] = np.maximum(mold.high, 3.2 * np.tanh(np.maximum(polygon(*part)(mold.x, mold.y), 0) / 3.4))
    mold.strand(TAIL, np.linspace(1.9, 1.1, len(TAIL)), 1.1)
    mold.ball(19, 69, 2.8, 2.4, 2.2)
    for x, y, wide, tall, high, turn in ((110, 60, 13, 11, 1.3, 20), (190, 66, 6, 9, 1.4, -10), (150, 51, 18, 5, .7, 0), (218, 36, 4.5, 3.4, 1.2, 40)):
        mold.ball(x, y, wide, tall, high, 2.9, turn, soft=1.2)
    rng, inside = np.random.default_rng(8), polygon(*MANE)
    for y in np.arange(68, 27, -4.6):
        for x in np.arange(168, 212, 5.2):
            if inside(np.array(x), np.array(y)) > 1.0:
                mold.leaf(x + rng.uniform(-1, 1), y, 118 + rng.uniform(-14, 14), 8.0, 2.3, 1.5, 2.6)
    for x in np.arange(130, 166, 4.6):
        mold.leaf(x, 62 + rng.uniform(-1, 1), 84 + rng.uniform(-10, 10), 9.0, 2.2, 1.1, 2.5)
    mold.ball(203, 30, 2.4, 3.6, 1.6, 2.8)
    mold.ball(219.5, 38, 1.3, 1.0, 1.6, carve=True)
    mold.strand(((230, 45), (225, 45.6), (219, 48)), .6, 2.2, carve=True)
    edge = np.minimum(np.minimum(mold.x, 256 - mold.x) - 9, np.minimum(mold.y - 20, 107 - mold.y))
    mold.high[:] = np.where(edge < 0, 1.8 * np.clip(-edge, 0, 1), mold.high)
    return mold


def lion():
    """The panel's glazed bricks, each its own shade, in the colors of what stands on them."""
    shape, rng = (1024, 2048), np.random.default_rng(3)
    down, across = (np.mgrid[:1024, :2048] + .5) / 8
    course = down / 5.35
    along = across / 14.2 + .5 * (np.floor(course) % 2)
    near = np.minimum(np.minimum(course % 1, 1 - course % 1) * 5.35, np.minimum(along % 1, 1 - along % 1) * 14.2)
    laid, brick = step(.16, .5, near), rng.uniform(.8, 1.14, (40, 40))[np.floor(course).astype(int), np.floor(along).astype(int)]
    color = np.ones((*shape, 3)) * np.array((20, 44, 80)) / 255
    border = np.minimum(np.minimum(across, 256 - across) - 9, np.minimum(down - 20, 107 - down))
    tawny, white = coat(across, down)
    lines = (box(-9, 14.5, 265, 17), box(-9, 109.6, 265, 112), box(-9, 2, 265, 4), box(-9, 123, 265, 125))
    for paint, share in (((206, 200, 188), step(0, .3, white)), ((168, 94, 44), step(0, .3, tawny)), ((112, 34, 20), step(.2, -.1, border)), ((66, 20, 14), step(.2, -.1, border) * step(0, .3, every(*lines)(across, down))),
                         ((14, 12, 14), step(0, .3, every(*(box(x - 6.6, y - 3.4, x + 6.6, y + 3.4) for x, y in STUDS))(across, down))),
                         ((214, 210, 200), step(0, .3, every(*(box(x - 3, y - 3, x + 3, y + 3) for x, y in STUDS))(across, down))),
                         ((22, 16, 14), step(0, .3, every(oval(219.5, 38, 1.4, 1.1), stroke(1.0, (230, 45), (225, 45.6), (219, 48)))(across, down)))):
        color = color + (np.array(paint) / 255 - color) * share[..., None]
    high, (tone, relief) = scaled(beast(), shape), cut(GLAZE, shape, 4, tiling=True)
    color = color * brick[..., None] * tone * (.35 + .65 * laid)[..., None] * (1 + .07 * noise(shape, (8, 16), 3, 6))[..., None]
    return Skin(np.clip(color, 0, 1), (relief + 4 * laid + 7 * high).astype(np.float32), np.clip(.15 + .5 * laid, 0, 1).astype(np.float32))
