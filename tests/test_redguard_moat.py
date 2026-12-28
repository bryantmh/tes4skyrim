"""The palace moat's masonry of the visual overhaul: laid as a mason would, stone by stone, and the drawbridge's heads."""
from pathlib import Path
import sys

import numpy as np
import pytest
import shapely

SOURCE = Path(__file__).resolve().parents[1] / 'assets/redguard/visual_overhaul'
sys.path[:0] = [str(SOURCE), str(SOURCE / 'ground_models')]

from refine import Shell
from remodel import Model
from asset_convert.nif.water_surface import Surface
from scenery import ashlar, bridge, grade, moat, moat_water, stonework

#: Level ground over the whole island, at the height of the water's bed and of the city.
BED, CITY = np.full((513, 513), 384.0), np.full((513, 513), 1320.0)


@pytest.fixture(scope='module', name='laid')
def recorded():
    """([(path, turned, joints)] of every course and [(lengths, start, end)] of every stone in one, in the order laid)."""
    courses, stones, lengths, whole = [], [], [], ashlar.Layer
    lay, cut, wrap = whole.course, whole.block, whole.monolith

    def course(self, path, outline, last=None, number=0, length=ashlar.LENGTH, turned=True):
        """Lay the course, and keep where its joints are."""
        lengths[:] = [long for _, _, long, _ in path.stretches()]
        out = lay(self, path, outline, last, number, length, turned)
        courses.append((path, turned, out))
        lengths.clear()
        return out

    def block(self, frame, outline, start, end, look=None, offset=0.0):
        """Lay the stone, and keep its two ends."""
        if lengths:
            stones.append((tuple(lengths), start, end))
        cut(self, frame, outline, start, end, look, offset)

    def monolith(self, path, outline):
        """Lay a course of one stone, which has no joints."""
        courses.append((path, False, {}))
        wrap(self, path, outline)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(whole, 'monolith', monolith)
        patch.setattr(whole, 'course', course)
        patch.setattr(whole, 'block', block)
        stonework.laid(BED, Model)
    return courses, stones


def test_an_outer_corner_is_one_stone(laid):
    """No joint of a wall's course lies on an outer corner or near it, and the stones there are long and short by turns."""
    arms = {}
    for path, turned, joints in laid[0]:
        for i, frame, long, _ in path.stretches() if turned else ():
            marks = np.array(joints[i]) - frame.origin @ frame.along
            if len(marks) and long > 200 and path.outer[path.corner(i)]:
                arms.setdefault(tuple(path.corners[i].round()), []).append(round(marks.min()))
    assert len(arms) > 20 and min(map(min, arms.values())) == min(ashlar.ARMS)
    assert all(len(set(own)) > 1 for own in arms.values() if len(own) > 3)


def test_joints_are_square_but_at_a_bend(laid):
    """A stone is only cut slantwise where its stretch of wall ends and the next one meets it."""
    assert len(laid[1]) > 5000
    for lengths, *ends in laid[1]:
        for end in ends:
            assert end.slope == 0 or end.at == 0 or end.at in lengths


def test_no_joint_stands_on_another(laid):
    """The joints of one course of a wall keep clear of those in the course under it."""
    checked, close = 0, 0
    for (path, turned, joints), (above, also, others) in zip(laid[0][:-1], laid[0][1:]):
        if turned and also and np.array_equal(path.corners, above.corners):
            for i, marks in joints.items():
                gaps = np.abs(np.subtract.outer(marks, others[i])).ravel()
                checked, close = checked + len(marks), close + int((gaps < 8).sum())
    assert checked > 3000 and close == 0


def test_a_flights_ramp_reaches_the_floor_it_rises_from():
    """Nothing is left to climb at its foot, and its foot is square to the wall."""
    mason = moat.Mason(BED, Model)
    for flight in moat.flights('city', 1, mason):
        mason.stairs(flight)
    ramp = np.concatenate([model.joined()['solid'] for model in mason.parts.values()])
    slope = ramp[(ramp[:, 5] > .5) & (ramp[:, 5] < .99)]
    foot = slope[slope[:, 2] == slope[:, 2].min()]
    assert foot[0, 2] <= moat.WALKS and np.ptp(foot[:, 0]) < 1e-6


def test_the_channel_by_the_drawbridge_is_one_straight_run():
    """The palace's and the city's banks run parallel there, with no corner between their ends."""
    ways = [moat.lines()[name].corners for name in ('palace', 'city')]
    spans = [next(b - a for a, b in zip(line[:-1], line[1:]) if abs(b[0] - a[0]) > 2000 and abs(b[1] - a[1]) > 2000) for line in ways]
    assert np.abs(spans[0] + spans[1]).max() == 0 or np.abs(spans[0] - spans[1]).max() == 0


