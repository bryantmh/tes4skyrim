"""The temple's pictures: the tree through the four seasons, the moon through its phases, and the silver script round the hall."""
from functools import lru_cache

import numpy as np
from scipy.ndimage import gaussian_filter

from joinery import material
from mold import Mold, scaled
from scans import Stuff
from skins import Skin, noise, step

ENAMEL = Stuff("Metal023", .5, relief=.8, contrast=.35, gloss=.7, hue=.1)
BARK = Stuff("Wood067", .4, relief=4.0, contrast=1.5, gloss=.2, hue=.2, turn=90.0)
GILT = Stuff("Metal023", .8, relief=1.2, contrast=.4, gloss=.6, hue=.2)
#: One row of the script on a page 128 wide, its middle at height 0: every stroke's places.
SCRIPT = (((4, -5), (7, -3), (11, 3), (18, 5), (25, 3), (30, -4), (38, -5)), ((38, -3), (43, -5), (50, -5), (51, -1), (47, 3), (50, 6), (55, 4), (57, -2), (61, -5), (67, 3), (73, 5), (79, 4), (84, -3), (91, -5)),
          ((88, -1), (92, -4), (97, -3), (99, 1), (97, 5), (102, 5), (106, 0), (103, -5)), ((106, 5), (114, 5), (119, 1), (118, -4), (123, -5)))
#: The seasons' leaves: (color of a leaf, how many of the twigs' ends bear one, how many lie on the ground).
SEASONS = {"192_20": ((226, 230, 238), .75, 0), "192_21": ((214, 78, 26), .95, 60), "192_22": ((70, 140, 34), 1.0, 0), "192_23": ((150, 120, 96), .18, 0)}
#: The phases' lit sides: where the dark disc's middle lies from the moon's, in its radii (None is full).
PHASES = {"192_16": None, "192_17": -.55, "192_18": .55, "192_19": 0.0}


@lru_cache(None)
def tree():
    """(mold of the trunk and branches, the twigs' ends)."""
    mold, rng, ends = Mold(128, 64), np.random.default_rng(12), []

    def grow(spot, turn, long, thick, left):
        """One branch and those that part from it."""
        way = np.array((np.cos(turn), .72 * np.sin(turn)))
        end = spot + long * way
        if not (10 < end[0] < 118 and 9 < end[1] < 47):
            ends.append(spot)
            return
        bend = (spot + end) / 2 + rng.uniform(-.09, .09, 2) * long
        mold.strand((spot, bend, end), (thick, .85 * thick, .7 * thick), 1.0)
        if left < 2:
            ends.extend((end, bend))
        if left == 0:
            return
        for side in (-1, 1) if left < 5 else (-1, 0, 1):
            grow(end, turn + side * rng.uniform(.25, .62) + rng.uniform(-.12, .12), long * rng.uniform(.78, .98), max(.7 * thick, .3), left - 1)

    for side, foot in ((-1, 45), (-.5, 54), (0, 60), (.5, 68), (1, 80)):
        mold.strand(((foot, 54.5), (62 + 7 * side, 50), (62 + 3.4 * side, 43), (62 + 3 * side, 34), (62 + 4.5 * side, 27)), (1.1, 1.9, 2.3, 2.1, 1.6), 1.1)
    for x, turn in ((57, np.pi + .25), (59, np.pi + .75), (62, -np.pi / 2 - .25), (64, -np.pi / 2 + .3), (66, -.75), (68, -.25)):
        grow(np.array((x, 28.0)), turn, 9.5, 1.25, 5)
    return mold, np.array(ends)


def framed(mold):
    """`mold` inside the page's raised gilt frame."""
    inside = np.minimum(np.minimum(mold.x - 6.5, 121.5 - mold.x), np.minimum(mold.y - 6, 58 - mold.y))
    mold.high[:] = np.where(inside < 0, 2.4 * np.clip(-inside / 1.2, 0, 1), np.maximum(mold.high, 0))
    return mold


@lru_cache(None)
def relief_of(page):
    """The mold of one panel, for its model and its texture alike."""
    mold = Mold(128, 64)
    if page in SEASONS:
        wood, ends = tree()
        rng, (_, share, fallen) = np.random.default_rng(5), SEASONS[page]
        mold.high[:] = wood.high
        ground = 53.5 - 3.2 * np.cos((mold.x - 64) / 64 * np.pi / 2)
        mold.high[:] = np.maximum(mold.high, np.clip(1.4 * (mold.y - ground) / 1.5, 0, 1.4))
        for x, y in np.concatenate([ends[rng.random(len(ends)) < share], rng.uniform((10, 53), (118, 57), (fallen, 2))]):
            mold.ball(x + rng.normal(0, .5), y + rng.normal(0, .5), .95, .75, 1.2, .5, rng.uniform(0, 180))
    else:
        mold.ball(64, 31, 12.6, 12.6, 4.2)
        for x, y, size in ((60, 27, 3), (68, 34, 3.6), (62, 37, 2), (69, 25, 1.8)):
            mold.ball(x, y, size, size, .7, carve=True)
    return framed(mold)


