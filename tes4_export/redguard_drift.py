"""Redguard's grounds let out of their squares: trails laid as unbroken paths, and every other border wandering.

See: docs/commentary/tes4_export_redguard.md#ground-drift
"""

import numpy as np
from scipy import ndimage

from .redguard_ground import WATER_TILES

#: Sands and earths (after ALIKE), the grounds a trail is painted with.
TRODDEN = (1, 3, 46, 63)
#: Vertices across which bare ground among the greens is still a trail, and the fewest it runs.
TRAIL_SPAN, TRAIL_LENGTH = 7, 14
#: Vertices a trail's line is smoothed over, and its share of the line's own height where it starts and is whole.
TRAIL_SMOOTH, TRAIL_EDGE = 1.3, (0.35, 0.8)
#: Vertices a border is carried off by (a deviation), and the noise that carries it.
WANDER, WANDER_SPREADS = 2.2, ((11, 1.0), (5, 0.7))
#: Vertices a border fades over (a deviation), how strongly patches stand out there, and how crisp they are.
FADE, PATCHY, CRISP = 1.7, 0.8, 1.7
#: How far that noise frays a trail's sides.
FRAY = 0.09
#: The noise of those patches.
PATCH_SPREADS = ((4, 1.0), (2, 0.8))
#: Share under which a ground is left out of a vertex.
TRACE = 0.07
#: Vertices over which the drift grows from nothing beside ground that stays put.
EASE = 3.0
SEED = 1998


def ramp(low: float, high: float, value: np.ndarray) -> np.ndarray:
    """0 at `low`, 1 at `high`, smooth between; either order."""
    t = np.clip((value - low) / (high - low), 0, 1)
    return t * t * (3 - 2 * t)


def patches(side: int, spreads, seed: int = SEED) -> np.ndarray:
    """Smooth, repeatable noise about 0 (deviation 1) at `side` x `side` vertices; `spreads` is (vertices between its
    hills, weight) octave by octave."""
    rng, total = np.random.default_rng(seed), np.zeros((side, side))
    for spacing, weight in spreads:
        lattice = rng.standard_normal((side // spacing + 2,) * 2)
        at = np.arange(side) / spacing
        low = at.astype(int)
        part = ramp(0, 1, at - low)
        rows = lattice[low] * (1 - part)[:, None] + lattice[low + 1] * part[:, None]
        total += weight * (rows[:, low] * (1 - part) + rows[:, low + 1] * part)
    return (total - total.mean()) / total.std()


def lift_trails(shares: np.ndarray, greens: list, steep: np.ndarray) -> tuple:
    """(tile, 0..1 share) of the trails: thin strips of trodden ground through the `greens`, off the `steep`. They are
    taken out of `shares`, in place, the greens beside them closing over; (None, zeros) with none."""
    trodden, green = shares[list(TRODDEN)].sum(0), shares[greens].sum(0)
    disc = np.hypot(*(np.indices((TRAIL_SPAN,) * 2) - TRAIL_SPAN // 2)) <= TRAIL_SPAN / 2
    strip = np.where(steep, 0, np.minimum(trodden, 1 - green - ndimage.grey_opening(1 - green, footprint=disc)))
    marks, _ = ndimage.label(strip > .25, np.ones((3, 3)))
    long = [False] + [max(s.stop - s.start for s in box) >= TRAIL_LENGTH for box in ndimage.find_objects(marks)]
    strip = strip * np.array(long)[marks]
    if not strip.any():
        return None, strip
    tile = max(TRODDEN, key=lambda t: float((shares[t] * strip).sum()))
    near = ndimage.distance_transform_edt(green < .5, return_distances=False, return_indices=True)
    shares[:] = np.where(ndimage.binary_dilation(strip > 0), shares[:, near[0], near[1]], shares)
    line = ndimage.gaussian_filter(strip, TRAIL_SMOOTH)
    crest = ndimage.gaussian_filter(ndimage.maximum_filter(line, 5), 1.0)
    return tile, ramp(*TRAIL_EDGE, line / np.maximum(crest, .12) + (line > .02) * FRAY * patches(len(line), PATCH_SPREADS))


def lay_trail(shares: np.ndarray, tile, trail: np.ndarray) -> None:
    """Put a `trail` of ground `tile` over `shares`, in place."""
    if tile is not None:
        shares *= 1 - trail
        shares[tile] += trail


def drift(shares: np.ndarray, still: np.ndarray) -> None:
    """Carry every border off its square, in place, and fade it through patches of either ground; the vertices of
    `still` keep their shares and those round them move less."""
    side = still.shape[0]
    loose = ramp(0, EASE, ndimage.distance_transform_edt(~still)) if still.any() else np.ones(still.shape)
    at = np.indices(still.shape) + [WANDER * loose * patches(side, WANDER_SPREADS, SEED + k) for k in (1, 2)]
    for tile in np.flatnonzero(shares.any((1, 2))):
        moved = ndimage.map_coordinates(shares[tile], at, order=1, mode='nearest')
        moved = ndimage.gaussian_filter(moved, FADE, mode='nearest')
        if tile not in WATER_TILES:
            moved = (moved * np.exp(PATCHY * patches(side, PATCH_SPREADS, SEED + 10 + tile))) ** CRISP
        shares[tile] = shares[tile] * (1 - loose) + moved * loose
    shares /= np.maximum(shares.sum(0), 1e-6)
    shares[shares < TRACE] = 0
    shares /= np.maximum(shares.sum(0), 1e-6)
