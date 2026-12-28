"""A creature folder that only adds to its master's converts as the whole animal.

See: docs/commentary/asset_convert_creature.md#folders-that-add-to-a-masters
"""

from types import SimpleNamespace

import pytest

from asset_convert.havok import creature_masters

DOG = 'meshes/creatures/dog/'


@pytest.fixture
def aliased(monkeypatch):
    """Run `complete_from_masters` on a DLC's dog folder beside its master's; the rows it aliased, by call."""
    def run(own_clips: dict) -> list:
        """The aliased rows, with `own_clips` as what the folder's own files classify to."""
        master = SimpleNamespace(masters=[], own={DOG + name: f'nv/{name}' for name in (
            'mtidle.kf', 'attack1.kf', 'skeleton.nif')} | {'meshes/creatures/cow/mtidle.kf': 'nv/cow'})
        view = SimpleNamespace(masters=[master], own={DOG + 'attack1.kf': 'dlc/attack1.kf'})
        rows = []
        monkeypatch.setattr(creature_masters.source_files, 'locate', lambda _path: ([view], DOG + '_'))
        monkeypatch.setattr(creature_masters.source_files, 'forget', lambda: None)
        monkeypatch.setattr(creature_masters, 'classify_clips', lambda _folder: own_clips)
        monkeypatch.setattr(creature_masters, 'add_aliases', lambda _export, found: rows.append(found))
        creature_masters.complete_from_masters('export', [('dog', 'dog')], lambda _line: None)
        return rows
    return run


def test_a_folder_without_an_idle_gets_its_masters_other_clips(aliased):
    """Its own clip and rig stay its own, and no other folder's file comes along."""
    assert aliased({}) == [{DOG + 'mtidle.kf': ('nv/mtidle.kf', '')}]


def test_a_folder_with_its_own_idle_is_left_alone(aliased):
    """A complete animal takes nothing from its master."""
    assert aliased({'idle': 'mtidle.kf'}) == []
