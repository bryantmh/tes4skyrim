"""The Redguard remodels' mesh refinement keeps neighboring models joined."""
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "assets/redguard/visual_overhaul"))

from refine import Shell
from setpiece import straight

sys.path.insert(1, str(Path(__file__).resolve().parents[1] / "assets/redguard/visual_overhaul/boats"))

from ship import DECK, ship_hull
from remodel import Model


def test_softening_leaves_open_edges_where_another_model_meets_them():
    """An open-ended square tube is worn at its corners, but both of its open ends stay in place."""
    ring = np.array([(-50, 0, -50), (50, 0, -50), (50, 0, 50), (-50, 0, 50)], float)
    points = np.concatenate([ring, ring + (0, 200, 0)])
    faces = np.array([tri for i in range(4) for j in [(i + 1) % 4] for tri in ((i, j, j + 4), (i, j + 4, i + 4))])
    fine = Shell(points, faces, np.zeros((8, 3, 2)), np.array(["stone"] * 8)).split(34.0)
    worn = fine.softened(2, .4, 40)
    end = np.isin(fine.points[:, 1], (0, 200))
    assert np.array_equal(worn.points[end], fine.points[end])
    assert np.abs(worn.points[~end] - fine.points[~end]).max() > 1


def test_a_worn_edge_does_not_drag_the_texture():
    """Points worn off a square tube's edges take their texture place along: the drawing on each side stays straight."""
    ring = np.array([(-50, 0, -50), (50, 0, -50), (50, 0, 50), (-50, 0, 50)], float)
    points = np.concatenate([ring, ring + (0, 200, 0)])
    faces = np.array([tri for i in range(4) for j in [(i + 1) % 4] for tri in ((i, j, j + 4), (i, j + 4, i + 4))])
    uv = np.array([tri for _ in range(4) for tri in (((0, 0), (1, 0), (1, 2)), ((0, 0), (1, 2), (0, 2)))], float)
    fine = Shell(points, faces, uv, np.repeat([f"side{i}" for i in range(4)], 2)).split(34.0)
    worn = fine.softened(2, .4, 40)
    for i in range(4):
        on, along = worn.page == f"side{i}", (ring[(i + 1) % 4] - ring[i]) / 100
        spots = worn.points[worn.faces[on]]
        true = np.dstack([(spots - ring[i]) @ along / 100, spots[..., 1] / 100])
        assert np.abs(worn.uv[on] - true).max() < 1e-6


def test_rounding_never_swells_a_limb_beyond_a_true_arc():
    """A long, thin square limb is rounded by its width, however long its faces are."""
    ring = np.array([(-5, 0, -5), (5, 0, -5), (5, 0, 5), (-5, 0, 5)], float)
    points = np.concatenate([ring, ring * 2 + (0, 300, 0)])
    faces = np.array([tri for i in range(4) for j in [(i + 1) % 4] for tri in ((i, j, j + 4), (i, j + 4, i + 4))])
    limb = Shell(points, faces, np.zeros((8, 3, 2)), np.array(["bark"] * 8))
    fine = limb.rounded(125, .85, 15, .26)
    assert np.abs(fine.points[:, [0, 2]]).max() < 10 + .26 * 20


def test_a_molding_line_is_cut_at_corners_and_not_at_jitter():
    """A square's outline gives its four sides, though its points wander a little."""
    side = np.linspace(0, 400, 60)
    wander = np.sin(np.arange(60) * 2.4)
    nothing = np.zeros(60)
    ring = [np.column_stack(part) for part in ((side, wander, nothing), (400 + wander, side, nothing),
                                               (400 - side, 400 + wander, nothing), (wander, 400 - side, nothing))]
    assert len(straight([np.concatenate(ring)])) == 4


def test_a_ships_ramp_between_two_decks_stays_straight():
    """The walkway from the main deck to the stern deck is one flat slope, though the hull round it is rounded."""
    line = np.array([(0, 0), (130, 8), (400, 239), (630, 270)], float)
    points = np.array([(x, y, z) for y, z in line for x in (0, 96)])
    faces = np.array([tri for i in (0, 2, 4) for tri in ((i, i + 1, i + 3), (i, i + 3, i + 2))])
    model = Model()
    ship_hull(model, Shell(points, faces, np.zeros((6, 3, 2)), np.array([DECK] * 6)))
    spots = np.concatenate(model.rows[DECK])[:, :3]
    ramp = spots[(spots[:, 1] >= 130) & (spots[:, 1] <= 400)]
    assert np.abs(ramp[:, 2] - np.interp(ramp[:, 1], *line.T)).max() < .01
