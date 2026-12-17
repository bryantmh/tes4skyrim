"""A listed Morrowind hull that seals a door's pick collides as rendered; any other hull ships as authored.

See: docs/commentary/asset_convert_collision.md#hull-seals-a-door
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from asset_convert.nif import nif_converter_morrowind as mw


class _Node(object):
    """A node with children and no extra data."""

    def __init__(self, num_children=1):
        """Start with `num_children` placeholder children."""
        self.num_children = num_children
        self.children = []

    def get_extra_datas(self):
        """No extra-data blocks."""
        return []


def _source(monkeypatch, model):
    """collision_source of a fixture `model` whose hull holds no items and whose render mesh collides."""
    hull = _Node()
    monkeypatch.setattr(mw, 'mesh_is_fixture', lambda: True)
    monkeypatch.setattr(mw, 'latched_fixture', lambda: (model, {}))
    monkeypatch.setattr(mw, 'find_collision_node', lambda _owner: hull)
    monkeypatch.setattr(mw, '_box_holds_items', lambda _node, _root: False)
    monkeypatch.setattr(mw, '_collision_shapes', lambda _node, _flags: iter([object()]))
    mw.latch_root_flags(_Node())
    root = _Node()
    return root, hull, mw.collision_source(root)


def test_listed_hull_collides_as_rendered(monkeypatch):
    """The Palace of Vivec dome's hull is replaced by its render geometry."""
    root, _hull, result = _source(monkeypatch, 'x/ex_vivec_pd_01.nif')
    assert result == (root, True)


def test_unlisted_hull_ships_as_authored(monkeypatch):
    """Any other model keeps its RootCollisionNode."""
    _root, hull, result = _source(monkeypatch, 'x/ex_vivec_pd_02.nif')
    assert result == (hull, False)