def panel(page):
    """One gilt-framed panel of the dome's drum: a night sky with the season's tree, or the moon in its phase."""
    skin, high = material(ENAMEL, (13, 14, 30), 3, 1024), scaled(relief_of(page), (512, 1024))
    color, gloss = skin.color[:512].copy(), skin.gloss[:512].copy()
    down, across = (np.mgrid[:512, :1024] + .5) / 8
    stars = step(1.75, 2.1, noise((512, 1024), (110, 220), 1, 6))
    color += .4 * stars[..., None]
    if page in SEASONS:
        wood, bark = scaled(tree()[0], (512, 1024)), material(BARK, (138, 92, 48), 4, 1024).color[:512]
        soil = step(-.1, .3, down - (53.5 - 3.2 * np.cos((across - 64) / 64 * np.pi / 2)))
        earth = np.array((214, 218, 228) if page == "192_20" else (92, 38, 20)) / 255
        color = color * (1 - soil[..., None]) + earth * (1 + .12 * noise((512, 1024), (30, 60), 4, 8))[..., None] * soil[..., None]
        color = color + (bark - color) * step(.12, .4, wood)[..., None]
        leaf = step(.35, .7, high - np.maximum(wood, 1.4 * soil))
        shade = 1 + .3 * noise((512, 1024), (60, 120), 2, 9)
        color = color + (np.array(SEASONS[page][0]) / 255 * shade[..., None] - color) * leaf[..., None]
    else:
        away, shift = np.hypot(across - 64, down - 31), PHASES[page]
        lit = 1.0 if shift is None else step(-.5, .8, np.hypot(across - 64 - 12.6 * shift, down - 31) - 12.6)
        silver = np.array((204, 206, 212)) / 255 * (1 + .3 * noise((512, 1024), (22, 44), 4, 2))[..., None]
        disc = (silver * np.broadcast_to(lit, away.shape)[..., None] + np.array((.02, .021, .026)))
        color = color + (disc - color) * step(12.6, 12.0, away)[..., None]
    frame = step(.2, -.3, np.minimum(np.minimum(across - 6.5, 121.5 - across), np.minimum(down - 6, 58 - down)))[..., None]
    gold = material(GILT, (150, 108, 38), 6, 1024)
    hollow = np.clip(1 + .12 * (gaussian_filter(high, 2) - gaussian_filter(high, 14)), .5, 1.4)[..., None]
    color = (color * (1 - frame) + gold.color[:512] * frame) * hollow
    return Skin(np.clip(color, 0, 1), (6 * high + skin.height[:512] * (1 - frame[..., 0])).astype(np.float32), gloss)


def script(rows, tall, rails):
    """Silver script on blue enamel: `rows` are (height, 1 or -1 where it is written mirrored), `rails` the twisted cords' places."""
    mold = Mold(128, tall)
    for middle, way in rows:
        for line in SCRIPT:
            spots = [(x, middle + way * y) for x, y in line]
            mold.strand(spots, .85, 1.3)
            for x, y in (spots[0], spots[-1]):
                mold.ball(x, y, 1.3, 1.3, 1.5)
    skin, shape = material(ENAMEL, (13, 14, 31), 3, 1024), (tall * 8, 1024)
    high, letters = scaled(mold, shape), step(.15, .5, scaled(mold, shape))
    color, relief = skin.color[:shape[0]].copy(), skin.height[:shape[0]] + 6 * high
    down, across = (np.mgrid[:shape[0], :1024] + .5) / 8
    color = color + (np.array((176, 178, 186)) / 255 * (1 + .12 * noise(shape, (tall // 2, 64), 3, 4))[..., None] - color) * letters[..., None]
    for along, place in rails:
        off, run = (down - place, across) if along else (across - place, down)
        cord, twist = step(2.4, 2.0, np.abs(off)), np.mod(run + off, 8) / 8
        round_ = np.sqrt(np.clip(1 - (off / 2.4) ** 2, 0, 1))
        light = step(.04, .10, twist) * step(.54, .48, twist)
        strand = np.array((.72, .72, .74)) * light[..., None] + np.array((.03, .03, .04)) * (1 - light)[..., None]
        color = color + (strand * (.45 + .6 * round_)[..., None] - color) * cord[..., None]
        relief = relief * (1 - cord) + cord * (10 * round_ + 4 * np.abs(np.sin(2 * np.pi * twist)))
    return Skin(np.clip(color, 0, 1), relief.astype(np.float32), skin.gloss[:shape[0]] * (1 - .2 * letters))
