"""What Redguard's creatures add to an actor. See: docs/commentary/tes4_export_redguard.md#dead-creatures"""
import json
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

from tes4_export import redguard_creatures as creatures

TABLE = json.loads((Path(creatures.__file__).parent / 'redguard_actors.json').read_text(encoding='utf-8'))
PLACED = ['NAME=01B9D146', 'PosX=11680.0', 'PosY=6672.0', 'PosZ=-1930.4375']


@dataclass(frozen=True)
class Item:
    """The parts of a scene object the module reads."""
    script: str
    model: str
    position: tuple = (100.0, 50.0, 200.0)
    rotation: tuple = ((1, 0, 0), (0, 1, 0), (0, 0, 1))


def test_the_dragon_keeps_the_place_the_export_gave_him():
    """His script gets his authored place and keeps his own corpse; nobody else is told of a place."""
    assert creatures.manners(TABLE, 'DRAGON', PLACED) == [
        ('Roost', 'floats', '11680.0,6672.0,-1930.4375'), ('Unseen', 'bool', '1')]
    assert creatures.manners(TABLE, 'BULL', PLACED) == [('Answers', 'bool', '1')]
    assert creatures.manners(TABLE, 'NIDAL', PLACED) == []


def test_recorded_creatures_do_not_speak_for_themselves():
    """The dragon's and the bull's lines are played as recordings; a person says theirs."""
    assert [creatures.speaks(TABLE, s) for s in ('DRAGON', 'BULL', 'NIDAL')] == [False, False, True]


def test_own_lines_carry_stance_and_outfit():
    """The dragon stands still in a Skyrim outfit; the bull wears a mesh of ours."""
    kinds = {k['prefix']: creatures.own_lines(k) for k in TABLE['creatures']}
    assert kinds['DRAGON'] == ['StandsStill=1', 'SkyrimOutfit=0EBC0C']
    assert kinds['BULL'][0] == 'StandsStill=1' and any(line.startswith('Wear.Model=') for line in kinds['BULL'])


def test_dead_creatures_draw_nothing_themselves():
    """The goblin with the key and what a kill shows lose their model, a living scene object keeps it."""
    shown = {s: creatures.without_bodies(TABLE, Item(s, 'X.3DC')).model for s in ('CV_KEY', 'GOLMDEAD', 'DEADNAFR', 'CHEST')}
    assert shown == {'CV_KEY': '', 'GOLMDEAD': '', 'DEADNAFR': '', 'CHEST': 'X.3DC'}


def test_a_corpse_starts_dead_where_its_model_lay(monkeypatch):
    """CV_KEY becomes one ACHR that starts dead; other objects make none."""
    monkeypatch.setattr(creatures, 'ref_lines', lambda base, site, at, turn: [f'NAME={base}', f'At={at}', 'RotX=1.0'])
    model = SimpleNamespace(vertices=[(0, 0, 0), (256, 256, 256)])
    scene = SimpleNamespace(objects=[Item('CHEST', 'C.3DC'), Item('CV_KEY', 'DEADGOBL.3DC')])
    library = SimpleNamespace(scene=lambda _s: scene, model=lambda _s, _m: model)
    run = SimpleNamespace(library=library, table=TABLE, out={'ACHR': []}, form_id=lambda key: key)
    creatures.place_corpses(run, 'CAVERNS', None, lambda kind: kind['prefix'])
    [(fid, lines)] = run.out['ACHR']
    assert fid == 'CAVERNS:mpob-actor:1' and lines[0] == 'NAME=GOBLIN'
    assert f'RecordFlags={creatures.PERSISTENT | creatures.STARTS_DEAD}' in lines and 'RotX=0.0' in lines
