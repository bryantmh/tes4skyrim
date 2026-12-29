"""What a scripted Redguard object is given to be stood on, thrown off, led by another, or added as a shelf."""
import math
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tes4_export import redguard_attach, redguard_door_faces, redguard_slaves
from tes4_export.redguard_arrivals import arrival_point
from tes4_export.redguard_bounce import throw_of
from tes4_export.redguard_footprint import hull, lies_over
from tes4_export.redguard_shelves import SHELVES
from tes4_export.redguard_slaves import slave_pairs
from tes4_export.redguard_world import Site


def _library(objects: list):
    """A library with one scene of (script, position) objects."""
    placed = [SimpleNamespace(script=script, position=at) for script, at in objects]
    scene = SimpleNamespace(objects=placed, sections=None)
    return SimpleNamespace(scene=lambda name: scene, files=SimpleNamespace(read=lambda path: b''))


def test_a_slave_follows_the_nearest_master_of_its_number(monkeypatch):
    """Two boatmen lead number 5: each boat goes with its own."""
    leads, follows = bytes(25) + bytes([5, 0]), bytes(25) + bytes([0, 5])
    actors = {'MAN': SimpleNamespace(attrs=leads), 'BOAT': SimpleNamespace(attrs=follows)}
    monkeypatch.setattr(redguard_slaves, 'scene_actors', lambda data, sections: actors)
    library = _library([('Man', (0, 0, 0)), ('Boat', (9, 0, 0)), ('Man', (1000, 0, 0)), ('Boat', (990, 0, 0)), ('Rock', (0, 0, 0))])
    assert slave_pairs(library, 'ISLAND') == [(1, 0), (3, 2)]


def test_an_outline_has_no_inner_or_straight_corners():
    """A square with a point inside and one on an edge keeps its four corners, counterclockwise."""
    square = [(0, 0), (100, 0), (100, 100), (0, 100)]
    assert hull(square + [(50, 50), (50, 0)]) == square


def test_a_mover_lies_over_a_floor_only_where_their_outlines_share_ground():
    """The throne's lift inside the hall's floor does; a neighbor that only touches, and the floor over the lift, do not."""
    def square(x, half):
        return [(x - half, -half), (x + half, -half), (x + half, half), (x - half, half)]
    hall = square(0, 1000)
    assert lies_over(square(0, 200), hall)
    assert lies_over(square(1100, 200), hall)
    assert not lies_over(square(1195, 200), hall)
    assert not lies_over(hall, square(0, 200))


def test_only_an_object_with_bounce_power_throws():
    """The mushroom's power gives a height; none, or no script, gives no throw."""
    assert throw_of(None) == ()
    assert throw_of(SimpleNamespace(attributes=bytes(256))) == ()


def test_a_shelf_is_a_floor_one_can_stand_on():
    """Every added shelf stands out from its wall, and no step along it is steeper than Skyrim walks."""
    for shelf in (s for shelves in SHELVES.values() for s in shelves):
        for a, b in zip(shelf.line, shelf.line[1:]):
            assert abs(a[2] - b[2]) < math.dist(a[:2], b[:2])
        assert max(math.hypot(*point[3:]) for point in shelf.line) > 60


def _face(*corners) -> redguard_door_faces.Face:
    """A solid face of a model named WALL, its corners given from where a spot at Redguard's origin lands."""
    origin = redguard_door_faces.to_skyrim_point((0, 0, 0))
    return redguard_door_faces.Face([np.add(origin, c).astype(float) for c in corners], 'solid', 'WALL', 0)


def _well(half: float, deep: float) -> list:
    """The four walls and the floor of a square well round the origin, its rim at 0."""
    ring = [(-half, -half), (half, -half), (half, half), (-half, half)]
    walls = [_face((*a, -deep), (*b, -deep), (*b, 50), (*a, 50)) for a, b in zip(ring, ring[1:] + ring[:1])]
    return walls + [_face(*((*corner, -deep) for corner in ring))]


