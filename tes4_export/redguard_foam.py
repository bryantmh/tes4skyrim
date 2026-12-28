"""The white water on a running stream: round its rocks, down its steeper stretches and along its banks.

See: docs/commentary/tes4_export_redguard.md#streams
"""

from dataclasses import dataclass

import numpy as np

from .redguard_falls import left_of

#: Foam cells along a side of a surface quad.
FINER = 4
#: The slopes water starts to break at and is white all over at, and how white that is.
BREAKS, TORN, RIFFLE = 0.04, 0.25, 0.9
#: How white the line along a bank is on level water and on a torn stretch, and the depth it lies at.
BANK_FOAM, BANK_DEPTH = (0.4, 0.75), 0.06
#: How thick the collar round a rock is, how far its wake reaches on level water and per unit of slope, and how it widens.
COLLAR, WAKE, WAKE_SLOPE, WIDENS = 13.0, 100.0, 400.0, 0.12
#: How white a rock's water is on level water, and per unit of slope.
ROCK_FOAM, ROCK_SLOPE = 0.9, 1.0
#: The share of a stream's foam that lies between its threads.
THIN = 0.65
#: The whitest foam: past it the texture closes to a solid sheet.
WHITEST = 0.88
#: The least foam worth drawing.
FAINT = 0.02


@dataclass
class Rock:
    """A rock standing in a stream: the x, y of its middle and its radius at the water."""
    place: np.ndarray
    radius: float


@dataclass
class Foam:
    """White water lying on a stream: points (n x 3), the stream's texture coordinates (n x 2), how white it is (n), and
    quads of point indices."""
    points: np.ndarray
    uvs: np.ndarray
    white: np.ndarray
    quads: np.ndarray


def _step(value: np.ndarray, low: float, high: float) -> np.ndarray:
    """0 below `low`, 1 over `high`, smooth between."""
    share = np.clip((value - low) / (high - low), 0, 1)
    return share * share * (3 - 2 * share)


def _patches(uvs: np.ndarray) -> np.ndarray:
    """Where a riffle breaks (0 to 1): uneven patches, longer along the stream than across it."""
    u, v = uvs.T * 2 * np.pi
    waves = (np.sin(2.3 * u + 1.7 * np.sin(1.9 * v)) + np.sin(5.1 * u - 2.9 * v + 1.3)
             + np.sin(4.7 * v + 1.1 * np.sin(3.1 * u)) + np.sin(9.7 * v + 3.7 * u))
    return _step(waves / 4, -0.35, 0.55)


def _streaks(uvs: np.ndarray) -> np.ndarray:
    """How foam gathers into threads along the stream (THIN to 1)."""
    u, v = uvs.T * 2 * np.pi
    waves = np.sin(17 * u + 2.1 * np.sin(2.2 * v)) + np.sin(29 * u + 1.7 * np.sin(3.1 * v + 1)) + np.sin(11 * v + 5 * u)
    return THIN + (1 - THIN) * _step(waves / 3, -0.5, 0.5)


def rock_foam(places: np.ndarray, flow: np.ndarray, slope: np.ndarray, rock: Rock) -> np.ndarray:
    """How white `rock` makes the water at each of `places`: it piles up against the rock's front, parts round it, and
    leaves a churned wake between two trailing lines."""
    away = places - rock.place
    far = np.linalg.norm(away, axis=1)
    near = far.argmin()
    down, steep = flow[near], max(slope[near], 0.0)
    along, across = away @ down, np.abs(away @ left_of(down))
    front = np.clip(-along / np.maximum(far, 1), -0.2, 1)
    collar = np.exp(-((far - rock.radius) / (COLLAR * (1 + 0.8 * np.maximum(front, 0)))) ** 2) * (0.75 + 0.25 * front)
    fade = np.exp(-np.maximum(along, 0) / (WAKE + WAKE_SLOPE * steep)) * _step(along, -0.2 * rock.radius, 0.6 * rock.radius)
    line = 0.85 * rock.radius + WIDENS * np.maximum(along, 0)
    lines = np.exp(-((across - line) / (0.5 * COLLAR + 0.07 * np.maximum(along, 0))) ** 2)
    churned = 0.95 * _step(line - across, 0, 0.6 * rock.radius) * fade
    return min(ROCK_FOAM + ROCK_SLOPE * steep, 1.0) * np.maximum.reduce([collar, lines * fade, churned])


def stream_foam(reach, rocks: list) -> Foam:
    """The white water on the level part of `reach`, with `rocks` standing in it; None where there is none."""
    quads = reach.quads[:reach.level]
    s, t = (axis.ravel() for axis in np.meshgrid(np.linspace(0, 1, FINER + 1), np.linspace(0, 1, FINER + 1)))
    weights = np.stack([(1 - s) * (1 - t), s * (1 - t), s * t, (1 - s) * t], 1)

    def spread(values):
        """Node `values` at every foam point of every quad."""
        return np.einsum('pc,qc...->qp...', weights, values[quads]).reshape(-1, *values.shape[1:])
    points, uvs, flow, slope, depth = (spread(v) for v in (reach.points, reach.uvs, reach.flow, reach.slope, reach.alpha))
    torn = _step(slope, BREAKS, TORN)
    bank = np.exp(-((depth - BANK_DEPTH) / (0.6 * BANK_DEPTH)) ** 2) * (BANK_FOAM[0] + torn * (BANK_FOAM[1] - BANK_FOAM[0]))
    clear = (1 - RIFFLE * torn * _patches(uvs)) * (1 - bank)
    for rock in rocks:
        by = np.flatnonzero(np.abs(points[:, :2] - rock.place).max(1) < 4 * (WAKE + WAKE_SLOPE * TORN))
        if len(by) and np.linalg.norm(points[by, :2] - rock.place, axis=1).min() < rock.radius:
            clear[by] *= 1 - rock_foam(points[by, :2], flow[by], slope[by], rock)
    white = np.minimum((1 - clear) * _streaks(uvs), WHITEST) * _step(depth, 0, BANK_DEPTH)
    corner = (np.arange(FINER)[:, None] * (FINER + 1) + np.arange(FINER)).ravel()
    small = np.stack([corner, corner + 1, corner + FINER + 2, corner + FINER + 1], 1)
    cells = (np.arange(len(quads))[:, None, None] * (FINER + 1) ** 2 + small).reshape(-1, 4)
    cells = cells[white[cells].max(1) > FAINT]
    if not len(cells):
        return None
    used, index = np.unique(cells, return_inverse=True)
    _, first, same = np.unique(np.round(np.column_stack([points[used], uvs[used] * 512]), 1), axis=0, return_index=True,
                               return_inverse=True)
    kept = used[first]
    return Foam(points[kept], uvs[kept], white[kept], same.reshape(-1)[index.reshape(-1)].reshape(-1, 4))
