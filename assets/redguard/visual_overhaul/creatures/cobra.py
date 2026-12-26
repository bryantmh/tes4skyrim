"""The snake charmer's cobra, reared with its hood spread, swaying as the source's frames do."""
import numpy as np

from forms import ball, body, mix, mottle, outward, ramp, rod, smooth
from parts import sheet
from remodel import Model
from asset_convert.nif.rigged import FRAME_RATE, Rig, chain_turns

BROWN, DARK, FLAME, BONE, INK = (.43, .19, .13), (.19, .08, .05), (.66, .24, .06), (.86, .76, .70), (.04, .03, .03)
#: The middle of `SNAKA01`'s rings (tail, two of the neck, the hood's root, the snout) while it sways: frames 0 to 7.
SWAY = np.array((
    ((.1, 0, 0), (.1, -1.3, 8.6), (.1, -.6, 17.5), (.1, .5, 29.4), (.1, -5.1, 30.0)),
    ((.1, 0, 0), (-.4, -.6, 9.0), (-.6, 0, 17.9), (-.9, .1, 29.8), (-.9, -5.5, 29.9)),
    ((.1, 0, 0), (-.5, -.3, 9.6), (-.9, .2, 18.5), (-1.2, -.2, 30.4), (-1.2, -5.8, 30.3)),
    ((.1, 0, 0), (-.3, -.4, 10.8), (-.5, .1, 19.7), (-.8, -.3, 31.5), (-.8, -5.8, 32.0)),
    ((.1, 0, 0), (.1, -.6, 11.6), (.1, -.3, 20.5), (.1, -.6, 32.3), (.2, -6.0, 33.7)),
    ((.1, 0, 0), (.5, -.9, 10.8), (.9, -1.1, 19.7), (1.3, -2.2, 31.9), (1.6, -7.3, 34.1)),
    ((.1, 0, 0), (.7, -1.2, 9.6), (1.4, -1.6, 18.5), (2.1, -3.3, 31.1), (2.5, -8.2, 33.7)),
    ((.1, 0, 0), (.4, -1.3, 9.1), (.9, -1.2, 18.1), (1.3, -1.8, 30.5), (1.5, -6.8, 33.0))))


def cobra_coat(rows):
    """Red-brown scales, the open hood orange with dark bars in front, and dark above."""
    x, z = rows[:, 0] - .1, rows[:, 2]
    inside = ramp(.25, .75, -rows[:, 4]) * ramp(31.5, 30.5, z) * ramp(19, 21, z) * ramp(1.6, 2.4, np.abs(x))
    bars = .75 * ramp(.1, .7, np.sin(z * 3.6))
    coat = mix(BROWN, DARK, .35 + .35 * mottle(rows[:, :3], 5) + .35 * ramp(28, 31, z))
    return mix(coat, mix(FLAME, DARK, bars), inside)


def spectacle(back, side):
    """One pale ring lying on the back of the hood, whose corner rows are `back`, on the `side` of its middle."""
    turn, reach = np.linspace(0, 2 * np.pi, 41)[:, None], np.array((.72, .95, 1.2, 1.42))[None]
    x, z = .1 + side * 2.6 + reach * np.cos(turn) * .8, 26.3 + reach * np.sin(turn) * 1.35
    away = ((back[:, 0] - x[..., None]) ** 2 + (back[:, 2] - z[..., None]) ** 2) + .02
    near = np.argsort(away, axis=2)[..., :6]
    share = 1 / np.take_along_axis(away, near, 2)
    y = (back[:, 1][near] * share).sum(2) / share.sum(2) + .07
    points = np.stack([x, y, z], -1)
    return outward(sheet(points, np.dstack(np.broadcast_arrays(turn / 2, reach))), np.array((.1, -9.0, 26.0)))


def cobra(_shell):
    """A reared cobra as tall as the source's, hood spread below a flat, blunt head."""
    model = Model()
    spine = ((.1, 0, -1.0, 1.9, 1.7, 1.7), (.1, -.9, 5, 1.8, 1.7, 1.7), (.1, -1.0, 11, 1.8, 1.6, 1.6), (.1, -.3, 17, 2.1, 1.5, 1.5), (.1, .9, 21, 3.6, 1.3, 1.2),
             (.1, 1.8, 24.5, 5.9, 1.1, 1.0), (.1, 2.2, 27.4, 6.4, 1.0, 1.0), (.1, 1.9, 30.0, 4.6, 1.1, 1.1), (.1, .9, 31.9, 2.5, 1.2, 1.2),
             (.1, -.9, 32.6, 2.3, 1.2, 1.1), (.1, -2.8, 32.0, 2.1, 1.1, 1.0), (.1, -4.6, 30.9, 1.3, .7, .7), (.1, -5.3, 30.4, .3, .2, .2))
    model.add("scales", rows := body(spine, 80, 28, up=(0, 1, 0), tile=(2, 9)), cobra_coat(rows))
    back = rows[(rows[:, 4] > .3) & (np.abs(rows[:, 2] - 26) < 5)]
    for side in (-1, 1):
        model.add("scales", ring := spectacle(back, side), mix(BONE, BROWN, .5 * ramp(26.5, 28, ring[:, 2])))
        model.add("eye", ball((.1 + 1.75 * side, -2.7, 32.5), (.35, .45, .4), 10), (.75, .45, .08))
        model.add("eye", ball((.1 + 2.0 * side, -2.8, 32.55), (.14, .14, .3), 8), INK)
        model.add("horn", rod(((.1, -5.2, 30.2), (.1 + .1 * side, -6.6, 29.7), (.1 + .55 * side, -7.8, 29.6)), (.12, .1, .03), 5, count=8), INK)
    return model


def cobra_rig():
    """The neck's four links turned as the source's rings lie, frame by frame."""
    names = ["Coil", "Neck", "Hood", "Head"]
    joints, line = SWAY[0, :-1], smooth(SWAY[0], 81)

    def share(points):
        """Shares by height up the neck, the snout going with the head."""
        spots = np.linalg.norm(line[:, None] - joints[None], axis=2).argmin(0)
        place = np.linalg.norm((points[:, None] - line[None]) * (.25, 1, 1), axis=2).argmin(1)
        past = [np.ones(len(points))] + [ramp(at - 8, at + 8, place) for at in spots[1:]] + [np.zeros(len(points))]
        return np.column_stack([a - b for a, b in zip(past, past[1:])])

    turns = chain_turns(np.concatenate([SWAY, SWAY[:1]]))
    return Rig(dict(zip(names, joints)), dict(zip(names, ["", *names])), share, dict(zip(names, turns)),
               np.arange(len(SWAY) + 1) * 2 / FRAME_RATE)


COBRA_RIG = cobra_rig()
