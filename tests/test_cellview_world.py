"""cellview's view of the navmesh phase: every NAVM the plugin ships, split interiors' pieces included."""

import numpy as np

from tools.cellview.world import _ledges, _navms


def test_split_interior_pieces_are_listed():
    """A split interior's sibling NAVMs (meta['extra_navms']) come after its root entry."""
    piece = (b'piece', {'fid': 2, 'cell_fid': 7})
    cache = {(7, 8): (b'root', {'fid': 1, 'cell_fid': 7, 'extra_navms': [piece]}),
             (9, 10): (b'other', {'fid': 3, 'cell_fid': 9})}
    assert [m['fid'] for _b, m in _navms(cache)] == [1, 2, 3]


def test_entry_without_meta_is_kept():
    """A failed build's entry (meta None) is still yielded."""
    assert list(_navms({(1, 2): (None, None)})) == [(None, None)]


class _View:
    """One built mesh: flat triangles at `heights`, each with an edge link on slot 0 where `links` has one."""

    def __init__(self, fid, heights, links):
        """`links`: {triangle: (type, NAVM, triangle)}."""
        self.fid, self.links = fid, list(links.values())
        self.verts = np.array([(x, y, z) for z in heights for x, y in ((0, 0), (9, 0), (0, 9))], dtype=float)
        slot = {ti: k for k, ti in enumerate(links)}
        self.tris = np.array([(3 * i, 3 * i + 1, 3 * i + 2, slot.get(i, -1), -1, -1, int(i in slot), 0)
                              for i in range(len(heights))])

    def own_links(self):
        """The links into this mesh."""
        return [(ti, k) for ti, (_t, fid, k) in zip((int(i) for i in np.flatnonzero(self.tris[:, 6])), self.links)
                if fid == self.fid]


def test_a_drop_to_a_sibling_mesh_is_kept():
    """A split cell's ledge link between two NAVMs is listed once, numbered in the joined triangles."""
    upper = _View(1, [0, 100], {1: (1, 2, 0)})
    lower = _View(2, [40, 0], {0: (2, 1, 1)})
    assert _ledges([upper, lower]) == [[(1, 2, 60.0)], []]


def test_a_drop_inside_the_second_mesh_is_numbered_in_the_cell():
    """A mesh's own ledge link counts from the cell's first triangle; a portal is no ledge."""
    first = _View(1, [0, 0, 0], {0: (0, 2, 0)})
    second = _View(2, [0, 70], {1: (1, 2, 0)})
    assert _ledges([first, second]) == [[], [(4, 3, 70.0)]]
