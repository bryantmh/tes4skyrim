"""The Redguard remodels' stones are blocks: one that ends at an edge shows on both of its faces."""
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "assets/redguard/visual_overhaul"))

from quarry import Quarry, between
from refine import Shell, crosses
from remodel import Model
from traced import quoined

#: A page of two level courses, each of one stone twice as long as high.
LAYOUT = {"stone": ((128, 128), ((0, 128, 0, 64), (0, 128, 64, 128)))}


def corner(shift):
    """Two walls 200 long and 128 high that meet at the origin's upright edge; the second's page lies `shift` lower."""
    points = np.array([(200, 0, 0), (0, 0, 0), (0, 0, 128), (200, 0, 128), (0, 200, 0), (0, 200, 128)], float)
    faces = np.array([(0, 2, 1), (0, 3, 2), (1, 2, 5), (1, 5, 4)])
    along, down = np.array([200, 0, 0, 200, 200, 200]) / 128, 1 - points[:, 2] / 128
    uv = np.dstack([along[faces], down[faces] + np.array([0, 0, shift, shift])[:, None]])
    return Shell(points, faces, uv, np.array(["stone"] * 4))


def rows_at(shell, axis):
    """(places, v) of the corners of the faces that lie wholly in the wall where the coordinate `axis` is 0."""
    spots = shell.points[shell.faces]
    on = np.abs(spots[..., axis]).max(1) < .01
    return spots[on].reshape(-1, 3), shell.uv[on][..., 1].ravel()


def test_courses_that_miss_each_other_turn_the_corner():
    """Beside the edge the second wall shows the first one's courses, at the first one's heights, and no crack opens."""
    before = corner(.3)
    after = quoined(before, LAYOUT)
    places, v = rows_at(after, 0)
    led = np.abs(v - (1 - places[:, 2] / 128)) < 1e-3
    assert led.any() and places[led, 1].max() < 60
    area = [np.linalg.norm(crosses(shell.points, shell.faces), axis=1).sum() for shell in (before, after)]
    assert np.isclose(*area, rtol=1e-4)
    border = after.points[after.open_edges()]
    assert not (np.abs(border[..., :2]).max((1, 2)) < .01).any()


def test_courses_that_meet_stay_as_the_source_has_them():
    """Walls whose beds already agree at the corner are not touched."""
    before = corner(0.0)
    after = quoined(before, LAYOUT)
    assert after is before


def test_a_block_ends_at_one_height_on_every_face():
    """A wall cut from solid blocks has its bed at the same height on both sides of a corner."""
    model = Model()
    Quarry(model, lambda page, uv: "stone").cut(corner(.3), [between(((0, 0, 1), None, 50)), between(((0, 0, 1), 50, None))])
    rows = model.joined()["stone"][:, :3].reshape(-1, 3, 3)
    for axis in (0, 1):
        faces = rows[np.abs(rows[..., axis]).max(1) < .01]
        assert not ((faces[..., 2].min(1) < 49) & (faces[..., 2].max(1) > 51)).any()
        assert np.any(faces[..., 2] < 49) and np.any(faces[..., 2] > 51)
