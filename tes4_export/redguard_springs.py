"""The spring a stream starts from: water running out between rocks on its bank, where it would else part from nothing.

See: docs/commentary/tes4_export_redguard.md#streams
"""

import math
from dataclasses import dataclass

import numpy as np

from .redguard_falls import BEHIND, BESIDE, EDGE_STEP, Fall, ground_at, left_of

#: How high over the stream the spring's water comes out, how wide, and how far out over the water from the bank.
LIP, WIDTH, OVERHANG = 92.0, 84.0, 34.0
#: How far up the bank the land that a side is chosen by lies.
UPHILL = 200.0
#: The scene that holds the rocks' models; the palace's has none.
ROCK_SCENE = 'ISLAND'
#: Redguard's rocks about the spout: model, distances into the bank, to its left and up, turn in degrees, scale.
OUTCROP = (('ROCK3', 66.0, 0.0, 34.0, 90.0, 1.0), ('ROCK1', 74.0, 4.0, 84.0, 100.0, 1.3),
           ('ROCK2', 38.0, 104.0, 26.0, 70.0, 1.3), ('ROCK2', 46.0, -108.0, 16.0, 250.0, 1.3),
           ('ROCK5', 40.0, 190.0, -14.0, 40.0, 1.1), ('ROCK1', 60.0, -196.0, -4.0, 200.0, 1.0))


@dataclass
class Boulder:
    """A rock to place: its Redguard model, point, (x, y, z) angles and scale."""
    model: str
    point: tuple
    angles: tuple
    scale: float


def _bank(middle: np.ndarray, down: np.ndarray, fine: np.ndarray) -> tuple:
    """(the point of the water's edge beside `middle`, the way out over the water from it), on the higher bank."""
    far, found = np.arange(0.0, BESIDE + 1, 4.0), []
    for aside in (left_of(down), -left_of(down)):
        dry = ground_at(fine, middle[:2] + far[:, None] * aside) >= middle[2]
        edge = middle[:2] + (far[dry.argmax()] if dry.any() else BESIDE) * aside
        found.append((float(ground_at(fine, (edge + UPHILL * aside)[None])[0]), edge, -aside))
    return max(found, key=lambda side: side[0])[1:]


def spring(reach, fine: np.ndarray) -> tuple:
    """(the Boulders, the Fall) of the spring of `reach`, on the bank of its square over land heights `fine`."""
    node = next(node for z, x, node in reach.squares if (z, x) == tuple(reach.spring))
    middle = reach.points[node]
    edge, out = _bank(middle, reach.flow[node], fine)
    left, turn, level = left_of(out), math.atan2(out[0], out[1]), float(middle[2])
    boulders = [Boulder(model, (*(edge - into * out + aside * left).tolist(), level + up),
                        (0.0, 0.0, (turn + math.radians(angle)) % math.tau), scale)
                for model, into, aside, up, angle, scale in OUTCROP]
    side = np.linspace(-WIDTH / 2, WIDTH / 2, max(3, round(WIDTH / EDGE_STEP) + 1))
    top = np.full(len(side), level + LIP)
    lip = np.column_stack([edge + OVERHANG * out + side[:, None] * left, top])
    return boulders, Fall(lip, np.tile(out, (len(side), 1)), level, False, np.tile(top, (len(BEHIND), 1)))
