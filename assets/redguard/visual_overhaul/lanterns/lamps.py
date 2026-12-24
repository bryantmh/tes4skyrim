"""The six-sided amber lantern and its skins, for every model that carries one."""
from functools import partial

import numpy as np

from joinery import material, rivet
from parts import lathe, sheet, sweep
from remodel import Look
from scans import Stuff
from skins import Skin, noise, step

#: A lantern's glass from top to bottom, as (height, radius of its corners).
BODY = ((20.4, 9.6), (.9, 14.4), (-.9, 14.4), (-20.4, 9.6))
SIXTH = np.radians(np.arange(0, 361, 60))


def corner(radius, turn, height, middle):
    """The place at an angle, a radius and a height round `middle`."""
    return np.array((radius * np.cos(turn), radius * np.sin(turn), height)) + middle


def hoop(model, middle, height, radius, thick, tint=1.0):
    """A six-sided bar round a lantern."""
    ring = np.array([corner(radius, turn, height, middle) for turn in SIXTH])
    for start, end in zip(ring, ring[1:]):
        model.board("iron", start, end, thick, thick, bevel=.25 * thick, tint=tint, tile=40.0)


def cage(model, middle):
    """The lantern itself: six leaded panes above and below its waist, in a riveted frame with a stepped cap and foot."""
    for (high, wide), (low, narrow) in (BODY[:2], BODY[2:]):
        for first, second in zip(SIXTH, SIXTH[1:]):
            pane = np.array([[corner(r - .5, turn, z, middle) for turn in (first, second)] for z, r in ((high, wide), (low, narrow))])
            u = np.array((.03, .47)) + .5 * (round(np.degrees(first) / 60) % 2)
            v = (0, .5) if high > 0 else (.5, 1)
            model.add("glass", sheet(pane, np.array([[(side, down) for side in u] for down in v])))
            model.add("glass", sheet(pane, np.array([[(side, down) for side in u] for down in v]), flip=True))
            upper, lower = pane.mean(1)
            model.add("iron", sweep(np.array((upper, lower)), .42, 6, (.2, 40.0)))
            side = (pane[0] + pane[1]) / 2
            model.add("iron", sweep(side, .36, 6, (.2, 40.0)))
        for turn in SIXTH[:-1]:
            model.add("iron", sweep(np.array((corner(wide, turn, high, middle), corner(narrow, turn, low, middle))), .85, 6, (.2, 40.0)))
    for height, radius, thick in ((20.4, 9.9, 1.8), (0, 14.7, 2.2), (-20.4, 9.9, 1.8)):
        hoop(model, middle, height, radius, thick)
    for turn in SIXTH[:-1]:
        model.add("iron", rivet(corner(15.4, turn, 0, middle), corner(1, turn, 0, np.zeros(3)), 1.0, 8), 1.2)
    cap = ((20.6, 10.6), (21.4, 10.4), (22.2, 7.4), (24.4, 4.6), (25.6, 2.6), (26.2, 2.4), (27, 1.4), (27.4, .02))
    for sign in (1, -1):
        model.add("iron", lathe(middle, (0, 0, sign), cap if sign > 0 else tuple((z, r) for z, r in cap[:4]) + ((25, 1.6), (26.6, .02)), 12, (1.0, 40.0)))


def amber(size=512):
    """Old amber glass, brighter low in each pane, bubbled and unevenly thick."""
    down = np.mgrid[:size, :size][0] / size
    fold, fine = noise((size, size), (4, 6), 4, 3), noise((size, size), (30, 30), 3, 8)
    light = np.clip(.52 + .4 * np.sin(np.pi * ((2 * down) % 1)) + .22 * fold + .06 * fine, 0, 1)[..., None]
    color = np.array((.34, .13, .015)) * (1 - light) + np.array((1.0, .66, .20)) * light
    bubble = step(.62, .75, noise((size, size), (44, 44), 2, 15))
    return Skin(np.clip(color + .08 * bubble[..., None], 0, 1), 1.6 * fold + bubble, np.full((size, size), .85))


#: The skins of a lantern, and how they are lit.
SKINS = {"iron": partial(material, Stuff("Metal023", .7, relief=1.8, contrast=1.0, gloss=.5, hue=.4), (58, 50, 44), 1, 512), "glass": amber}
LOOKS = {"iron": Look(True, glossiness=45, specular=.9), "glass": Look(True, glossiness=110, specular=1.1, glow=2.4)}
