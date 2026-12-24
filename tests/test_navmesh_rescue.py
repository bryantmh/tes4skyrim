"""A walker off the navmesh is put on mesh it can leave by (tools/navmesh/navmesh_rescue.py)."""
from tools.navmesh import navmesh_rescue


class Strips:
    """Flat mesh in strips along y: an island at 40 <= x < 80, the street at 120 <= x < 400."""

    @staticmethod
    def strip(x):
        """The strip's id under `x`, or None."""
        return 1 if 40 <= x < 80 else 2 if 120 <= x < 400 else None

    def find(self, p, _interior=None):
        """`(fid, tri, exact)` as `World.find` gives it."""
        fid = self.strip(p[0])
        return (fid or 3, 0, fid is not None)

    @staticmethod
    def surface_z(p, _interior=None):
        """Level ground."""
        return 0.0


def fake_plan(world, a, b, _interior=None):
    """A straight route inside one strip, none between two."""
    same = world.find(a)[:2] == world.find(b)[:2]
    return ([([a, b], None)], [], 'ok') if same else (None, None, 'no triangle path')


def rescue(monkeypatch, start, target):
    """The rescue point on `Strips`, whose triangles have no neighbors."""
    monkeypatch.setattr(navmesh_rescue, 'plan', fake_plan)
    monkeypatch.setattr(navmesh_rescue, 'across', lambda *_: None)
    return navmesh_rescue.rescue_point(Strips(), start, target)


def test_an_island_without_a_route_is_passed_over(monkeypatch):
    """The nearer island cannot reach the target; the street can."""
    assert rescue(monkeypatch, (0.0, 0.0, -400.0), (390.0, 0.0, 0.0))[0] >= 120


def test_a_walker_on_the_mesh_stays(monkeypatch):
    """Standing on the mesh is no slide."""
    assert rescue(monkeypatch, (50.0, 0.0, 0.0), (390.0, 0.0, 0.0)) is None


def test_the_nearest_mesh_when_nothing_reaches(monkeypatch):
    """With no route from anywhere the nearest mesh is still better than none."""
    assert 40 <= rescue(monkeypatch, (0.0, 0.0, 0.0), (90.0, 0.0, 0.0))[0] < 80


class TwoFloors:
    """Two interiors of one name: cell 1 has floor at height 0, cell 2 at height 500."""

    def __init__(self):
        """Both cells under the one name."""
        self.cells_named = {'castle': [1, 2]}
        self.by_cell = {0x011CA60E: [], 0x011C8915: []}

    @staticmethod
    def find(p, interior=None):
        """Exact only near the cell's own floor."""
        return interior, 0, abs(p[2] - (0.0 if interior == 1 else 500.0)) < 50


def test_the_interior_is_the_one_the_walk_began_in():
    """Nehrim has 68 names shared by 162 interiors; the rescue took the last and dropped Dratis through his floor."""
    assert navmesh_rescue.cell_of(TwoFloors(), 'Castle', (0, 0, -90), (0, 0, 0)) == 1
    assert navmesh_rescue.cell_of(TwoFloors(), 'Castle', (0, 0, 400), (0, 0, 500)) == 2


def test_a_runtime_form_id_is_the_worlds_own_cell():
    """The load-order byte differs between the game and the plugin file."""
    assert navmesh_rescue.cell_of(TwoFloors(), 0x051C8915, (0, 0, 0), (0, 0, 0)) == 0x011C8915
