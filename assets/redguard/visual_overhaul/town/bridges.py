"""The town's two sloping bridges in real blocks, each stone where the source's page 131_0 draws one and as large.

See: docs/commentary/assets_redguard_visual_overhaul.md#quarry
"""
from dataclasses import dataclass

import numpy as np

from laid import BLOCKS, shares
from quarry import UP, Quarry, between
from refine import unit
from remodel import Model

#: How thick the stones along the top of the rails are.
COPING = 36.0
#: The stones along the page's top, left and right.
TOPS = (0, 6)
#: Units one repeat of the page covers along the bridge and across its deck, and how thick the paving is.
ALONG, ACROSS, PAVING = 206.0, 170.0, 12.0


@dataclass(frozen=True)
class Bridge:
    """A bridge's measures: the way it runs, its posts' tops, the height its page covers, its deck and rails (along, up), and half its width."""

    along: tuple
    caps: tuple
    tall: float
    deck: tuple
    rail: tuple
    edge: float = 147.0

    @property
    def across(self):
        """The level way square to it."""
        return np.cross(UP, self.along)

    @property
    def start(self):
        """Where it begins."""
        return self.deck[0][0]


BRIDGES = {
    "hbbridge": Bridge((0, 1.0, 0), (212, -148), 173.5, ((-604, 53), (-537, 80), (-302, 78), (-16, 40), (230, -87), (552, -278), (618, -308)),
                       ((-537, 131), (-267, 130), (20, 92), (265, -32), (552, -211))),
    "twnbrdg": Bridge((1.0, 0, 0), (246, -152), 193.6, ((-602, 64), (-534, 90), (-278, 10), (-22, 36), (232, -114), (554, -306), (620, -347)),
                       ((-534, 164), (-278, 84), (-22, 112), (268, -36), (554, -216)))}


def repeated(low, high, size):
    """Every whole repeat of a page `size` long between `low` and `high`, from its start."""
    return range(int(np.floor(low / size)) - 1, int(np.ceil(high / size)) + 1)


def caps(bridge):
    """The pointed caps of the posts, one stone each."""
    along, ends = np.array(bridge.along), (bridge.deck[1][0], bridge.deck[-2][0])
    return [between((along * way, end * way - 1, None), (bridge.across * side, 0, None), (UP, top, None), tint=shares("131_0")[0][TOPS[0]])
            for way, end, top in zip((-1, 1), ends, bridge.caps) for side in (-1, 1)]


def coping(bridge):
    """The stones along the top of both rails, as long as the page draws them, which lie on the slope and go down both faces."""
    line, out = np.array(bridge.rail, float), []
    marks = [bridge.start + (i + x / 128) * ALONG for i in repeated(0, line[-1, 0] - bridge.start, ALONG) for x in (0, 69)]
    marks = [line[0, 0], *(at for at in marks if line[0, 0] + 30 < at < line[-1, 0] - 30), line[-1, 0]]
    for near, far in zip(marks[:-1], marks[1:]):
        left = ((near + far) / 2 - bridge.start) / ALONG % 1 < 69 / 128
        tint = shares("131_0")[0][TOPS[0 if left else 1]]
        ends = np.interp((near, far), *line.T)
        way = unit(np.array([ends[0] - ends[1], far - near]))
        above = (way[0] * np.array(bridge.along) + way[1] * UP, float(way @ (near, ends[0])) - COPING, None)
        out += [between((bridge.along, near, far), above, (bridge.across * side, bridge.edge, None), tint=tint) for side in (-1, 1)]
    return out


def rails(bridge, shell):
    """The stones of both rails and the walls under them, which go right through from the outside to the deck."""
    size, out = bridge.tall / 128, []
    long = float((shell.points @ np.array(bridge.along)).max()) - bridge.start
    for i in repeated(0, long, ALONG):
        for j in repeated(0, bridge.caps[0] - float(shell.points[:, 2].min()), bridge.tall):
            for (left, right, top, bottom), tint in zip(BLOCKS, shares("131_0")[0]):
                near, far = (bridge.start + (i + x / 128) * ALONG for x in (left, right))
                high, low = (bridge.caps[0] - j * bridge.tall - y * size for y in (top, bottom))
                out += [between((bridge.along, near, far), (UP, low, high), (bridge.across * side, bridge.edge, None), tint=tint) for side in (-1, 1)]
    return out


def paving(bridge):
    """The stones of the deck, each lying on its slope."""
    line, out = np.array(bridge.deck, float), []
    for i in repeated(-bridge.edge, bridge.edge, ACROSS):
        for j in repeated(0, line[-1, 0] - line[0, 0], ALONG):
            for (left, right, top, bottom), tint in zip(BLOCKS, shares("131_2")[0]):
                near, far = (bridge.start + (j + y / 128) * ALONG for y in (top, bottom))
                ends = np.interp((near, far), *line.T)
                way = unit(np.array([ends[0] - ends[1], far - near]))
                square = way[0] * np.array(bridge.along) + way[1] * UP
                out.append(between((bridge.across, (i + left / 128) * ACROSS, (i + right / 128) * ACROSS), (bridge.along, near, far),
                                   (square, float(way @ (near, ends[0])) - PAVING, None), tint=tint))
    return out


def under(bridge, shell):
    """The stones seen from below between the two walls, in rows across."""
    long, out = float((shell.points @ np.array(bridge.along)).max()), []
    for number, near in enumerate(np.arange(bridge.start, long, 72.0)):
        marks = [None, *((-49.0, 49.0) if number % 2 else (-98.0, 0.0, 98.0)), None]
        out += [between((bridge.along, near, near + 72), (bridge.across, a, b), tint=shares("131_0")[0].mean(0)) for a, b in zip(marks[:-1], marks[1:])]
    return out


def bridge_of(shell, name, skin_of):
    """The bridge `name` cut in blocks, its stones drawn with `skin_of` the source's pages."""
    bridge, model = BRIDGES[name], Model()
    Quarry(model, skin_of).cut(shell, [*caps(bridge), *coping(bridge), *rails(bridge, shell), *paving(bridge), *under(bridge, shell)])
    return model