def test_land_moves_only_under_stone_or_where_it_dams_the_channel():
    """On ground that already lies at the bed nothing between the walls is dug."""
    assert (grade.dug(BED) == 384.0).all()


def test_the_ground_behind_the_walls_meets_their_paving():
    """No pit is left along the back of a wall, no land rises through the stone, and the rest of the city stays as it was."""
    city = np.where(shapely.contains_xy(moat.channel(), *moat.vertices(513)), BED, CITY)
    land = grade.reshaped(city)
    halves = np.stack(np.meshgrid(*[np.arange(512)] * 2, indexing='ij'), -1).reshape(-1, 1, 1, 2) + grade.HALVES
    near = np.ptp(land[tuple(np.moveaxis(halves, -1, 0))].reshape(-1, 12), axis=1) > 0
    behind = grade.sampled(grade.behind(grade.APRON), halves[near].reshape(-1, 3, 2), 513)
    drop = moat.RAMPART - (behind.weights * land.ravel()[behind.corners]).sum(1)
    assert drop.min() > -1e-6 and drop.max() < 30 and np.percentile(drop, 98) < 13
    walk = shapely.union_all([moat.strip(line.run(0, line.along[-1]), moat.REACH, moat.WALK) for line in moat.lines().values()])
    under = grade.sampled(walk, halves[near].reshape(-1, 3, 2), 513)
    now, dug = ((under.weights * ground.ravel()[under.corners]).sum(1) for ground in (land, grade.dug(city)))
    assert (now <= np.maximum(dug, moat.WALKS) + 1e-6).all()
    assert (land == city)[~shapely.contains_xy(moat.built().buffer(300), *moat.vertices(513))].all()


def test_a_bridge_head_loses_its_foot_and_keeps_its_place():
    """What reaches down before the wall goes, the city's corbel starts inside the wall, and a model's places come back."""
    at = np.array(bridge.HEADS['peftbrbs'][1])
    points = np.array([(10700, 10757, 985), (10800, 10757, 1321), (10900, 10757, 1321), (10700, 10821, 1449), (10900, 10821, 1449)], float) - at
    shell = Shell(points, np.array([(0, 2, 1), (1, 2, 4), (1, 4, 3)]), np.zeros((3, 3, 2)), np.array(['131_2'] * 3))
    rows = bridge.head(shell, 'peftbrbs', Model).joined()['solid']
    front = moat.lines(moat.WALK)['city'].corners[-1, 1]
    low = rows[rows[:, 2] < 1321]
    assert low[:, 2].min() == bridge.ROOT[1] and low[low[:, 2] == bridge.ROOT[1], 1].max() < front
    back = bridge.placed_back(rows, 'peftbrbs')
    assert np.allclose(bridge.in_world(back[:, :3], 'peftbrbs'), rows[:, :3])
    turned = bridge.placed_back(rows, 'pebkbrbs')
    assert np.allclose(bridge.in_world(turned[:, :3], 'pebkbrbs'), rows[:, :3]) and np.allclose(turned[:, 3:5], -rows[:, 3:5])


def test_water_goes_on_as_it_was_into_the_squares_it_lacked():
    """The added squares join the old ones' points, lie level with them, run their texture on and face up."""
    grid = np.array([(x, y) for y in range(5) for x in range(5)])
    quads = np.array([(y * 5 + x, y * 5 + x + 1, y * 5 + x + 6, y * 5 + x + 5) for y in range(4) for x in range(4)])
    points = np.column_stack([grid * moat_water.NODE, np.full(25, -1.0)])
    old = Surface(points, grid / (10, 20), np.full(25, .3), np.concatenate([quads[:, [0, 1, 2]], quads[:, [0, 2, 3]]]), [(128.0, 128.0, 0.0, 128.0, 128.0, 60.0)])
    piece = moat_water.Piece('RGWater_island_stream_1_1', np.array([1024.0, 2048.0, 448.0]), old)
    first = np.array([(20, 33), (20, 34)])
    new = moat_water.widened(piece, first)
    assert len(new.points) == 28 and len(new.triangles) == 36 and len(new.boxes) == 2
    assert np.allclose(new.uvs, (new.points[:, :2] / moat_water.NODE) / (10, 20)) and (new.points[:, 2] == -1).all()
    a, b, c = (new.points[new.triangles[:, k]] for k in range(3))
    assert (np.cross(b - a, c - a)[:, 2] > 0).all()
    assert moat_water.squares_of(moat_water.Piece(piece.name, piece.at, new)) == moat_water.squares_of(piece) | set(map(tuple, first.tolist()))
