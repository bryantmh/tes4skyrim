"""Build the ropes and chains the player climbs and swings on, the lines across the harbor, market and hideout, and the ship's rope."""
from functools import partial
from pathlib import Path
import sys

import numpy as np
from scipy.interpolate import PchipInterpolator

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from joinery import Joiner
from played import frames, pulled
from remodel import Family, run
import rigging.build as rigging
from rigging.build import rope, whipped

#: The links each hanging rope and chain is named after, sixteen and thirty-two units to one.
CHAINS, ROPES = (24, 29, 30, 32, 38, 42), (120, 28, 32, 36, 40, 42, 45, 46, 51, 56, 60, 80, 96)


def course(shell):
    """The places a source line runs through: the middles of its rings of points, in order along its longest side."""
    spots = np.unique(shell.points.round(1), axis=0)
    axis = int(np.ptp(spots, axis=0).argmax())
    spots = spots[np.argsort(spots[:, axis])]
    return np.array([ring.mean(0) for ring in np.split(spots, np.where(np.diff(spots[:, axis]) > 4)[0] + 1)]), axis


def hanging(shell):
    """A rope hanging straight down, its loose end bound against fraying."""
    model, (low, high) = Joiner(seed=1), (shell.points[:, 2].min(), shell.points[:, 2].max())
    rope(model, [(0, 0, z) for z in np.linspace(low, high, max(3, round((high - low) / 48)))], 1.9)
    whipped(model, np.array((0, 0, low + .4)), np.array((0, 0, 1.0)), 1.9, 5.0)
    return model


def chain(shell):
    """A chain hanging straight down, of round forged links."""
    model = Joiner(seed=2, vary=.1)
    model.chain("iron", (0, 0, shell.points[:, 2].max()), (0, 0, shell.points[:, 2].min()), .62, 4.6, 2.1)
    return model


def slack(shell, thick=1.7):
    """A line strung between two places, sagging as its source does."""
    model, (spots, axis) = Joiner(seed=3), course(shell)
    at = np.linspace(spots[0, axis], spots[-1, axis], max(9, round(np.ptp(spots[:, axis]) / 26)))
    path = PchipInterpolator(spots[:, axis], spots)(at)
    rope(model, path, thick)
    return model


def hank(shell):
    """The ship's coil of rope: two layers of turns wound side by side, bound together at three places round it."""
    model, rng = Joiner(seed=4), np.random.default_rng(7)
    for out, first, last, turns in ((15.2, -21, 21, 7), (10.0, -19, 19, 6)):
        turn = np.linspace(0, 2 * np.pi * turns, 20 * turns + 1)
        wander = np.interp(turn, np.linspace(0, turn[-1], 40), rng.uniform(-.6, .6, 40))
        path = np.column_stack([(out + wander) * np.cos(turn), np.linspace(first, last, len(turn)) + wander[::-1], (out - wander) * np.sin(turn)])
        rope(model, path, 2.9, 7)
    for angle in (.4, 2.5, 4.6):
        way, ring = np.array((np.cos(angle), 0, np.sin(angle))), np.linspace(0, 2 * np.pi, 15)
        path = way * (12.6 + 6.0 * np.cos(ring))[:, None] + np.array((0, 1.0, 0)) * (23.4 * np.sin(ring))[:, None]
        rope(model, path, 1.1, 6, .75)
    return model


def let_down(shell):
    """The well's bucket rope: laid at its full length, then drawn up to the length it hangs at before that."""
    model, (low, high), full = Joiner(seed=3), (shell.points[:, 2].min(), shell.points[:, 2].max()), LET_DOWN[:, 2].min()
    rope(model, [(0, 0, z) for z in np.linspace(full, high, 9)], 1.0)
    for parts in model.rows.values():
        for rows in parts:
            rows[:, 2] = high - (high - rows[:, 2]) * (high - low) / (high - full)
    return model


def let_down_rig():
    """The rope's foot, and all above it by its share of the way down, as the source's frames let it down."""
    foot, top = LET_DOWN[0], frames("ISLAND", "TS_RP")[0, :, 2].max()

    def share(points):
        """(top, foot) shares of points by their height."""
        down = np.clip((top - points[:, 2]) / (top - foot[2]), 0, 1)
        return np.column_stack([1 - down, down])

    return pulled("ISLAND", "TS_RP", {"Top": (0, 0, top), "Foot": foot}, share, {"Foot": LET_DOWN})


#: Where the foot of `TS_RP`'s rope is in the rest pose and each of its frames.
LET_DOWN = frames("ISLAND", "TS_RP")[:, :3].mean(1)
MODELS = {**{f"rope_ropelink_{number}": hanging for number in ROPES}, **{f"rope_chainlnk_{number}": chain for number in CHAINS}, **{f"bt_rop{number}": hanging for number in range(1, 5)},
          "hbline01": slack, "mkrope1": slack, "hi_line1": partial(slack, thick=3.8), "ts_rp": let_down, "ts_ropeh": hank}
FAMILY = Family("ropes", MODELS, {skin: rigging.SKINS[skin] for skin in ("rope", "iron")}, {skin: rigging.FAMILY.looks[skin] for skin in ("rope", "iron")}, reach=12.0, shade=.65,
                rigs={"ts_rp": let_down_rig()})

if __name__ == "__main__":
    run(FAMILY, __doc__)
