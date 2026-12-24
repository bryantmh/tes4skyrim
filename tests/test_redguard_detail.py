"""Ground twins, wandering borders and trails: shares stay whole, and no quadrant holds more than six grounds."""

import numpy as np

from tes4_export.redguard_detail import BARE, EDGE, STEEP, WET, GROWS, PATH, Details
from tes4_export.redguard_drift import drift, lay_trail, lift_trails
from tes4_export.redguard_ground import MAX_GROUNDS, TILES, quadrant

#: Mean colors of a meadow, sand, dirt and rock ground.
MEAN = {2: np.array([30, 70, 30]), 1: np.array([200, 150, 100]), 3: np.array([150, 110, 70]), 4: np.array([150, 90, 60])}


def _land(side=65):
    """(shares, heights): meadow passing into dirt, with sand along a shore and one steep bank."""
    shares = np.zeros((TILES, side, side), np.float32)
    shares[2] = np.clip(1.5 - 2 * np.linspace(0, 1, side), 0, 1)
    shares[3] = 1 - shares[2]
    shares[:, :20] = 0
    shares[1, :20] = 1
    heights = np.repeat(np.arange(side)[:, None] * 20.0 - 100, side, 1)
    heights[40:44] += np.arange(4)[:, None] * 200
    heights[44:] += 600
    return shares, heights


def _details(cover=None):
    """The test land's shares, and its settled details."""
    shares, heights = _land()
    cover = np.zeros(heights.shape, bool) if cover is None else cover
    details = Details(shares, MEAN, heights, cover, {1, 2})
    details.settle()
    return shares, details


def test_a_ground_and_its_twins_add_up_to_the_ground():
    """Twins draw their ground's picture, so the land without the overhaul is what it was."""
    shares, details = _details()
    for tile in (1, 2, 3):
        own = [i for i, row in enumerate(details.rows) if row[0] == tile]
        assert len(own) > 1 and np.allclose(details.shares[own].sum(0), shares[tile], atol=1e-5)


def test_grass_stops_inside_the_rim():
    """Grass is planted wherever the ground itself shows: all through the meadow, not the rim's outer part."""
    shares, details = _details()
    own = details.shares[details.rows.index((2, ''))]
    assert (own[shares[2] > GROWS] > 0).all() and not own[shares[2] < GROWS].any()


def test_no_quadrant_is_crowded():
    """Every quadrant ends with at most six grounds."""
    _, details = _details()
    held = np.array([[len(details.grounds(details.shares[quadrant(x, y)])) for x in range(4)] for y in range(4)])
    assert held.max() <= MAX_GROUNDS


def test_nothing_grows_under_a_floor():
    """Under a floor a meadow is laid as its rim and sand as its bare twin, whole; beside it both are what they were."""
    cover = np.zeros((65, 65), bool)
    cover[10:13, 3:6] = cover[25:28, 3:6] = True
    shares, details = _details(cover)
    for tile, twin in ((1, BARE), (2, EDGE)):
        own, under = (details.shares[details.rows.index((tile, name))] for name in ('', twin))
        assert not own[cover].any() and np.allclose(under[cover], shares[tile][cover])
        assert (own[~cover & (shares[tile] > GROWS)] > 0).all()


def test_twins_lie_where_the_land_calls_for_them():
    """The edge lies where the meadow thins, the steep twin on the bank, wet sand at the sea and not up the beach."""
    _, details = _details()
    edge, steep, wet = (details.shares[details.rows.index(row)] for row in ((2, EDGE), (2, STEEP), (1, WET)))
    assert edge[24:36, 27:30].mean() > .35 and not edge[30, 5]
    assert steep[42, 5] > .9 and not steep[30, 5]
    assert wet[4, 30] > .9 and not wet[12, 30]


def test_borders_wander_and_fade_but_not_where_the_land_is_held():
    """A straight border moves off its line and covers more vertices; held vertices keep their shares."""
    shares = np.zeros((TILES, 65, 65), np.float32)
    shares[2, :, :32], shares[1, :, 32:] = 1, 1
    still = np.zeros((65, 65), bool)
    still[:8] = True
    before = shares.copy()
    drift(shares, still)
    assert np.allclose(shares.sum(0), 1, atol=1e-5) and np.array_equal(shares[:, still], before[:, still])
    line = (shares[2, 20:] > .5).sum(1)
    assert line.max() - line.min() >= 3
    assert ((shares[2, 20:] > 0) & (shares[2, 20:] < 1)).sum(1).mean() >= 3


def test_a_broken_trail_is_laid_whole():
    """A thin sandy strip with a pinch in it comes back unbroken as a trail's own twin; a round clearing is no trail."""
    shares = np.zeros((TILES, 65, 65), np.float32)
    shares[1, 30:33, 5:60], shares[1, 30:33, 28:30] = 1, .4
    shares[1, 50:54, 20:24] = 1
    shares[2] = 1 - shares[1]
    flat = np.zeros((65, 65))
    tile, trail = lift_trails(shares, [2], flat > 0)
    assert tile == 1 and trail[31, 8:57].min() > .9 and not trail[48:56].any()
    lay_trail(shares, tile, trail)
    details = Details(shares, MEAN, flat, flat > 0, {2}, (tile, trail))
    details.settle()
    assert (details.shares[details.rows.index((1, PATH))][31, 8:57] > .9).all()