def test_a_spot_over_a_pit_is_as_wide_as_the_pit(monkeypatch):
    """N'Gasta's pit is used from its rim; a spot a man's height over a floor, or in a wide room, keeps the plain box."""
    def half_of(faces):
        """Half the box's width and depth among these faces."""
        monkeypatch.setattr(redguard_door_faces, 'scene_faces', lambda *a: faces)
        shape = redguard_door_faces.find_spot(None, 'S', 'PIT', (0, 0, 0), 'DOLPHIN')
        return shape.half[0], shape.through
    assert half_of(_well(200, 200)) == (200, 200)
    assert half_of(_well(200, 96)) == half_of(_well(900, 200)) == (40, 40)


def test_a_door_leafs_edge_is_no_small_thing(monkeypatch):
    """The Palace gate's keyhole: a face 24 by 309 beside the spot gives it no shape; one of 24 by 32, a book, does."""
    def half_of(high):
        """The box's half size at a face this high."""
        edge = _face((-12, 2, -high), (12, 2, -high), (12, 2, high), (-12, 2, high))
        monkeypatch.setattr(redguard_door_faces, 'scene_faces', lambda *a: [edge])
        return redguard_door_faces.find_spot(None, 'S', 'LOCK', (0, 0, 0), 'DOLPHIN').half
    assert half_of(154) == (40, 40)
    assert half_of(16) == (12, 16)


def test_a_named_object_without_a_program_keeps_its_own_locations(monkeypatch):
    """The lava room's door, moved by the ledge's script, goes to its own location, not the ledge's."""
    monkeypatch.setattr(redguard_attach, 'attached_output', lambda *_: None)
    door = SimpleNamespace(script='CTDOORRP', position=(28904, -374, 32079))
    programs = {'CTDOORRP': SimpleNamespace(locations=[(0.0, 260.0, 0.0)])}
    library = SimpleNamespace(scripts=lambda _: (programs,))
    site = SimpleNamespace(offset=(0.0, 0.0, 0.0), reach=0)
    att = SimpleNamespace(carriers={('CATACOMB', 3): ('01730E97', 'prop')}, refs={'01730E97': ['NAME=1']}, counts={'places': 0},
                          run=SimpleNamespace(library=library), s=SimpleNamespace(sites={'CATACOMB': site}))
    for _ in range(2):
        redguard_attach._keep_places(att, 'CATACOMB', 3, door)
    lines = att.refs['01730E97']
    assert lines.count('Papyrus.Script=RGPlaces') == 1
    places = [float(v) for v in next(ln for ln in lines if '.Value=' in ln).split('=')[1].split(',')]
    assert places[2] - places[5] == 260.0 and places[:2] == places[3:5]


def test_a_low_ceiling_sets_the_player_on_the_floor():
    """Under a ceiling 126 over the marker he arrives on the floor; under one 400 over it, at the marker."""
    def plate(up):
        """A level square of a room, `up` over the scene's origin."""
        return [(x, -up, z) for x, z in ((-50, -50), (50, -50), (50, 50), (-50, 50))]

    def arrival(ceiling):
        """The height he arrives at, 62 over a floor at 0."""
        model = SimpleNamespace(vertices=plate(0) + plate(ceiling),
                                faces=[SimpleNamespace(vertices=(0, 1, 2, 3)), SimpleNamespace(vertices=(4, 5, 6, 7))])
        room = SimpleNamespace(model='ROOM', position=(100, 0, 100), rotation=np.eye(3))
        scene = SimpleNamespace(statics=[room], markers=[(90, -62, 95)])
        library = Mock(**{'scene.return_value': scene, 'model.return_value': model})
        return arrival_point(library, 'CAVE', 0, Site(cell_at=None))[2]

    assert (round(arrival(188), 3), round(arrival(462), 3)) == (8, 70)
